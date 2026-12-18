import asyncio
import logging
from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Literal
from uuid import UUID, uuid4

from application.integrations.service import IntegrationService
from application.projects.functions import merge_project_permissions, require_enabled_project
from application.projects.service import ProjectService
from core.notifications.controller import NotificationEvent
from core.notifications.model import Subscription
from core.notifications.service import SubscriptionService
from core.notifications.text import action_label, entity_reference, notification_message, notification_title
from application.resources.functions import (
    add_resource_parent_policy,
    add_resource_parent_subscriptions,
    build_resource_audit_snapshot,
    convert_field_by_naming_convention_pattern,
    delete_resource_policies,
    get_resource_actions,
    resource_supports_drift_check,
    validate_drift_action,
    get_resource_variable_schema,
    validate_resource_variables_on_create,
    update_resource_variables_on_patch,
    validate_not_state_backend_integrations,
)
from application.resources.constants import RESOURCE_UPDATE_APPROVAL_BYPASS_FIELDS
from application.resources.model import Resource, ResourceDTO
from application.source_code_versions.service import SourceCodeVersionService
from application.storages.service import StorageService
from application.templates.schema import TemplateResponse
from application.templates.service import TemplateService
from application.validation_rules.service import ValidationRuleService
from application.worker_templates.service import WorkerTemplateService
from core.adapters.cloud_resource_adapter import CloudResourceAdapter
from core.adapters.provider_adapters import IntegrationProvider
from core.audit_logs.handler import AuditLogHandler
from core.base_models import PatchBodyModel
from core.tools.service import ToolService
from core.caches.functions import cache_decorator
from core.config import InfrakitchenConfig
from core.constants import ModelStatus, ModelState
from core.constants.model import EventType, ModelActions
from core.database import FieldSpec, to_dict
from core.errors import DependencyError, EntityExistsError, EntityNotFound, EntityWrongState
from core.logs.service import LogService
from core.permissions.model import Permission
from core.permissions.schema import EntityPolicyCreate
from core.permissions.service import PermissionService
from application.resource_temp_state.handler import ResourceTempStateHandler
from application.resource_temp_state.model import ResourceTempState
from application.favorites.service import FavoriteService
from core.revisions.handler import RevisionHandler
from core.tasks.service import TaskEntityService
from core.users.accounts import primary_user_id
from core.users.functions import require_entity_write_access, user_entity_permissions
from core.users.model import UserDTO
from core.utils.entity_state_handler import (
    delete_entity,
    destroy_entity,
    execute_entity,
    recreate_entity,
    reject_entity,
    approve_entity,
)
from core.utils.event_sender import EventSender
from core.utils.model_tools import has_field_changes, is_valid_uuid, model_db_dump
from .crud import ResourceCRUD
from .schema import (
    ResourceCreate,
    ResourceResponse,
    ResourceShort,
    ResourceTreeResponse,
    ResourceVariableSchema,
    ResourceWithConfigs,
    ResourceUpdate,
)

logger = logging.getLogger(__name__)

# action -> (title event, message verb, status) for subscriber notifications
_RESOURCE_NOTIFICATION_TEXT: dict[str, tuple[str, str, str]] = {
    ModelActions.UPDATE: ("updated", "was updated", "info"),
    ModelActions.APPROVE: ("approved", "was approved", "success"),
    ModelActions.REJECT: ("rejected", "was rejected", "warning"),
    ModelActions.DESTROY: ("destroy requested", "is scheduled to be destroyed", "warning"),
    ModelActions.RECREATE: ("recreate requested", "is scheduled to be recreated", "info"),
}


def _equals_applied(existing: Resource, key: str, value: Any) -> bool:
    """True if a patched value equals the resource's applied one; relation lists (*_ids) compare by id."""
    if not hasattr(existing, key):
        return False
    current = getattr(existing, key)
    if (key.endswith("_ids") or key == "parents") and isinstance(current, list):
        return sorted(str(getattr(item, "id", item)) for item in current) == sorted(str(item) for item in value or [])
    return value == current


