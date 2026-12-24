import logging
from collections import defaultdict
from collections.abc import Sequence
import json
import re
from typing import Any, Literal, cast
from uuid import UUID


from application.integrations.model import IntegrationDTO
from application.projects.functions import merge_project_permissions
from application.projects.model import Project
from application.resources.model import Resource
from application.resources.schema import (
    DependencySource,
    DependencyType,
    InheritedTag,
    ResourceCreate,
    ResourceResponse,
    ResourceVariableSchema,
    ResourceWithConfigs,
    ResourceUpdate,
    Variables,
)
from application.source_code_versions.schema import (
    SourceCodeVersionWithConfigs,
    SourceConfigTemplateReferenceResponse,
)
from core.constants.model import ModelActions, ModelState, ModelStatus
from core.errors import EntityExistsError, EntityWrongState
from core.notifications.service import SubscriptionService
from core.permissions.schema import ActionLiteral, EntityPolicyCreate
from core.permissions.service import PermissionService
from core.users.accounts import primary_user_id
from core.users.functions import get_entity_admin_user_ids, user_entity_permissions
from core.users.model import UserDTO
from application.types import STATE_BACKEND_INTEGRATION_PROVIDERS
from application.validation_rules.model import ValidationRuleTargetType
from application.validation_rules.schema import ValidationRuleResponse
from application.validation_rules.validators import validate_number_rule, validate_string_rule

logger = logging.getLogger(__name__)


def validate_not_state_backend_integrations(integrations: Sequence[IntegrationDTO]) -> None:
    """State backend integrations are used only through the storage, they cannot be attached to a resource."""
    for integration in integrations:
        if integration.integration_provider in STATE_BACKEND_INTEGRATION_PROVIDERS:
            raise ValueError(
                f"Integration {integration.id} has provider {integration.integration_provider} "
                "which can be used only for TF state storage and cannot be assigned to resource"
            )


def resource_supports_drift_check(resource: Resource) -> bool:
    """Drift checks run a tofu plan, so only concrete resources with OpenTofu code support them."""
    if resource.abstract:
        return False
    source_code = resource.source_code_version.source_code if resource.source_code_version else None
    return source_code is not None and source_code.source_code_language == "opentofu"


DRIFT_NOT_SUPPORTED = "Drift is supported only for concrete resources with OpenTofu source code"
# the plan of a resource with changes that are not applied yet (READY) or not fully applied (ERROR)
# would show those changes as drift
DRIFT_NEEDS_DONE = "Drift checks need a provisioned resource in DONE: apply or discard the pending changes first"


def resource_can_check_drift(state: ModelState | None, status: ModelStatus | None) -> bool:
    return state == ModelState.PROVISIONED and status == ModelStatus.DONE


def drift_check_blocker(resource: Resource) -> str | None:
    """Why the resource can't run a drift check now, None when it can; the same rules as in `get_resource_actions`."""
    if not resource_supports_drift_check(resource):
        return DRIFT_NOT_SUPPORTED
    if not resource_can_check_drift(resource.state, resource.status):
        return DRIFT_NEEDS_DONE
    return None


def validate_drift_action(resource: Resource) -> None:
    """Raise when the resource can't run a drift check."""
    if not resource_supports_drift_check(resource):
        raise ValueError(DRIFT_NOT_SUPPORTED)
    if not resource_can_check_drift(resource.state, resource.status):
        raise EntityWrongState(DRIFT_NEEDS_DONE)


async def get_resource_actions(
    requester: UserDTO,
    resource_id: str | UUID,
    status: ModelStatus,
    state: ModelState,
    temp_state_exists: bool,
    project: Project | None = None,
    has_children: bool = False,
    created_by: str | UUID | None = None,
    drift_check_supported: bool = False,
) -> list[str]:
    """
    Get all actions available for the resource.
    Permissions are calculated from both resource-level and project-level policies.
    The creator has write access while the resource is still in PROVISION state.
    :param resource_id: ID of the resource
    :param project_id: ID of the project the resource belongs to (optional)
    :param created_by: ID of the user who created the resource (optional)
    :param drift_check_supported: the resource runs OpenTofu code, which drift checks need
    :return: List of actions
    """

    requester_permissions = await user_entity_permissions(requester, resource_id, "resource")

    requester_is_creator = created_by is not None and str(created_by) in {
        str(requester.id),
        str(primary_user_id(requester)),
    }
    if state == ModelState.PROVISION and requester_is_creator:
        requester_permissions = [*requester_permissions, "write"]

    # If resource has a project, merge project-level / owner permissions unless the resource already grants admin:
    # resource-level write (e.g. the creator in PROVISION) must not hide project admin rights such as approve
    requester_permissions = await merge_project_permissions(requester, requester_permissions, project, "resource")

    if "write" not in requester_permissions and "admin" not in requester_permissions:
        return []

    actions: list[str] = []

    if status in [ModelStatus.IN_PROGRESS]:
        return []

    user_is_admin = "admin" in requester_permissions

    if status == ModelStatus.QUEUED:
        if user_is_admin:
            actions.append(ModelActions.RETRY)
        return actions

    if temp_state_exists:
        actions.append("has_temporary_state")
        actions.append("dryrun_with_temp_state")

    if status == ModelStatus.APPROVAL_PENDING:
        if user_is_admin:
            actions.append(ModelActions.APPROVE)
            actions.append(ModelActions.REJECT)
        actions.append(ModelActions.DRYRUN)
        actions.append(ModelActions.DOWNLOAD)
        # a pending destroy is locked until it is approved or rejected
        if state == ModelState.PROVISION:
            actions.append(ModelActions.EDIT)
            actions.append(ModelActions.DELETE)
    elif status == ModelStatus.REJECTED:
        actions.append(ModelActions.RECREATE)
        if user_is_admin:
            actions.append(ModelActions.DELETE)
    elif state == ModelState.PROVISIONED:
        actions.append(ModelActions.DESTROY)
        actions.append(ModelActions.CASCADE_DESTROY)
        actions.append(ModelActions.EXECUTE)
        actions.append(ModelActions.DOWNLOAD)
        actions.append(ModelActions.EDIT)
        actions.append(ModelActions.DRYRUN)
        if drift_check_supported and resource_can_check_drift(state, status):
            actions.append(ModelActions.CHECK_DRIFT)

        if temp_state_exists and user_is_admin:
            actions.append(ModelActions.APPROVE)
            actions.append(ModelActions.REJECT)
    elif state == ModelState.PROVISION:
        actions.append(ModelActions.EXECUTE)
        actions.append(ModelActions.DOWNLOAD)
        actions.append(ModelActions.EDIT)
        if status == ModelStatus.READY:
            actions.append(ModelActions.DRYRUN)
            actions.append(ModelActions.DELETE)
        elif status == ModelStatus.ERROR:
            actions.append(ModelActions.DESTROY)
            actions.append(ModelActions.CASCADE_DESTROY)
            actions.append(ModelActions.DRYRUN)
        if temp_state_exists and user_is_admin:
            actions.append(ModelActions.APPROVE)
            actions.append(ModelActions.REJECT)
    elif state == ModelState.DESTROYED:
        if status == ModelStatus.DONE:
            actions.append(ModelActions.RECREATE)
            if user_is_admin:
                actions.append(ModelActions.DELETE)
    elif state == ModelState.DESTROY:
        if status == ModelStatus.ERROR or status == ModelStatus.READY:
            actions.append(ModelActions.RECREATE)
            actions.append(ModelActions.DOWNLOAD)
            actions.append(ModelActions.EXECUTE)
            actions.append(ModelActions.DRYRUN)
            actions.append(ModelActions.EDIT)
            if temp_state_exists and user_is_admin:
                actions.append(ModelActions.APPROVE)
                actions.append(ModelActions.REJECT)

    # Executing a resource in DESTROY state destroys it, so cascades start only from live resources
    if has_children and state != ModelState.DESTROY:
        if ModelActions.DRYRUN in actions:
            actions.append(ModelActions.CASCADE_DRYRUN)
        if ModelActions.EXECUTE in actions:
            actions.append(ModelActions.CASCADE_EXECUTE)

    return actions