class ResourceService:
    """
    ResourceService implements all required business-logic. It uses additional services and utils as helpers
    e.g. ResourceCRUD for crud operations, RevisionHandler for handling revisions, EventSender to send an event, etc
    """

    def __init__(
        self,
        crud: ResourceCRUD,
        template_service: TemplateService,
        integration_service: IntegrationService,
        permission_service: PermissionService,
        service_source_code_version: SourceCodeVersionService,
        storage_service: StorageService,
        revision_handler: RevisionHandler,
        event_sender: EventSender,
        workspace_event_sender: EventSender,
        audit_log_handler: AuditLogHandler,
        resource_temp_state_handler: ResourceTempStateHandler,
        log_service: LogService,
        task_service: TaskEntityService,
        validation_rule_service: ValidationRuleService,
        favorite_service: FavoriteService,
        subscription_service: SubscriptionService,
        project_service: ProjectService,
        tool_service: ToolService,
        worker_template_service: WorkerTemplateService,
    ):
        self.crud: ResourceCRUD = crud
        self.template_service: TemplateService = template_service
        self.integration_service: IntegrationService = integration_service
        self.permission_service: PermissionService = permission_service
        self.service_source_code_version: SourceCodeVersionService = service_source_code_version
        self.storage_service: StorageService = storage_service
        self.revision_handler: RevisionHandler = revision_handler
        self.event_sender: EventSender = event_sender
        self.workspace_event_sender: EventSender = workspace_event_sender
        self.audit_log_handler: AuditLogHandler = audit_log_handler
        self.resource_temp_state_handler: ResourceTempStateHandler = resource_temp_state_handler
        self.log_service: LogService = log_service
        self.task_service: TaskEntityService = task_service
        self.validation_rule_service: ValidationRuleService = validation_rule_service
        self.favorite_service: FavoriteService = favorite_service
        self.subscription_service: SubscriptionService = subscription_service
        self.project_service: ProjectService = project_service
        self.tool_service: ToolService = tool_service
        self.worker_template_service: WorkerTemplateService = worker_template_service

    async def _update(self, existing_resource: Resource, body: dict[str, Any]) -> Resource:
        resource = await self.crud.update(existing_resource, body)
        if "worker_template_id" in body:
            # tasks queued before the change must run on the newly selected workers
            _ = await self.worker_template_service.retarget_tasks("resource", existing_resource.id)
        return resource

    async def _log_update(
        self,
        existing_resource: Resource,
        before: ResourceDTO | ResourceResponse,
        requester_id: str | UUID,
        set_current: bool = True,
    ) -> None:
        """Snapshot an applied edit and write its UPDATE audit row.

        ``before`` is the resource as it was before the edit. When nothing changed no
        revision is written and the row keeps the previous revision number.
        """
        revision_number = await self.revision_handler.handle_revision(existing_resource)
        await self.audit_log_handler.create_log(
            before.id,
            requester_id,
            ModelActions.UPDATE,
            revision_number=revision_number if revision_number is not None else before.revision_number,
            set_current=set_current,
        )

    async def get_dto_by_id(self, resource_id: str | UUID) -> ResourceDTO | None:
        if not is_valid_uuid(resource_id):
            raise ValueError(f"Invalid resource ID: {resource_id}")

        resource = await self.crud.get_by_id(resource_id)
        if resource is None:
            return None
        return ResourceDTO.model_validate(resource)

    async def get_by_id(self, resource_id: str | UUID) -> ResourceResponse | None:
        if not is_valid_uuid(resource_id):
            raise ValueError(f"Invalid resource ID: {resource_id}")

        resource = await self.crud.get_by_id(resource_id)
        if resource is None:
            return None
        return ResourceResponse.model_validate(resource)

    async def get_all(self, **kwargs) -> list[ResourceResponse]:
        resources = await self.crud.get_all(**kwargs)
        return [ResourceResponse.model_validate(resource) for resource in resources]

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        return await self.crud.count(filter=filter)

    async def query_by_id(self, resource_id: str | UUID, fields: FieldSpec | None = None) -> Resource | None:
        """Return the ORM model directly, with optimized loading based on requested fields."""
        return await self.crud.get_by_id(resource_id, fields=fields)

    async def query_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
    ) -> list[Resource]:
        """Return ORM models directly, with optimized loading based on requested fields."""
        return await self.crud.get_all(filter=filter, range=range, sort=sort, fields=fields)

    async def _validate_parents(
        self,
        template: TemplateResponse,
        parent_ids: Sequence[str | UUID],
        allowed_parent_states: list[Any],
        resource_id: str | UUID | None = None,
    ) -> list[Resource]:
        ids = [str(parent_id) for parent_id in parent_ids]
        if len(set(ids)) != len(ids):
            raise ValueError("The same parent resource is selected more than once")

        parent_resources = await self.crud.get_all(filter={"id": ids})
        if len(parent_resources) != len(ids):
            found = {str(parent.id) for parent in parent_resources}
            raise EntityNotFound(f"Parent resource(s) not found: {', '.join(i for i in ids if i not in found)}")

        if len(template.parents) != len(parent_resources):
            raise ValueError("Invalid parent templates")

        if resource_id is not None:
            self_and_descendants = {str(row["id"]) for row in await self.crud.get_tree_to_children(resource_id)}
            if self_and_descendants & set(ids):
                raise ValueError("A resource cannot be its own parent or have one of its descendants as a parent")

        # TODO: Check if parent template is required
        for parent in parent_resources:
            if parent.state not in allowed_parent_states:
                raise EntityWrongState(
                    f"Parent resource {parent.name} ({parent.template.name}) ID: {parent.id} has {parent.state} state."
                )
        return parent_resources

    async def _on_parents_changed(self, resource: Resource, previous_parent_ids: set[str], requester: UserDTO) -> None:
        added_parent_ids: list[str | UUID] = [p.id for p in resource.parents if str(p.id) not in previous_parent_ids]
        if not added_parent_ids:
            return
        await add_resource_parent_policy(
            resource_id=resource.id,
            parent_ids=added_parent_ids,
            permission_service=self.permission_service,
            requester=requester,
        )
        await add_resource_parent_subscriptions(
            resource_id=resource.id,
            parent_ids=added_parent_ids,
            subscription_service=self.subscription_service,
            requester=requester,
        )
        await self.permission_service.casbin_enforcer.send_reload_event()

    async def get_actions(self, resource_id: str | UUID, requester: UserDTO, include_cascade: bool = True) -> list[str]:
        resource = await self.crud.get_by_id(
            resource_id,
            fields={
                "status": None,
                "state": None,
                "created_by": None,
                "abstract": None,
                "project": {"id": None, "owners": {"id": None}},
                "source_code_version": {"id": None, "source_code": {"id": None, "source_code_language": None}},
            },
        )
        if not resource:
            raise EntityNotFound("Resource not found")
        resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(resource_id)
        return await get_resource_actions(
            requester,
            resource.id,
            resource.status,
            resource.state,
            resource_temp_state is not None,
            project=getattr(resource, "project", None),
            has_children=include_cascade and await self.crud.has_children(resource.id),
            created_by=resource.created_by,
            drift_check_supported=resource_supports_drift_check(resource),
        )

    async def create_resource(
        self,
        resource: ResourceCreate,
        requester: UserDTO,
        allowed_parent_states: list[Any] | None = None,
    ) -> Resource:
        """
        Create a new resource.
        :param resource: ResourceCreate to create
        :param requester: User who creates the resource
        :return: ORM model of the created resource
        """

        async def get_inherited_project_dependency_config_names(project_id: str | UUID | None) -> set[str]:
            project = await self.project_service.get_by_id(project_id) if project_id else None
            if project is None:
                return set()
            return {config.name for config in project.dependency_config if config.inherited_by_children}

        if allowed_parent_states is None:
            allowed_parent_states = [ModelState.PROVISIONED]

        template = await self.template_service.get_by_id(resource.template_id)
        if template is None:
            raise EntityNotFound("Template not found")

        if template.status != ModelStatus.ENABLED:
            raise EntityWrongState("Template is not enabled")

        if resource.project_id is not None:
            _ = require_enabled_project(await self.project_service.crud.get_by_id(resource.project_id))

        parent_resources = await self._validate_parents(template, resource.parents, allowed_parent_states)

        if resource.secret_ids:
            # secrets inherited from a parent are exempt (read on the parent is enough)
            await require_entity_write_access(
                requester,
                "secret",
                resource.secret_ids,
                {str(s.id) for parent in parent_resources for s in parent.secret_ids or []},
            )

        # Validate required_configuration_variables, abstract templates usually provide the configuration
        if template.configuration.required_configuration_variables:
            provided_config_names = await get_inherited_project_dependency_config_names(resource.project_id)

            provided_config_names.update({dc.name for dc in resource.dependency_config})
            missing = [
                name
                for name in template.configuration.required_configuration_variables
                if name not in provided_config_names
            ]
            if missing:
                raise ValueError(f"Missing required dependency config variable(s): {', '.join(missing)}")

        if template.abstract is False:
            # validate that integrations are allowed for the template and are enabled.
            # If parent has integration, child resource should have it too
            parent_integrations = [parent.integration_ids for parent in parent_resources if parent.integration_ids]

            if parent_integrations and not resource.integration_ids:
                raise ValueError("Parent has defined integration. Integration ID is required")

            if template.configuration.allowed_provider_integration_types and not resource.integration_ids:
                raise ValueError("Template requires integration. Integration ID is required")

            if resource.integration_ids:
                # require write access to every integration the user explicitly chose;
                # integrations inherited from a parent are exempt (read on the parent is enough)
                await require_entity_write_access(
                    requester,
                    "integration",
                    resource.integration_ids,
                    {str(i.id) for parent in parent_resources for i in parent.integration_ids or []},
                )

                integrations = await self.integration_service.get_all_dto(
                    filter={"id": [i for i in resource.integration_ids]}
                )

                validate_not_state_backend_integrations(integrations)

                # if template allows only specific integration types,
                # check that number of integrations is equal to number of allowed types.
                if template.configuration.allowed_provider_integration_types:
                    if len(resource.integration_ids) != len(template.configuration.allowed_provider_integration_types):
                        raise ValueError(
                            f"Number of integrations must be equal to number of allowed integration "
                            "types for the template "
                            f"Expected {len(template.configuration.allowed_provider_integration_types)}, "
                            f"got {len(resource.integration_ids)}"
                        )

                for integration in integrations:
                    if integration.status != ModelStatus.ENABLED:
                        raise EntityWrongState(
                            f"Integration {integration.id} is not enabled and cannot be assigned to resource"
                        )

                    if (
                        template.configuration.allowed_provider_integration_types
                        and integration.integration_provider
                        not in template.configuration.allowed_provider_integration_types
                    ):
                        raise ValueError(
                            f"Integration {integration.id} has provider {integration.integration_provider} "
                            "which is not allowed for the template"
                        )

                # Validate template one_resource_per_integration configuration.
                if template.configuration.one_resource_per_integration and resource.integration_ids:
                    if integrations_to_check := [
                        integration
                        for integration in integrations
                        if integration.integration_provider in template.configuration.one_resource_per_integration
                    ]:
                        resources_with_integration = await self.crud.get_resource_by_template_and_integrations(
                            template_id=resource.template_id,
                            integration_ids=[integration.id for integration in integrations_to_check],
                        )

                        if resources_with_integration:
                            raise DependencyError(
                                message="Cannot create resource because integration(s) "
                                f"'{','.join([integration.name for integration in integrations_to_check])}' "
                                "are already used by other resource(s) for the same template.",
                                metadata=[
                                    ResourceShort.model_validate(res).model_dump() for res in resources_with_integration
                                ],
                            )

            # Validate if user has write permission to linked workspace;
            # a workspace inherited from a parent is exempt (read on the parent is enough)
            if resource.workspace_id is not None:
                await require_entity_write_access(
                    requester,
                    "workspace",
                    [resource.workspace_id],
                    {str(parent.workspace_id) for parent in parent_resources if parent.workspace_id},
                )

            # validate configuration variables
            if source_code_version_id := resource.source_code_version_id:
                source_code_version = await self.service_source_code_version.get_by_id(source_code_version_id)
                if source_code_version is None:
                    raise EntityNotFound("Source code version not found")

                if source_code_version.template.id != resource.template_id:
                    raise ValueError(
                        "Source code version template ID does not match resource template ID. "
                        f"Expected {source_code_version.template.id}, got {resource.template_id}"
                    )

                if source_code_version.status == ModelStatus.DISABLED:
                    raise EntityWrongState("Source code version is disabled")

                if source_code_version.status != ModelStatus.DONE:
                    raise EntityWrongState(
                        "Source code version is not in DONE state. You should sync it before using in resource"
                    )

                resource_varibles_schema = await self.get_variable_schema(
                    source_code_version_id=source_code_version_id,
                    resource_ids=resource.parents,
                    project_id=resource.project_id,
                )
                # Validate that all variables are present in the request and have correct types
                unique_variables = [v for v in resource_varibles_schema if v.unique]
                templates_resources: list[ResourceResponse]
                if unique_variables:
                    templates_resources = await self.get_all(
                        filter={
                            "template_id": resource.template_id,
                            # TODO: filter by variables to decrease load
                            # "variables": [v.name for v in unique_variables],
                        }
                    )
                else:
                    templates_resources = []

                await validate_resource_variables_on_create(
                    schema=resource_varibles_schema, resource=resource, templates_resources=templates_resources
                )
            else:
                # if template is not abstract, source_code_version_id is required
                raise ValueError("Source code version ID is required for non-abstract templates")

            # validate that storage_id is valid
            if source_code_version.source_code.source_code_language in ["opentofu"]:
                if resource.storage_id is None:
                    raise ValueError("Storage ID is required for Terraform and OpenTofu resources")

                storage = await self.storage_service.get_by_id(str(resource.storage_id))
                if not storage:
                    raise EntityNotFound("Storage not found")

                if storage.state != ModelState.PROVISIONED:
                    raise EntityWrongState("Storage is not provisioned")

                if resource.storage_path is None or resource.storage_path == "":
                    raise ValueError("Storage path is required for non-abstract resources with storage")

        # Abstract resources can use the naming convention too, e.g. with their own dependency config
        if template.configuration.naming_convention:
            parents_lists: list[list[ResourceWithConfigs]] = await asyncio.gather(
                *[self.get_parents_with_configs(rid) for rid in resource.parents]
            )
            parents: list[ResourceWithConfigs] = [p for sublist in parents_lists for p in sublist]
            project = await self.project_service.get_by_id(resource.project_id) if resource.project_id else None

            await convert_field_by_naming_convention_pattern(
                resource,
                fields=["name", "storage_path"],
                parents=parents,
                project_dependency_config=project.dependency_config if project is not None else None,
            )

        if resource.tool_id is not None:
            _ = await self.tool_service.validate_ready(resource.tool_id)

        if resource.worker_template_id is not None:
            _ = await self.worker_template_service.validate_selectable(resource.worker_template_id, requester)

        body = resource.model_dump(exclude_unset=True)
        if template.abstract is True:
            body["abstract"] = True

        body["created_by"] = requester.id
        new_resource = await self.crud.create(body)
        new_resource.state = ModelState.PROVISION

        if InfrakitchenConfig().approval_flow is True:
            new_resource.status = ModelStatus.APPROVAL_PENDING
        elif template.abstract is True:
            # Nothing to execute for abstract resources, without approval they are provisioned right away
            await approve_entity(new_resource, abstract=True)
        else:
            new_resource.status = ModelStatus.READY

        result = await self.crud.get_by_id(new_resource.id)
        if not result:
            raise EntityNotFound("Resource not found after creation")

        await self.revision_handler.handle_revision(new_resource)
        await self.audit_log_handler.create_log(
            new_resource.id, requester.id, ModelActions.CREATE, revision_number=new_resource.revision_number
        )
        response = ResourceResponse.model_validate(result)
        await self.event_sender.send_event(response, ModelActions.CREATE)
        if new_resource.status == ModelStatus.APPROVAL_PENDING:
            await self.publish_approval_required_event(new_resource, requester, ModelActions.CREATE)
        await add_resource_parent_policy(
            resource_id=new_resource.id,
            parent_ids=[p.id for p in new_resource.parents],
            permission_service=self.permission_service,
            requester=requester,
        )
        await add_resource_parent_subscriptions(
            resource_id=new_resource.id,
            parent_ids=[p.id for p in new_resource.parents],
            subscription_service=self.subscription_service,
            requester=requester,
        )
        await self._trigger_workspace_sync(result, ModelActions.CREATE, requester=requester)

        await self.permission_service.casbin_enforcer.send_reload_event()
        return result

    async def create(
        self,
        resource: ResourceCreate,
        requester: UserDTO,
        allowed_parent_states: list[Any] | None = None,
    ) -> ResourceResponse:
        result = await self.create_resource(
            resource=resource, requester=requester, allowed_parent_states=allowed_parent_states
        )
        return ResourceResponse.model_validate(result)

    async def update_resource(self, resource_id: str, resource: ResourceUpdate, requester: UserDTO) -> Resource:
        """
        Update an existing resource.
        :param resource_id: ID of the resource to update
        :param resource: Resource to update
        :param requester: User who updates the resource
        :return: ORM model of the updated resource
        """

        def check_critical_fields_changed(existing: Resource, patched: ResourceUpdate) -> bool:
            critical_fields = ["storage_id", "storage_path"]
            for field in critical_fields:
                if getattr(patched, field) is not None and getattr(patched, field) != getattr(existing, field):
                    return True
            return False

        body = model_db_dump(
            resource,
            exclude_unset=True,
            exclude_defaults=True,
        )

        # Unlike `body`, keeps fields set to their default (e.g. labels=[]) so they can cancel a pending change
        set_fields = model_db_dump(resource, exclude_unset=True)

        if not set_fields:
            raise ValueError("At least one field must be provided in Resource update.")

        existing_resource = await self.crud.get_by_id(resource_id)

        if not existing_resource:
            raise EntityNotFound("Resource not found")

        self.revision_handler.original_entity_instance_dump = to_dict(existing_resource)

        if existing_resource.status in [ModelStatus.DISABLED, ModelStatus.QUEUED, ModelStatus.IN_PROGRESS]:
            raise ValueError(f"Entity cannot be updated, has wrong status {existing_resource.status}")

        # moving to another project (None detaches the resource from its project)
        if (
            "project_id" in resource.model_fields_set
            and resource.project_id is not None
            and resource.project_id != existing_resource.project_id
        ):
            _ = require_enabled_project(await self.project_service.crud.get_by_id(resource.project_id))

        # a destroy that failed or is waiting to run can still be fixed before it is applied
        if existing_resource.state == ModelState.DESTROYED or (
            existing_resource.state == ModelState.DESTROY
            and existing_resource.status not in [ModelStatus.READY, ModelStatus.ERROR]
        ):
            raise ValueError(f"Entity cannot be updated, has wrong state {existing_resource.state}")

        existing_resource_pydantic = ResourceResponse.model_validate(existing_resource)

        current_parent_ids = {str(p.id) for p in existing_resource.parents or []}
        parents_changed = resource.parents is not None and {str(p) for p in resource.parents} != current_parent_ids
        new_parent_resources: list[Resource] = []
        if parents_changed:
            parent_template = await self.template_service.get_by_id(existing_resource.template_id)
            if parent_template is None:
                raise EntityNotFound("Template not found")
            new_parent_resources = await self._validate_parents(
                parent_template, resource.parents or [], [ModelState.PROVISIONED], resource_id=existing_resource.id
            )
        inheritable_parents = [*(existing_resource.parents or []), *new_parent_resources]
        refreshed_variables: list[Any] | None = None

        if existing_resource_pydantic.abstract is False:
            if parents_changed and any(p.integration_ids for p in new_parent_resources):
                resulting_integration_ids = (
                    resource.integration_ids
                    if resource.integration_ids is not None
                    else existing_resource_pydantic.integration_ids
                )
                if not resulting_integration_ids:
                    raise ValueError("Parent has defined integration. Integration ID is required")

            if check_critical_fields_changed(existing_resource, resource):
                requester_permissions = await merge_project_permissions(
                    requester,
                    await user_entity_permissions(requester, resource_id, "resource"),
                    existing_resource.project,
                    "resource",
                )
                if "admin" not in requester_permissions:
                    raise ValueError("Only admin can change storage or storage path of the resource")

                if (
                    existing_resource.source_code_version
                    and existing_resource.source_code_version.source_code.source_code_language in ["opentofu"]
                ):
                    storage_id = resource.storage_id or existing_resource.storage_id
                    storage = await self.storage_service.get_by_id(str(storage_id))
                    if not storage:
                        raise EntityNotFound("Storage not found")

                    if storage.state != ModelState.PROVISIONED:
                        raise EntityWrongState("Storage is not provisioned")

            if resource.source_code_version_id:
                source_code_version = await self.service_source_code_version.get_by_id(resource.source_code_version_id)
                if source_code_version is None:
                    raise ValueError("Invalid source_code version ID")

                if source_code_version.template.id != existing_resource.template_id:
                    raise ValueError(
                        "Source code version template ID does not match resource template ID. "
                        f"Expected {source_code_version.template.id}, got {existing_resource.template_id}"
                    )

                if source_code_version.status != ModelStatus.DONE:
                    raise EntityWrongState(
                        "Source code version is not in DONE state. You should sync it before using in resource"
                    )

            # validate configuration variables
            source_code_version_id = resource.source_code_version_id or (
                existing_resource.source_code_version_id if parents_changed else None
            )
            if source_code_version_id:
                # When source_code_version_id changes without explicit variables,
                # carry over the existing resource's variables so they can be
                # validated/merged against the new schema automatically.
                variables_patched = "variables" in resource.model_fields_set
                if not variables_patched:
                    resource.variables = [v.model_copy() for v in existing_resource_pydantic.variables]

                schema_project_id = (
                    resource.project_id if "project_id" in resource.model_fields_set else existing_resource.project_id
                )
                previous_parent_ids = [p.id for p in existing_resource_pydantic.parents]
                resource_variables_schema = await self.get_variable_schema(
                    source_code_version_id=source_code_version_id,
                    resource_ids=resource.parents
                    if parents_changed and resource.parents is not None
                    else previous_parent_ids,
                    project_id=schema_project_id,
                )

                if parents_changed and not variables_patched:
                    previous_schema = await self.get_variable_schema(
                        source_code_version_id=source_code_version_id,
                        resource_ids=previous_parent_ids,
                        project_id=schema_project_id,
                    )
                    previous_values = {v.name: v.value for v in previous_schema}
                    new_values = {v.name: v.value for v in resource_variables_schema}
                    for variable in resource.variables or []:
                        if (
                            variable.name in new_values
                            and variable.name in previous_values
                            and variable.value == previous_values[variable.name]
                        ):
                            variable.value = new_values[variable.name]

                await update_resource_variables_on_patch(
                    schema=resource_variables_schema,
                    resource=existing_resource_pydantic,
                    patched_resource=resource,
                    allow_frozen_variable_changes=existing_resource.state == ModelState.PROVISION,
                )
                if parents_changed and not variables_patched:
                    refreshed_variables = model_db_dump(resource, exclude_unset=True).get("variables")

            if resource.secret_ids:
                # exempt secrets already on the resource and secrets inherited from parents
                await require_entity_write_access(
                    requester,
                    "secret",
                    resource.secret_ids,
                    {str(s.id) for s in existing_resource.secret_ids or []}
                    | {str(s.id) for parent in inheritable_parents for s in parent.secret_ids or []},
                )

            # validate that integrations are allowed for the template and are enabled
            if resource.integration_ids is not None:
                # require write access for any integration newly added by this patch;
                # exempt integrations already on the resource and integrations inherited from parents
                await require_entity_write_access(
                    requester,
                    "integration",
                    resource.integration_ids,
                    {str(i.id) for i in existing_resource_pydantic.integration_ids or []}
                    | {str(i.id) for parent in inheritable_parents for i in parent.integration_ids or []},
                )

                if template := await self.template_service.get_by_id(existing_resource_pydantic.template.id):
                    if template.configuration.allowed_provider_integration_types:
                        if len(resource.integration_ids) != len(
                            template.configuration.allowed_provider_integration_types
                        ):
                            raise ValueError(
                                f"Number of integrations must be equal to number of allowed integration "
                                "types for the template "
                                f"Expected {len(template.configuration.allowed_provider_integration_types)}, "
                                f"got {len(resource.integration_ids)}"
                            )

                    integrations = await self.integration_service.get_all_dto(
                        filter={"id": [i for i in resource.integration_ids]}
                    )
                    validate_not_state_backend_integrations(integrations)
                    for integration in integrations:
                        if integration.status != ModelStatus.ENABLED:
                            raise EntityWrongState(
                                f"Integration {integration.id} is not enabled and cannot be assigned to resource"
                            )

                        if (
                            template.configuration.allowed_provider_integration_types
                            and integration.integration_provider
                            not in template.configuration.allowed_provider_integration_types
                        ):
                            raise ValueError(
                                f"Integration {integration.id} has provider {integration.integration_provider} "
                                "which is not allowed for the template"
                            )

                else:
                    raise EntityNotFound("Template not found")

            if "workspace_id" in resource.model_fields_set and resource.workspace_id is not None:
                # exempt the current workspace and workspaces inherited from parents
                await require_entity_write_access(
                    requester,
                    "workspace",
                    [resource.workspace_id],
                    {str(existing_resource.workspace_id)}
                    | {str(parent.workspace_id) for parent in inheritable_parents if parent.workspace_id},
                )

        # a disabled tool stays valid for entities already using it
        if (
            resource.tool_id is not None
            and "tool_id" in resource.model_fields_set
            and resource.tool_id != existing_resource.tool_id
        ):
            _ = await self.tool_service.validate_ready(resource.tool_id)

        # a disabled template stays selected, its tasks wait until it is enabled again
        if (
            resource.worker_template_id is not None
            and "worker_template_id" in resource.model_fields_set
            and resource.worker_template_id != existing_resource.worker_template_id
        ):
            _ = await self.worker_template_service.validate_selectable(resource.worker_template_id, requester)

        if not has_field_changes(body, existing_resource):
            # Values set back to the applied ones cancel the pending changes for those fields
            reverted = [k for k, v in set_fields.items() if _equals_applied(existing_resource, k, v)]
            if reverted and await self.resource_temp_state_handler.discard_keys(existing_resource.id, reverted):
                existing_resource = await self.crud.get_by_id(existing_resource.id)
                if not existing_resource:
                    raise EntityNotFound("Resource not found after update")
                response_pydantic = ResourceResponse.model_validate(existing_resource)
                await self.event_sender.send_event(response_pydantic, ModelActions.UPDATE)
                return existing_resource
            raise ValueError("No changes detected; the resource is already up to date.")

        # Check if the project allows unapproved metadata edits and if the fields being updated are allowed
        project_configuration = getattr(getattr(existing_resource, "project", None), "configuration", {}) or {}
        allow_unapproved_metadata_edits = project_configuration.get("allow_unapproved_metadata_edits", []) or []
        allowed_unapproved_fields = set(allow_unapproved_metadata_edits) & set(RESOURCE_UPDATE_APPROVAL_BYPASS_FIELDS)
        should_apply_metadata_update_directly = bool(allowed_unapproved_fields) and set(body).issubset(
            allowed_unapproved_fields
        )

        if should_apply_metadata_update_directly or (
            existing_resource_pydantic.status == ModelStatus.APPROVAL_PENDING
            and existing_resource_pydantic.state == ModelState.PROVISION
            and body is not None
        ):
            # Applied without approval: still a change, so it gets a revision and an audit row
            await self._update(
                existing_resource,
                {**body, "variables": refreshed_variables} if refreshed_variables is not None else body,
            )
            await self._log_update(existing_resource, existing_resource_pydantic, requester.id)
            existing_resource = await self.crud.get_by_id(existing_resource.id)
            if not existing_resource:
                raise EntityNotFound("Resource not found after update")
            if parents_changed:
                await self._on_parents_changed(existing_resource, current_parent_ids, requester)
            await self.publish_notification_event(existing_resource, ModelActions.UPDATE, requester)

        elif body is not None:
            full_body = model_db_dump(
                resource,
                exclude_unset=True,
            )
            # Fields set back to the applied value are not pending changes anymore
            reverted = [k for k, v in full_body.items() if _equals_applied(existing_resource, k, v)]
            changed_body = {k: v for k, v in full_body.items() if k not in reverted}
            if reverted:
                await self.resource_temp_state_handler.discard_keys(existing_resource.id, reverted)
            if changed_body:
                await self.resource_temp_state_handler.set_resource_temp_state(
                    resource_id=existing_resource.id, value=changed_body, created_by=requester.id
                )
            await self.publish_approval_required_event(existing_resource, requester, ModelActions.UPDATE)

        response_pydantic = ResourceResponse.model_validate(existing_resource)
        await self.event_sender.send_event(response_pydantic, ModelActions.UPDATE)

        await self._trigger_workspace_sync(existing_resource, ModelActions.UPDATE, requester=requester)

        return existing_resource

    async def action_reject(
        self, existing_resource: Resource, pydantic_resource: ResourceDTO, requester: UserDTO
    ) -> UUID | str | None:
        """Reject the pending change and return the ID of the user who requested it."""
        resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(
            resource_id=pydantic_resource.id
        )
        change_requester_id = await self._get_change_requester_id(pydantic_resource, resource_temp_state)

        if resource_temp_state is not None and pydantic_resource.state in [
            ModelState.PROVISIONED,
            ModelState.PROVISION,
            ModelState.DESTROY,
        ]:
            if pydantic_resource.status not in [ModelStatus.DONE, ModelStatus.READY, ModelStatus.ERROR]:
                raise ValueError(f"Cannot reject changes for a resource in {pydantic_resource.status} status")

            await self.resource_temp_state_handler.delete_by_resource_id(resource_id=pydantic_resource.id)

        elif pydantic_resource.status == ModelStatus.APPROVAL_PENDING and pydantic_resource.state == ModelState.DESTROY:
            await reject_entity(existing_resource)

        elif (
            pydantic_resource.status == ModelStatus.APPROVAL_PENDING and pydantic_resource.state == ModelState.PROVISION
        ):
            await reject_entity(existing_resource)

            if resource_temp_state is not None:
                await self.resource_temp_state_handler.delete_by_resource_id(resource_id=pydantic_resource.id)

        else:
            raise ValueError(
                f"Resource has wrong state for rejection {pydantic_resource.status} {pydantic_resource.state}"
            )

        await self._trigger_workspace_sync(existing_resource, ModelActions.REJECT, requester=requester)
        return change_requester_id

    async def action_approve(
        self, existing_resource: Resource, pydantic_resource: ResourceDTO, requester: UserDTO
    ) -> UUID | str | None:
        """Approve the pending change and return the ID of the user who requested it."""

        def resource_variables_differ() -> bool:
            # compare variables in temp state and existing resource, if they differ, we need to change resource status
            if resource_temp_state is None:
                return False

            if resource_temp_state.value.get("source_code_version_id") or parents_differ:
                return True

            # running the code with another tofu/terraform tool requires a new execution
            if "tool_id" in resource_temp_state.value and str(resource_temp_state.value["tool_id"] or "") != str(
                pydantic_resource.tool_id or ""
            ):
                return True

            input_variables = resource_temp_state.value.get("variables", [])
            if not input_variables:
                return False

            existing_variables = pydantic_resource.variables or []
            if len(input_variables) != len(existing_variables):
                return True
            input_map = {v["name"]: v for v in input_variables}
            existing_map = {v.name: v.model_dump() for v in existing_variables}

            return input_map != existing_map

        resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(
            resource_id=pydantic_resource.id
        )
        change_requester_id = await self._get_change_requester_id(pydantic_resource, resource_temp_state)

        previous_parent_ids = {str(getattr(p, "id", p)) for p in pydantic_resource.parents}
        # crud.update pops relation lists from the applied value, so read it first
        parents_differ = (
            resource_temp_state is not None
            and "parents" in resource_temp_state.value
            and {str(p) for p in resource_temp_state.value["parents"] or []} != previous_parent_ids
        )

        if (
            pydantic_resource.status == ModelStatus.APPROVAL_PENDING
            and pydantic_resource.state == ModelState.PROVISION
            and resource_temp_state is None
        ):
            # APPROVAL_PENDING state can be only for new resource without temp state,
            # for existing resource will be craeted temp state
            await approve_entity(existing_resource, abstract=existing_resource.abstract)

        elif (
            pydantic_resource.status in [ModelStatus.READY, ModelStatus.ERROR]
            and pydantic_resource.state == ModelState.PROVISION
            and resource_temp_state is not None
        ):
            # when resource edited after creation and first approval
            existing_resource = await self._update(existing_resource, resource_temp_state.value)
            # the approve row stays the request's main row, so its tasks report there
            await self._log_update(
                existing_resource, pydantic_resource, resource_temp_state.created_by, set_current=False
            )
            if resource_variables_differ():
                await approve_entity(existing_resource, abstract=existing_resource.abstract)
            await self.resource_temp_state_handler.delete_by_resource_id(resource_id=pydantic_resource.id)
            await self.crud.refresh(existing_resource)

        elif resource_temp_state is not None and (
            pydantic_resource.state == ModelState.PROVISIONED
            or (
                pydantic_resource.state == ModelState.DESTROY
                and pydantic_resource.status in [ModelStatus.READY, ModelStatus.ERROR]
            )
        ):
            # for DESTROY, the next apply runs destroy with the approved values
            if resource_variables_differ():
                await approve_entity(existing_resource, abstract=existing_resource.abstract)
            existing_resource = await self._update(existing_resource, resource_temp_state.value)
            await self._log_update(
                existing_resource, pydantic_resource, resource_temp_state.created_by, set_current=False
            )
            await self.resource_temp_state_handler.delete_by_resource_id(resource_id=pydantic_resource.id)
            await self.crud.refresh(existing_resource)

        elif pydantic_resource.state == ModelState.DESTROY and pydantic_resource.status == ModelStatus.APPROVAL_PENDING:
            await approve_entity(existing_resource, abstract=existing_resource.abstract)

        else:
            raise ValueError(
                f"""Resource has wrong state for approval"
                    {pydantic_resource.status} Temp state ID: {resource_temp_state.id if resource_temp_state else None}
                """
            )

        if parents_differ:
            await self._on_parents_changed(existing_resource, previous_parent_ids, requester)

        await self._trigger_workspace_sync(existing_resource, ModelActions.APPROVE, requester=requester)
        return change_requester_id

    async def action_destroy(self, existing_resource: Resource, pydantic_resource: ResourceDTO, requester: UserDTO):
        if pydantic_resource.state in [ModelState.DESTROY, ModelState.DESTROYED]:
            raise ValueError(f"Resource is already in {pydantic_resource.state} state")

        if pydantic_resource.status not in [ModelStatus.DONE, ModelStatus.READY, ModelStatus.ERROR]:
            raise ValueError(f"Cannot destroy a resource in {pydantic_resource.status} status")

        resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(
            resource_id=pydantic_resource.id
        )

        if resource_temp_state is not None:
            raise ValueError("Cannot delete a resource with hanging updates. Please approve or reject the changes")

        dependencies = existing_resource.children
        if dependencies:
            dependencies_in_wrong_state = []
            for child in dependencies:
                if not (child.state == ModelState.DESTROYED and child.status == ModelStatus.DONE):
                    dependencies_in_wrong_state.append(ResourceShort.model_validate(child).model_dump())

            if dependencies_in_wrong_state:
                raise DependencyError(
                    message="Cannot delete a resource with children that have not been destroyed or finalized",
                    metadata=dependencies_in_wrong_state,
                )

        await destroy_entity(existing_resource)
        await self._trigger_workspace_sync(existing_resource, ModelActions.DESTROY, requester=requester)

    async def action_recreate(self, existing_resource: Resource, requester: UserDTO):
        await recreate_entity(existing_resource)
        if existing_resource.parents:
            parents_in_wrong_state = []
            for parent in existing_resource.parents:
                if parent.state != ModelState.PROVISIONED:
                    parents_in_wrong_state.append(ResourceShort.model_validate(parent).model_dump())
            if parents_in_wrong_state:
                raise DependencyError(
                    "Parent resource has wrong state.",
                    metadata=parents_in_wrong_state,
                )

        await self._trigger_workspace_sync(existing_resource, ModelActions.RECREATE, requester=requester)

    async def patch_action_resource(
        self, resource_id: str | UUID, body: PatchBodyModel, requester: UserDTO, trace_id: str | None = None
    ) -> Resource:
        """
        Patch an existing resource.
        :param resource_id: ID of the resource to patch
        :param body: PatchBodyModel to patch
        :param requester: User who patches the resource
        :return: ORM model of the patched resource
        """
        existing_resource = await self.crud.get_by_id(resource_id)
        if not existing_resource:
            raise EntityNotFound("Resource not found")

        # wrap existing_resource to pydantic model to avoid sqlalchemy object state issues
        pydantic_resource = ResourceDTO.model_validate(existing_resource)

        await self.audit_log_handler.create_log(
            pydantic_resource.id, requester.id, body.action, revision_number=pydantic_resource.revision_number
        )

        match body.action:
            case ModelActions.REJECT:
                change_requester_id = await self.action_reject(existing_resource, pydantic_resource, requester)
                await self.publish_notification_event(
                    existing_resource, ModelActions.REJECT, requester, change_requester_id=change_requester_id
                )
                await self.publish_approval_result_event(
                    existing_resource, requester, change_requester_id, approved=False
                )

            case ModelActions.RETRY:
                if existing_resource.status == ModelStatus.QUEUED:
                    await self.event_sender.send_task(
                        existing_resource.id,
                        requester=requester,
                        trace_id=trace_id or self.audit_log_handler.trace_id,
                        audit_log_id=self.audit_log_handler.audit_log_id,
                        action=ModelActions.EXECUTE,
                    )
                else:
                    raise EntityWrongState("Only resources in QUEUED status can be retried")

            case ModelActions.APPROVE:
                # Apply temp state changes to existing_resource if values differ
                change_requester_id = await self.action_approve(existing_resource, pydantic_resource, requester)
                await self.publish_notification_event(
                    existing_resource, ModelActions.APPROVE, requester, change_requester_id=change_requester_id
                )
                await self.publish_approval_result_event(
                    existing_resource, requester, change_requester_id, approved=True
                )
            case ModelActions.DESTROY:
                await self.action_destroy(existing_resource, pydantic_resource, requester)
                needs_approval = existing_resource.status == ModelStatus.APPROVAL_PENDING
                await self.publish_notification_event(
                    existing_resource, ModelActions.DESTROY, requester, approval_requested=needs_approval
                )
                if needs_approval:
                    await self.publish_approval_required_event(existing_resource, requester, ModelActions.DESTROY)
            case ModelActions.EXECUTE:
                if existing_resource.abstract is True:
                    raise ValueError("Apply action is not allowed for abstract resources")

                await execute_entity(existing_resource)
                await self.event_sender.send_task(
                    pydantic_resource.id,
                    requester=requester,
                    trace_id=trace_id or self.audit_log_handler.trace_id,
                    audit_log_id=self.audit_log_handler.audit_log_id,
                )
            case ModelActions.DRYRUN:
                if existing_resource.status not in [
                    ModelStatus.READY,
                    ModelStatus.ERROR,
                    ModelStatus.APPROVAL_PENDING,
                    ModelStatus.DONE,
                ]:
                    raise EntityWrongState(
                        "Dry run is only allowed for resources in READY, ERROR, APPROVAL_PENDING, or DONE",
                    )

                if existing_resource.abstract is True:
                    raise ValueError("Dry run action is not allowed for abstract resources")

                await self.event_sender.send_task(
                    existing_resource.id,
                    requester=requester,
                    action=ModelActions.DRYRUN,
                    trace_id=trace_id or self.audit_log_handler.trace_id,
                    audit_log_id=self.audit_log_handler.audit_log_id,
                )
            case ModelActions.CHECK_DRIFT:
                validate_drift_action(existing_resource)
                await self.event_sender.send_task(
                    existing_resource.id,
                    requester=requester,
                    action=ModelActions.CHECK_DRIFT,
                    trace_id=trace_id or self.audit_log_handler.trace_id,
                    audit_log_id=self.audit_log_handler.audit_log_id,
                )
            case ModelActions.DRYRUN_WITH_TEMP_STATE:
                resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(
                    resource_id=pydantic_resource.id
                )
                if resource_temp_state is None:
                    raise ValueError("Resource has no temporary state for dry run with temp state")

                if existing_resource.abstract is True:
                    raise ValueError("Dry run action is not allowed for abstract resources")

                if existing_resource.status not in [
                    ModelStatus.READY,
                    ModelStatus.ERROR,
                    ModelStatus.APPROVAL_PENDING,
                    ModelStatus.DONE,
                ]:
                    raise EntityWrongState(
                        "Dry run is only allowed for resources in READY, ERROR, APPROVAL_PENDING, or DONE",
                    )

                await self.event_sender.send_task(
                    existing_resource.id,
                    requester=requester,
                    action=ModelActions.DRYRUN_WITH_TEMP_STATE,
                    trace_id=trace_id or self.audit_log_handler.trace_id,
                    audit_log_id=self.audit_log_handler.audit_log_id,
                )
            case ModelActions.RECREATE:
                await self.action_recreate(existing_resource, requester)
                needs_approval = existing_resource.status == ModelStatus.APPROVAL_PENDING
                await self.publish_notification_event(
                    existing_resource, ModelActions.RECREATE, requester, approval_requested=needs_approval
                )
                if needs_approval:
                    await self.publish_approval_required_event(existing_resource, requester, ModelActions.RECREATE)

            case _:
                raise ValueError(f"Action {body.action} is not supported")

        response = ResourceResponse.model_validate(existing_resource)
        await self.event_sender.send_event(response, body.action)
        return existing_resource

    async def patch_action(
        self, resource_id: str | UUID, body: PatchBodyModel, requester: UserDTO, trace_id: str | None = None
    ) -> ResourceResponse:
        result = await self.patch_action_resource(
            resource_id=resource_id, body=body, requester=requester, trace_id=trace_id
        )
        return ResourceResponse.model_validate(result)

    async def delete(self, resource_id: str, requester: UserDTO) -> None:
        existing_resource = await self.crud.get_by_id(resource_id)
        if not existing_resource:
            raise EntityNotFound("Resource not found")

        resource_temp_state = await self.resource_temp_state_handler.get_by_resource_id(
            resource_id=existing_resource.id
        )
        if resource_temp_state is not None:
            await self.resource_temp_state_handler.delete_by_resource_id(resource_id=existing_resource.id)

        await self.favorite_service.delete_all_by_component(component_type="resource", component_id=resource_id)

        await delete_entity(existing_resource)
        await self.audit_log_handler.create_log(
            resource_id,
            requester.id,
            ModelActions.DELETE,
            action_metadata=build_resource_audit_snapshot(existing_resource),
        )
        await self.revision_handler.delete_revisions(resource_id)
        await self.log_service.delete_by_entity_id(resource_id)
        await self.task_service.delete_by_entity_id(resource_id)
        await delete_resource_policies(resource_id, self.permission_service)
        await self.subscription_service.delete_many_by_entity_id("resource", resource_id)
        await self.crud.delete(existing_resource)

    async def get_tree(
        self, resource_id: str, direction: Literal["parents", "children"] = "children"
    ) -> ResourceTreeResponse | None:
        """
        Get the tree of resources for a given resource ID.
        :param resource_id: ID of the resource
        :param direction: Direction of the tree traversal ("parents" or "children")
        :return: ResourceTreeResponse object representing the tree
        """
        if direction == "parents":
            tree = await self.crud.get_tree_to_parent(resource_id)
        else:
            tree = await self.crud.get_tree_to_children(resource_id)
        if not tree:
            raise EntityNotFound("Resource not found")

        link_key = "parent_id" if direction == "parents" else "child_id"
        # The recursive query returns one row per path, so a shared dependency (and its
        # whole subtree) appears multiple times. Collapse rows into unique nodes and edges.
        root_id: Any = None
        info_by_id: dict[Any, dict[str, Any]] = {}
        children_of: dict[Any, list[Any]] = defaultdict(list)
        for raw_node in tree:
            info_by_id.setdefault(raw_node["id"], raw_node)
            link_id = raw_node[link_key]
            if link_id is None:
                root_id = raw_node["id"]
            elif raw_node["id"] not in children_of[link_id]:
                children_of[link_id].append(raw_node["id"])

        if root_id is None:
            return None

        def build_node(node_id: Any, ancestors: frozenset[Any]) -> ResourceTreeResponse:
            raw_node = info_by_id[node_id]
            ancestors = ancestors | {node_id}
            return ResourceTreeResponse(
                id=raw_node["id"],
                template_id=raw_node["template_id"],
                node_id=uuid4(),
                name=raw_node["name"],
                state=raw_node["state"],
                status=raw_node["status"],
                template_name=raw_node["template_name"],
                children=[
                    build_node(child_id, ancestors) for child_id in children_of[node_id] if child_id not in ancestors
                ],
            )

        return build_node(root_id, frozenset())

    async def get_parent_ids(self, resource_id: str | UUID) -> list[UUID]:
        """
        Get all parent IDs for a resource.
        :param resource_id: ID of the resource
        :return: List of parent IDs
        """
        parents = await self.crud.get_parent_ids(resource_id)
        if not parents:
            raise EntityNotFound("Resource not found")
        return parents

    async def get_parents_with_configs(self, resource_id: str | UUID) -> list[ResourceWithConfigs]:
        """
        Get all parent resources with their configurations.
        :param resource_id: ID of the resource
        :return: List of ResourceWithConfigs objects
        """
        parent_ids = await self.get_parent_ids(resource_id)
        if not parent_ids:
            return []
        parents = await self.crud.get_parents_with_configs(resource_ids=parent_ids)
        return [ResourceWithConfigs.model_validate(parent) for parent in parents]

    async def get_variable_schema(
        self,
        source_code_version_id: str | UUID,
        resource_ids: Sequence[str | UUID],
        project_id: str | UUID | None = None,
    ) -> list[ResourceVariableSchema]:
        """
        Get the variable schema for a resource.
        :param source_code_version_id: ID of the source code version
        :param resource_ids: List of resource IDs to get the schema for
        :return: Dictionary representing the variable schema
        """

        invalid_ids = [rid for rid in resource_ids if not is_valid_uuid(rid)]
        if invalid_ids:
            raise ValueError(f"Invalid resource ID(s): {', '.join(str(i) for i in invalid_ids)}")

        if project_id is not None and not is_valid_uuid(project_id):
            raise ValueError(f"Invalid project ID: {project_id}")

        resource_scv = await self.service_source_code_version.get_by_id_with_configs(source_code_version_id)
        if not resource_scv:
            raise EntityNotFound("Source code version not found")

        project = await self.project_service.crud.get_by_id(project_id) if project_id else None
        project_dependency_config = project.dependency_config if project is not None else []

        validation_rules_map = await self.validation_rule_service.get_rules_map_for_template(
            template_id=resource_scv.template.id
        )

        if not resource_ids:
            return get_resource_variable_schema(
                resource_scv,
                [],
                [],
                validation_rules_map,
                project_dependency_config=project_dependency_config,
            )

        parents_lists: list[list[ResourceWithConfigs]] = await asyncio.gather(
            *[self.get_parents_with_configs(rid) for rid in resource_ids]
        )
        parents: list[ResourceWithConfigs] = [p for sublist in parents_lists for p in sublist]

        # Deduplicate SCV IDs before the batch fetch to avoid redundant DB work.
        parent_source_code_version_ids: list[UUID] = list(
            {parent.source_code_version_id for parent in parents if parent.source_code_version_id}
        )

        # Skip the batch call entirely when there are no parent SCVs.
        if parent_source_code_version_ids:
            parent_scvs = await self.service_source_code_version.get_scvs_with_configs_and_outputs(
                source_code_version_ids=parent_source_code_version_ids
            )
        else:
            parent_scvs = []

        schema = get_resource_variable_schema(
            resource_scv,
            parents,
            parent_scvs,
            validation_rules_map,
            project_dependency_config=project_dependency_config,
        )
        return sorted(schema, key=lambda item: item.index)

    @cache_decorator(avoid_args=True, ttl=300)  # Cache for 5 minutes
    async def metadata(self, resource_id: str) -> dict[str, Any]:
        """
        Get cloud metadata for a resource.

        Args:
            resource_id (str): The ID of the resource.

        Returns:
            dict[str, Any]: The cloud metadata.
        """

        res = await self.crud.get_by_id(resource_id)

        if not res:
            raise EntityNotFound("Resource not found")

        resource = ResourceResponse.model_validate(res)
        variables: dict[str, Any] = dict()

        for variable in resource.variables:
            variables.update({variable.name: variable.value})

        resources_metadata: dict[str, Any] = dict()

        if resource.integration_ids is None:
            raise EntityNotFound(f"Resource with id {resource_id} has no integration_ids")

        comp = await self.template_service.get_by_id(resource.template.id)

        if not comp:
            raise EntityNotFound("Template not found")

        template = TemplateResponse.model_validate(comp)

        assert template.cloud_resource_types is not None, f"Template with id {template.id} has no cloud_resource_types"
        assert len(template.cloud_resource_types) > 0, f"Template with id {template.id} has no cloud_resource_types"

        integrations = await self.integration_service.get_all(
            filter={"id": [str(i.id) for i in resource.integration_ids]}
        )
        if not integrations:
            raise EntityNotFound("Integrations not found")

        for integration in integrations:
            if integration.integration_type == "cloud":
                if not CloudResourceAdapter.providers.get(integration.integration_provider):
                    continue  # skip if provider is not supported

                provider_adapter: type[IntegrationProvider] | None = IntegrationProvider.adapters.get(
                    integration.integration_provider
                )
                if not provider_adapter:
                    raise NotImplementedError(f"Provider {integration.integration_provider} is not supported")

                provider_adapter_instance: IntegrationProvider = provider_adapter(
                    **{"configuration": integration.configuration}
                )
                await provider_adapter_instance.authenticate()

                cloud_resource: CloudResourceAdapter = CloudResourceAdapter.providers[integration.integration_provider](
                    provider_adapter_instance.environment_variables
                )

                for cr in template.cloud_resource_types:
                    try:
                        cloud_resources = await cloud_resource.metadata(resource_name=cr, **variables)
                    except Exception as e:
                        logger.error(f"Error while scanning resource {cr}: {e}")
                        continue

                    resources_metadata[cr] = cloud_resources

        return resources_metadata

    # Permissions
    async def create_resource_policy(
        self,
        resource_policy: EntityPolicyCreate,
        requester: UserDTO,
    ) -> list[Permission]:
        def collect_resource_ids(node):
            if node.id not in resource_ids:
                resource_ids.append(node.id)

            for child in node.children:
                collect_resource_ids(child)

        inherit = resource_policy.inherits_children
        resource = await self.get_by_id(resource_policy.entity_id)
        if not resource:
            raise EntityNotFound(f"Resource {resource_policy.entity_id} not found")

        policies: list[Permission] = []
        if inherit:
            # create policies for resource and all its children
            resource_tree = await self.get_tree(str(resource.id))
            resource_ids = []
            collect_resource_ids(resource_tree)

            for res_id in resource_ids:
                try:
                    policy = await self.permission_service.create_entity_policy(
                        EntityPolicyCreate(
                            role=resource_policy.role,
                            entity_id=res_id,
                            entity_name="resource",
                            action=resource_policy.action,
                        ),
                        requester,
                        reload_permission=False,
                    )
                    policies.append(policy)
                except EntityExistsError:
                    # skip existing policies
                    continue
            await self.permission_service.casbin_enforcer.send_reload_event()
            return policies
        # create policy
        policy = await self.permission_service.create_entity_policy(resource_policy, requester, reload_permission=False)
        policies.append(policy)
        await self.permission_service.casbin_enforcer.send_reload_event()
        return policies

    async def delete_resource_policy_cascade(self, permission_id: str, requester: UserDTO) -> int:
        def collect_resource_ids(node):
            if node.id not in resource_ids:
                resource_ids.append(node.id)

            for child in node.children:
                collect_resource_ids(child)

        permission = await self.permission_service.query_by_id(permission_id)
        if permission is None:
            raise EntityNotFound("Permission not found")

        if permission.ptype != "p" or permission.v0 is None or permission.v1 is None or permission.v2 is None:
            raise ValueError("Only entity policies can be cascade deleted")

        entity_name, _, entity_id = permission.v1.partition(":")
        if entity_name != "resource" or not entity_id:
            raise ValueError("Cascade delete is only supported for resource policies")

        resource = await self.get_by_id(entity_id)
        if not resource:
            raise EntityNotFound(f"Resource {entity_id} not found")

        resource_ids: list[str] = []
        resource_tree = await self.get_tree(entity_id)

        collect_resource_ids(resource_tree)

        policies_to_delete = await self.permission_service.query_all(
            filter={
                "ptype": "p",
                "v0": permission.v0,
                "v1__in": [f"resource:{resource_id}" for resource_id in resource_ids],
                "v2": permission.v2,
            },
            range=(0, 100000),
        )

        deleted_count = 0
        for policy in policies_to_delete:
            await self.permission_service.crud.delete(policy)
            deleted_count += 1

        if deleted_count:
            await self.permission_service.audit_log_handler.create_log(permission.id, requester.id, ModelActions.DELETE)
            await self.permission_service.casbin_enforcer.send_reload_event()

        return deleted_count

    async def create_resource_subscription(
        self,
        resource_id: str,
        requester: UserDTO,
        inherit_children: bool = False,
        user_id: str | None = None,
    ) -> list[Subscription]:
        def collect_resource_ids(node):
            if node.id not in resource_ids:
                resource_ids.append(node.id)

            for child in node.children:
                collect_resource_ids(child)

        resource = await self.get_by_id(resource_id)
        if not resource:
            raise EntityNotFound(f"Resource {resource_id} not found")

        target_user_id = user_id or str(requester.id)

        if not inherit_children:
            resource_ids = [resource_id]
        else:
            resource_tree = await self.get_tree(resource_id)
            resource_ids: list[str] = []
            collect_resource_ids(resource_tree)

        # Fetch all existing subscriptions for this user + entity_type in one query
        existing_subscriptions = await self.subscription_service.query_all(
            filter={"user_id": target_user_id, "entity_type": "resource", "entity_id": resource_ids}
        )
        already_subscribed = {str(s.entity_id) for s in existing_subscriptions}

        # Only create subscriptions for resources not already subscribed
        ids_to_create = [rid for rid in resource_ids if rid not in already_subscribed]

        subscriptions: list[Subscription] = list(existing_subscriptions)
        for res_id in ids_to_create:
            subscription = await self.subscription_service.create(
                requester=requester,
                entity_type="resource",
                entity_id=res_id,
                user_id=user_id,
            )
            subscriptions.append(subscription)
        return subscriptions

    async def delete_resource_subscription(
        self,
        resource_id: str,
        requester: UserDTO,
        inherit_children: bool = False,
        user_id: str | None = None,
    ) -> bool:
        def collect_resource_ids(node):
            if node.id not in resource_ids:
                resource_ids.append(node.id)

            for child in node.children:
                collect_resource_ids(child)

        resource = await self.get_by_id(resource_id)
        if not resource:
            raise EntityNotFound(f"Resource {resource_id} not found")

        target_user_id = user_id or str(requester.id)

        if not inherit_children:
            resource_ids = [resource_id]
        else:
            resource_tree = await self.get_tree(resource_id)
            resource_ids: list[str] = []
            collect_resource_ids(resource_tree)

        subscriptions = await self.subscription_service.query_all(
            filter={
                "user_id": target_user_id,
                "entity_type": "resource",
                "entity_id": resource_ids,
            }
        )

        for subscription in subscriptions:
            await self.subscription_service.delete(subscription_id=subscription.id)
        return True

    async def _trigger_workspace_sync(self, resource: Resource, action: ModelActions, requester: UserDTO) -> None:
        workspace_id = resource.workspace_id
        if not workspace_id:
            # If the resource is associated with a project, get the workspace_id from the project
            if (
                resource.project
                and resource.project.configuration.get("always_use_workspace", False) is True
                and resource.project.workspace_id
            ):
                workspace_id = resource.project.workspace_id

        if workspace_id:
            await self.workspace_event_sender.send_task(
                resource.id,
                requester=requester,
                action=action,
                audit_log_id=self.audit_log_handler.audit_log_id,
                trace_id=self.audit_log_handler.trace_id,
            )

    async def sync_workspace(self, resource_id: str, requester: UserDTO) -> Resource:
        """
        Sync existing resource with a workspace.
        :param resource_id: ID of the resource to sync
        :param requester: User who sync the resource
        :return: Synced resource
        """
        existing_resource = await self.crud.get_by_id(resource_id)

        if not existing_resource:
            raise EntityNotFound("Resource not found")

        if existing_resource.state not in [ModelState.PROVISIONED, ModelState.DESTROYED]:
            raise ValueError(f"Resource cannot be synced because of the wrong state {existing_resource.state}")

        if existing_resource.workspace_id is None:
            raise EntityNotFound("Resource doesn't have assigned workspace")

        await self.audit_log_handler.create_log(
            existing_resource.id,
            requester.id,
            ModelActions.SYNC,
            revision_number=existing_resource.revision_number,
        )
        await self.workspace_event_sender.send_task(
            existing_resource.id,
            requester=requester,
            action=ModelActions.SYNC,
            audit_log_id=self.audit_log_handler.audit_log_id,
        )

        return existing_resource

    async def publish_notification_event(
        self,
        resource: Resource,
        action: ModelActions,
        actor: UserDTO,
        change_requester_id: UUID | str | None = None,
        approval_requested: bool = False,
    ) -> None:
        """Notify the resource's subscribers that the actor changed it.

        The actor, the change requester and (when approval is requested) the approvers are left out:
        they get a more specific notification, or none at all.
        """
        title_event, verb, status = _RESOURCE_NOTIFICATION_TEXT[action]
        resource_ref = entity_reference("resource", resource.name)
        event = NotificationEvent(
            event_type=EventType.UPDATE,
            entity_type="resource",
            entity_id=str(resource.id),
            entity_name=resource.name,
            title=notification_title("resource", title_event),
            status=status,
            message=notification_message(
                f"{resource_ref} {verb} by {actor.identifier}. Status: {resource.status}, state: {resource.state}"
            ),
            actor_id=str(primary_user_id(actor)),
            exclude_user_ids=[str(change_requester_id)] if change_requester_id is not None else [],
            exclude_approvers=approval_requested,
        )
        # Buffered until the request commits, so a rolled-back change notifies nobody
        await self.event_sender.send_notification(event)

    async def publish_approval_required_event(self, resource: Resource, requester: UserDTO, action: str) -> None:
        """Notify the resource's approvers that the requester's change is waiting for their approval."""
        event = NotificationEvent(
            event_type=EventType.APPROVAL_REQUIRED,
            entity_type="resource",
            entity_id=str(resource.id),
            entity_name=resource.name,
            title=notification_title("resource", "approval required"),
            status="warning",
            message=notification_message(
                f"{requester.identifier} requested to {action_label(action)} "
                f"{entity_reference('resource', resource.name)}"
            ),
            actor_id=str(primary_user_id(requester)),
        )
        await self.event_sender.send_notification(event)

    async def _get_change_requester_id(
        self, resource: ResourceDTO, resource_temp_state: ResourceTempState | None
    ) -> UUID | str | None:
        """The user whose change is waiting for approval: the author of the pending edit,
        otherwise whoever last created, destroyed or recreated the resource."""
        if resource_temp_state is not None:
            return resource_temp_state.created_by
        return await self.audit_log_handler.get_last_actor_id(
            resource.id,
            [ModelActions.CREATE, ModelActions.DESTROY, ModelActions.CASCADE_DESTROY, ModelActions.RECREATE],
        )

    async def publish_approval_result_event(
        self, resource: Resource, approver: UserDTO, change_requester_id: UUID | str | None, approved: bool
    ) -> None:
        """Tell the user who requested the change that it was approved or rejected."""
        if change_requester_id is None:
            return
        decision = "approved" if approved else "rejected"
        event = NotificationEvent(
            event_type=EventType.APPROVAL_RESULT,
            entity_type="resource",
            entity_id=str(resource.id),
            entity_name=resource.name,
            title=notification_title("resource", f"change {decision}"),
            status="success" if approved else "warning",
            message=notification_message(
                f"{approver.identifier} {decision} your change to {entity_reference('resource', resource.name)}"
            ),
            actor_id=str(primary_user_id(approver)),
            recipient_id=str(change_requester_id),
        )
        await self.event_sender.send_notification(event)