async def get_resource_approver_ids(resource: ResourceResponse) -> set[str]:
    """IDs of users who can approve the resource: project owners and resource/project admins.

    Super admins are only included when they were granted one of these roles explicitly.
    """
    entities: list[tuple[str, str | UUID]] = [("resource", resource.id)]
    approver_ids: set[str] = set()
    if resource.project:
        entities.append(("project", resource.project.id))
        approver_ids.update(str(owner.id) for owner in resource.project.owners)
    approver_ids |= await get_entity_admin_user_ids(entities)
    return approver_ids


def merge_tags_or_configs(tags: Sequence[DependencyType], *args: Sequence[DependencyType]) -> Sequence[DependencyType]:
    result = list(tags).copy()
    for arg in args:
        for tag in arg:
            if tag not in result and tag.inherited_by_children is True:
                result.append(tag)
    return result


def _inherited_items(items: Sequence[Any] | None, skip_none: bool) -> list[tuple[str, Any]]:
    result: list[tuple[str, Any]] = []
    for item in items or []:
        if isinstance(item, dict):
            inherited, name, value = item.get("inherited_by_children", False), item.get("name"), item.get("value")
        else:
            inherited = getattr(item, "inherited_by_children", False)
            name, value = getattr(item, "name", None), getattr(item, "value", None)
        if inherited and name is not None and not (skip_none and value is None):
            result.append((name, value))
    return result


def merge_dependencies_with_sources(
    parents: list[ResourceWithConfigs],
    project_items: Sequence[Any] | None,
    field: Literal["dependency_config", "dependency_tags"],
    project_name: str | None = None,
) -> dict[str, tuple[Any, DependencySource]]:
    """
    Merges the project's items (lowest priority), then each parent's, keeping where every value came from.
    Only items marked inherited_by_children are passed down; config items without a value are skipped.
    """
    skip_none = field == "dependency_config"
    merged: dict[str, tuple[Any, DependencySource]] = {}
    project_source = DependencySource(kind="project", name=project_name or "project")
    for name, value in _inherited_items(project_items, skip_none):
        merged[name] = (value, project_source)
    for parent in parents:
        parent_source = DependencySource(kind="resource", name=parent.name)
        for name, value in _inherited_items(getattr(parent, field), skip_none):
            merged[name] = (value, parent_source)
    return merged


def get_merged_tags_with_project(
    parents: list[ResourceWithConfigs],
    project_tags: list[Any] | None = None,
) -> dict[str, str]:
    """
    Retrieves and merges tags from the project (lowest priority), then parent resources.
    Project tags act as defaults that parent resource tags can override.
    """
    return {
        name: value
        for name, (value, _) in merge_dependencies_with_sources(parents, project_tags, "dependency_tags").items()
    }


def get_merged_dependency_config_with_project(
    parents: list[ResourceWithConfigs],
    project_dependency_config: list[Any] | None = None,
) -> dict[str, Any]:
    """
    Retrieves config from the project (lowest priority), then parent resources.
    Project config acts as defaults that parent resource config can override.
    """
    return {
        name: value
        for name, (value, _) in merge_dependencies_with_sources(
            parents, project_dependency_config, "dependency_config"
        ).items()
    }


async def add_resource_parent_policy(
    resource_id: UUID, parent_ids: list[str | UUID], permission_service: PermissionService, requester: UserDTO
) -> None:
    if not parent_ids:
        return
    policy_filter = {"v1__in": [f"resource:{parent_id}" for parent_id in parent_ids]}
    parent_policies = await permission_service.get_all(filter=policy_filter)

    for parent_policy in parent_policies:
        if parent_policy.v0 is not None and parent_policy.v0.startswith("user:"):
            continue
        policy = EntityPolicyCreate(
            role=parent_policy.v0,
            entity_id=resource_id,
            entity_name="resource",
            action=cast(ActionLiteral, parent_policy.v2),
        )

        try:
            await permission_service.create_entity_policy(policy, requester=requester)
            logger.info(f"Added policy {parent_policy.v0} {resource_id} resource")
        except EntityExistsError as e:
            logger.warning(e)


async def delete_resource_policies(
    resource_id: str | UUID,
    permission_service: PermissionService,
) -> None:
    await permission_service.delete_entity_permissions("resource", resource_id)


async def add_resource_parent_subscriptions(
    resource_id: UUID, parent_ids: list[str | UUID], subscription_service: SubscriptionService, requester: UserDTO
) -> None:
    if not parent_ids:
        return

    subscription_filter = {"entity_id__in": [f"{parent_id}" for parent_id in parent_ids], "entity_type": "resource"}
    parent_subscriptions = await subscription_service.get_all(filter=subscription_filter)
    for parent_subscription in parent_subscriptions:
        await subscription_service.create(
            entity_id=resource_id,
            entity_type="resource",
            user_id=parent_subscription.user_id,
            requester=requester,
        )
        logger.info(f"Added subscription for user {parent_subscription.user_id} to resource {resource_id}")


def get_resource_variable_schema(
    resource_scv: SourceCodeVersionWithConfigs,
    parents: list[ResourceWithConfigs],
    parent_scvs: list[SourceCodeVersionWithConfigs],
    validation_rules_map: dict[str, list[ValidationRuleResponse]] | None = None,
    project_dependency_config: list[Any] | None = None,
    project_dependency_tags: list[Any] | None = None,
    project_name: str | None = None,
) -> list[ResourceVariableSchema]:
    """
    Retrieves the schema for the resource variables.
    Args:
        resource_scv (SourceCodeVersionWithConfigs): The source code version of the resource.
        parents (list[ResourceWithConfigs]): A list of parent resources with their configurations.
        scv_with_configs (list[SourceCodeVersionWithConfigs]): A list of source code versions with their configurations.
        validation_rules_map (dict[str, list[ValidationRuleResponse]] | None):
            Optional map of validation rules keyed by variable name.
    Returns:
        dict[str, Any]: A dictionary containing the schema for the resource variables.
    """
    validation_rules_map = validation_rules_map or {}

    schema: list[ResourceVariableSchema] = [
        ResourceVariableSchema(
            name=scv.name,
            description=scv.description,
            required=scv.required,
            value=scv.default,
            unique=scv.unique,
            sensitive=scv.sensitive,
            restricted=scv.restricted,
            frozen=scv.frozen,
            type=scv.type,
            options=scv.options,
            index=scv.index,
            validation_rules=[rule.model_copy(deep=True) for rule in validation_rules_map.get(scv.name, [])],
        )
        for scv in resource_scv.variable_configs
    ]

    # name / variable index used by both default-setting passes below.
    schema_by_name: dict[str, ResourceVariableSchema] = {v.name: v for v in schema}

    scv_template_references = resource_scv.template_refs

    # Pre-build once: set of template IDs referenced by this SCV.
    ref_template_ids: set[UUID] = {ref.reference_template_id for ref in scv_template_references}

    # Pre-build once: output_config_name -> list[ref] for fast matching.
    refs_by_output: dict[str, list[SourceConfigTemplateReferenceResponse]] = defaultdict(list)
    for ref in scv_template_references:
        refs_by_output[ref.output_config_name].append(ref)

    for parent in parents:
        for ref in scv_template_references:
            if ref.reference_template_id != parent.template_id:
                continue
            variable = schema_by_name.get(ref.input_config_name)
            if variable is not None:
                variable.inherited_from = parent.name

    # Set default values from referenced parent resources.
    for parent in parents:
        if not parent.source_code_version_id:
            continue

        for parent_scv in parent_scvs:
            if parent_scv.template.id not in ref_template_ids:
                continue

            parent_outputs_map: dict[str, Any] = {f"{o.name}_{parent.template_id}": o.value for o in parent.outputs}

            # Only visit output configs whose name has a matching ref.
            for output_config in parent_scv.output_configs:
                for ref in refs_by_output.get(output_config.name, []):
                    output_value = parent_outputs_map.get(f"{ref.output_config_name}_{ref.reference_template_id}")
                    if output_value is not None:
                        variable = schema_by_name.get(ref.input_config_name)
                        if variable is not None:
                            variable.value = output_value
                            variable.inherited_from = parent.name

    # set default values from project dependency config first, then parent dependency configs
    config_map = merge_dependencies_with_sources(parents, project_dependency_config, "dependency_config", project_name)
    for variable in schema:
        if variable.name in config_map:
            value, variable.config_source = config_map[variable.name]
            variable.value = coerce_config_value(variable.type, value)
            variable.inherited_from = None

    tags_variable = schema_by_name.get("tags")
    if tags_variable is not None:
        tags_variable.inherited_tags = [
            InheritedTag(name=name, value=value, source=source)
            for name, (value, source) in merge_dependencies_with_sources(
                parents, project_dependency_tags, "dependency_tags", project_name
            ).items()
        ]

    return schema


def validate_variable_against_rules(variable_from_schema: ResourceVariableSchema, value: Any) -> None:
    if value is None or not variable_from_schema.validation_rules:
        return

    for rule in variable_from_schema.validation_rules:
        if rule.target_type == ValidationRuleTargetType.STRING:
            validate_string_rule(variable_from_schema, rule, value)
        elif rule.target_type == ValidationRuleTargetType.NUMBER:
            validate_number_rule(variable_from_schema, rule, value)
        else:
            logger.warning(
                "Unknown validation rule target type '%s' for variable '%s'",
                rule.target_type,
                variable_from_schema.name,
            )


def check_inherited_value_present(variable_from_schema: ResourceVariableSchema) -> None:
    if (
        variable_from_schema.inherited_from is not None
        and variable_from_schema.required
        and variable_from_schema.value is None
    ):
        raise ValueError(
            f"Variable '{variable_from_schema.name}' takes its value from {variable_from_schema.inherited_from}, "
            "which has no value for it yet."
        )


# check_required_variables and check_variable_type functions are used to validate the resource variables
def check_required_variables(variable_from_schema: ResourceVariableSchema, value: Any) -> None:
    if variable_from_schema.required and value is None:
        raise ValueError(f"Variable '{variable_from_schema.name}' is required but not provided.")
    if variable_from_schema.type == "string" and value == "":
        raise ValueError(f"Variable '{variable_from_schema.name}' is required but provided an empty string.")
    if variable_from_schema.type == "object" and value == {}:
        raise ValueError(f"Variable '{variable_from_schema.name}' is required but provided an empty object.")
    if variable_from_schema.type == "array" and value == []:
        raise ValueError(f"Variable '{variable_from_schema.name}' is required but provided an empty array.")


def coerce_config_value(variable_type: str, value: Any) -> Any:
    """Dependency config values are stored as strings; convert one to the input's type when it parses cleanly."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    try:
        if variable_type == "number":
            return int(text)
        if variable_type == "float":
            return float(text)
        if variable_type == "boolean":
            if text.lower() in ("true", "false"):
                return text.lower() == "true"
            return value
        if variable_type in ("array", "object"):
            parsed = json.loads(text)
            expected = list if variable_type == "array" else dict
            return parsed if isinstance(parsed, expected) else value
    except ValueError:
        return value
    return value


def check_variable_type(variable: ResourceVariableSchema, value: Any) -> bool:
    if variable.type == "string":
        return isinstance(value, str)
    elif variable.type == "number":
        return isinstance(value, int)
    elif variable.type == "boolean":
        return isinstance(value, bool)
    elif variable.type == "float":
        return isinstance(value, float)
    elif variable.type == "array":
        return isinstance(value, list)
    elif variable.type == "object":
        return isinstance(value, dict)
    # TODO: Add more types as needed
    return True


def check_options_values(variable_from_schema: ResourceVariableSchema, variable: Variables) -> bool:
    if not variable_from_schema.options:
        return True

    if variable.value not in variable_from_schema.options:
        return False
    return True


def check_unique_variables(
    variable: ResourceVariableSchema, value: Any, templates_resources: list[ResourceResponse]
) -> None:
    for resource in templates_resources:
        for var in resource.variables:
            if var.name == variable.name and var.value == value:
                raise ValueError(
                    f"Variable '{variable.name}' with value '{value}' must be unique across resources. Found in resource {resource.id}."  # noqa: E501
                )


async def validate_resource_variables_on_create(
    schema: list[ResourceVariableSchema], resource: ResourceCreate, templates_resources: list[ResourceResponse]
) -> None:
    """
    Validates the resource variables against the schema.

    Args:
        schema (list[ResourceVariableSchema]): The schema for the resource variables.
        resource (ResourceCreate): The resource being created.
        templates_resources (list[ResourceResponse]): List of existing resources to check for uniqueness.

    Raises:
        ValueError: If a required variable is missing or if a unique variable already exists.
    """
    resource_variables_dict = {v.name: v for v in resource.variables}
    variables: list[Variables] = []

    for variable in schema:
        if variable.sensitive:
            # Sensitive variables are not allowed
            continue

        resource_variable = resource_variables_dict.get(variable.name)

        if variable.restricted or variable.inherited_from is not None:
            # If the variable is restricted, we do not allow changes and keep the original value
            check_inherited_value_present(variable)
            validate_variable_against_rules(variable, variable.value)
            variables.append(
                Variables(
                    name=variable.name,
                    value=variable.value,
                    description=variable.description if variable.description else "",
                    sensitive=variable.sensitive,
                    type=variable.type,
                )
            )
            continue

        if resource_variable is None:
            if variable.required:
                raise ValueError(f"Variable '{variable.name}' is missing in the resource.")
            # An optional variable left out gets its default, like one sent without a value
            resource_variable = Variables(name=variable.name, value=None)

        resource_variable.type = variable.type
        resource_variable.description = variable.description if variable.description else resource_variable.description
        resource_variable.sensitive = variable.sensitive

        if variable.required:
            check_required_variables(variable, resource_variable.value)
        else:
            # set default value for non-required variables
            if resource_variable.value is None and variable.value is not None:
                resource_variable.value = variable.value

        if check_options_values(variable, resource_variable) is False:
            raise ValueError(
                f"Variable '{variable.name}' has an invalid value. Expected one of {variable.options}, got {resource_variable.value}."  # noqa: E501
            )

        if variable.unique:
            check_unique_variables(variable, resource_variable.value, templates_resources)

        if resource_variable.value is None:
            # TODO: questionable case, should we allow None values here?
            variables.append(resource_variable)
            continue

        if check_variable_type(variable, resource_variable.value) is False:
            raise ValueError(
                f"Variable '{variable.name}' has an invalid type '{type(resource_variable.value)}'. Expected {variable.type}."  #  noqa: E501
            )

        validate_variable_against_rules(variable, resource_variable.value)
        variables.append(resource_variable)

    resource.variables = variables


async def update_resource_variables_on_patch(
    schema: list[ResourceVariableSchema],
    resource: ResourceResponse,
    patched_resource: ResourceUpdate,
    allow_frozen_variable_changes: bool = False,
) -> None:
    """
    Validates the resource variables against the schema for updates.

    Args:
        schema (list[ResourceVariableSchema]): The schema for the resource variables.
        resource (ResourceResponse): The resource being updated.
        patched_resource (ResourcePatch): The updated resource data.
        allow_frozen_variable_changes (bool): Whether frozen variables can be changed.

    Raises:
        ValueError: If a required variable is missing or if a unique variable already exists.
    """
    if patched_resource.variables is None:
        return

    variables: list[Variables] = []
    resource_variables_dict = {v.name: v for v in resource.variables}
    patched_variables_dict = {v.name: v for v in patched_resource.variables}

    for variable in schema:
        if variable.sensitive:
            # Sensitive variables are not allowed
            continue

        patched_variable = patched_variables_dict.get(variable.name)
        resource_variable = resource_variables_dict.get(variable.name)

        if patched_variable is None:
            raise ValueError(f"Variable '{variable.name}' is missing in the patched resource.")

        patched_variable.description = variable.description if variable.description else patched_variable.description
        patched_variable.type = variable.type
        patched_variable.sensitive = variable.sensitive

        if variable.restricted or variable.inherited_from is not None:
            # If the variable is restricted, we do not allow changes and keep the original value
            if (
                variable.inherited_from is not None
                and variable.frozen
                and not allow_frozen_variable_changes
                and resource_variable
                and resource_variable.value != variable.value
            ):
                raise ValueError(f"Variable '{variable.name}' is frozen and cannot take the parent's new value.")
            check_inherited_value_present(variable)
            validate_variable_against_rules(variable, variable.value)
            variables.append(
                Variables(
                    name=variable.name,
                    value=variable.value,
                    description=variable.description if variable.description else "",
                    sensitive=variable.sensitive,
                    type=variable.type,
                )
            )
            continue

        if variable.required:
            check_required_variables(variable, patched_variable.value)

        if resource_variable:
            # ensure type and description are preserved
            resource_variable.type = variable.type
            resource_variable.description = (
                variable.description if variable.description else resource_variable.description
            )
            resource_variable.sensitive = variable.sensitive

            if resource_variable.value == patched_variable.value:
                # If the variable value hasn't changed, ensure it still satisfies constraints
                if check_options_values(variable, patched_variable) is False:
                    raise ValueError(
                        f"Variable '{variable.name}' has an invalid value. Resource options could be changed in version config"  # noqa: E501
                    )
                validate_variable_against_rules(variable, resource_variable.value)
                variables.append(resource_variable)
                continue

            # If the variable exists in the original resource, we need to check if it's frozen
            if (
                variable.frozen
                and not allow_frozen_variable_changes
                and resource_variable.value != patched_variable.value
            ):
                raise ValueError(f"Variable '{variable.name}' is frozen and cannot be changed.")

        if check_options_values(variable, patched_variable) is False:
            raise ValueError(
                f"Variable '{variable.name}' has an invalid value. Expected one of {variable.options}, got {patched_variable.value}."  # noqa: E501
            )

        if check_variable_type(variable, patched_variable.value) is False:
            raise ValueError(f"Variable '{variable.name}' has an invalid type. Expected {variable.type}.")

        validate_variable_against_rules(variable, patched_variable.value)
        variables.append(patched_variable)

    patched_resource.variables = variables


async def convert_field_by_naming_convention_pattern(
    resource: ResourceCreate,
    fields: list[str] | None = None,
    parents: list[ResourceWithConfigs] | None = None,
    project_dependency_config: Sequence[Any] | None = None,
) -> None:
    """
    Converts the specified fields of the resource by replacing variables in the naming convention pattern
    with their actual values.

    Args:
        resource (ResourceCreate): Resource object.
        fields (list[str]): List of field names to convert.
        parents (list[ResourceWithConfigs]): List of parent resources to use for variable replacement.
        project_dependency_config: The project's dependency config, used last and only for items
            passed to children.
    """
    if not fields:
        fields = ["name"]

    for field in fields:
        resource_field_value = getattr(resource, field, None)
        if not resource_field_value or not isinstance(resource_field_value, str):
            continue

        if "{" not in resource_field_value and "}" not in resource_field_value:
            continue

        if resource_field_value.count("{") != resource_field_value.count("}"):
            raise ValueError("Invalid name pattern: mismatched braces.")

        matches = re.findall(r"\{([^}]+)\}", resource_field_value)
        for var in resource.variables:
            if var.name in matches:
                resource_field_value = resource_field_value.replace(f"{{{var.name}}}", str(var.value))

        # Own dependency config, e.g. required configuration of abstract templates
        for config in resource.dependency_config:
            if config.name in matches and config.value is not None:
                resource_field_value = resource_field_value.replace(f"{{{config.name}}}", str(config.value))

        if "{" in resource_field_value or "}" in resource_field_value:
            for parent in parents or []:
                for var in parent.outputs:
                    if var.name in resource_field_value:
                        resource_field_value = resource_field_value.replace(f"{{{var.name}}}", str(var.value))

        if "{" in resource_field_value or "}" in resource_field_value:
            for parent in parents or []:
                for var in parent.dependency_config or []:
                    if var.name in resource_field_value:
                        resource_field_value = resource_field_value.replace(f"{{{var.name}}}", str(var.value))

        if "{" in resource_field_value or "}" in resource_field_value:
            for config in project_dependency_config or []:
                if isinstance(config, dict):
                    inherited = config.get("inherited_by_children", False)
                    name, value = config.get("name"), config.get("value")
                else:
                    inherited = getattr(config, "inherited_by_children", False)
                    name, value = getattr(config, "name", None), getattr(config, "value", None)
                if inherited and name and value is not None:
                    resource_field_value = resource_field_value.replace(f"{{{name}}}", str(value))

        # validate that after conversion, there are no unreplaced variables left in the fields
        if "{" in resource_field_value or "}" in resource_field_value:
            matches = re.findall(r"\{([^}]+)\}", resource_field_value)
            raise ValueError(
                f"Invalid name pattern: unreplaced variable in field '{field}'. "
                f"Unreplaced variables: {', '.join(matches)}"
            )

        setattr(resource, field, resource_field_value)


def build_resource_audit_snapshot(resource: Resource) -> dict[str, Any]:
    template = getattr(resource, "template", None)
    project = getattr(resource, "project", None)
    workspace = getattr(resource, "workspace", None)
    source_code_version = getattr(resource, "source_code_version", None)

    def _variable_name(variable: Any) -> str | None:
        if isinstance(variable, dict):
            return variable.get("name")
        return getattr(variable, "name", None)

    variable_names = [name for name in (_variable_name(var) for var in resource.variables or []) if name]

    source_code_version_snapshot = None
    if source_code_version:
        version_ref = source_code_version.source_code_version or source_code_version.source_code_branch
        source_code_version_snapshot = {
            "id": str(source_code_version.id),
            "name": f"{source_code_version.source_code_folder}:{version_ref}",
            "sourceCodeVersion": source_code_version.source_code_version,
            "sourceCodeBranch": source_code_version.source_code_branch,
        }

    return {
        "id": str(resource.id),
        "name": resource.name,
        "entityName": "resource",
        "status": resource.status,
        "state": resource.state,
        "description": resource.description,
        "abstract": resource.abstract,
        "labels": list(resource.labels or []),
        "variableNames": variable_names,
        "createdAt": resource.created_at.isoformat() if resource.created_at else None,
        "updatedAt": resource.updated_at.isoformat() if resource.updated_at else None,
        "revisionNumber": resource.revision_number,
        "template": {"id": str(template.id), "name": template.name} if template else None,
        "templateVersion": source_code_version_snapshot,
        "project": {"id": str(project.id), "name": project.name} if project else None,
        "workspace": {"id": str(workspace.id), "name": workspace.name} if workspace else None,
    }
