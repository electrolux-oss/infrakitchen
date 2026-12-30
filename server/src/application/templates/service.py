from collections import defaultdict
import logging
from typing import Any, Literal
from uuid import UUID, uuid4

from core.audit_logs.handler import AuditLogHandler
from core.constants.model import ModelActions
from core.base_models import PatchBodyModel
from core.database import FieldSpec, to_dict
from core.errors import DependencyError, EntityWrongState, EntityNotFound
from core.permissions.service import PermissionService
from core.revisions.handler import RevisionHandler
from core.utils.event_sender import EventSender
from core.utils.model_tools import has_field_changes, model_db_dump
from .functions import get_template_actions
from .crud import TemplateCRUD
from .model import Template
from .schema import (
    TemplateAncestor,
    TemplateCreate,
    TemplateResponse,
    TemplateShort,
    TemplateTreeResponse,
    TemplateUpdate,
)
from core.users.model import UserDTO

from core.constants import ModelStatus

logger = logging.getLogger(__name__)


class TemplateService:
    """
    TemplateService implements all required business-logic. It uses additional services and utils as helpers
    e.g. TemplateCRUD for crud operations, RevisionHandler for handling revisions, EventSender to send an event, etc
    """

    def __init__(
        self,
        crud: TemplateCRUD,
        revision_handler: RevisionHandler,
        event_sender: EventSender,
        audit_log_handler: AuditLogHandler,
        permission_service: PermissionService | None = None,
    ):
        self.crud: TemplateCRUD = crud
        self.revision_handler: RevisionHandler = revision_handler
        self.event_sender: EventSender = event_sender
        self.audit_log_handler: AuditLogHandler = audit_log_handler
        self.permission_service: PermissionService | None = permission_service

    async def get_by_id(self, template_id: str | UUID) -> TemplateResponse | None:
        template = await self.crud.get_by_id(template_id)
        if template is None:
            return None
        return TemplateResponse.model_validate(template)

    async def get_all(self, **kwargs) -> list[TemplateResponse]:
        templates = await self.crud.get_all(**kwargs)
        return [TemplateResponse.model_validate(template) for template in templates]

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        return await self.crud.count(filter=filter)

    async def query_by_id(self, template_id: str | UUID, fields: FieldSpec | None = None) -> Template | None:
        """Return the ORM model directly, with optimized loading based on requested fields."""
        return await self.crud.get_by_id(template_id, fields=fields)

    async def query_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
    ) -> list[Template]:
        """Return ORM models directly, with optimized loading based on requested fields."""
        return await self.crud.get_all(filter=filter, range=range, sort=sort, fields=fields)

    async def create_template(self, template: TemplateCreate, requester: UserDTO) -> Template:
        """
        Create a new template.
        :param template: TemplateCreate to create
        :param requester: User who creates the template
        :return: Created template
        """
        body = template.model_dump(exclude_unset=True)
        body["created_by"] = requester.id
        if set(body.get("parents", [])) & set(body.get("children", [])):
            raise ValueError("A template cannot be both a parent and a child of another template")

        if body.get("parents", []):
            parents = await self.get_all(filter={"id": body["parents"]})
            for parent in parents:
                if parent.status == ModelStatus.DISABLED:
                    raise DependencyError(
                        "A template cannot have a disabled parent template",
                        metadata=[p.model_dump() for p in parents if p.status == ModelStatus.DISABLED],
                    )

        if body.get("children", []):
            children = await self.get_all(filter={"id": body["children"]})
            for child in children:
                if child.status == ModelStatus.DISABLED:
                    raise DependencyError(
                        "A template cannot have a disabled child template",
                        metadata=[c.model_dump() for c in children if c.status == ModelStatus.DISABLED],
                    )

        new_template = await self.crud.create(body)
        new_template.status = ModelStatus.ENABLED
        result = await self.crud.get_by_id(new_template.id)

        if not result:
            raise EntityNotFound("Template not found after creation")

        await self.revision_handler.handle_revision(new_template)
        await self.audit_log_handler.create_log(
            new_template.id, requester.id, ModelActions.CREATE, revision_number=new_template.revision_number
        )
        response = TemplateResponse.model_validate(result)
        await self.event_sender.send_event(response, ModelActions.CREATE)
        return result

    async def update_template(self, template_id: str, template: TemplateUpdate, requester: UserDTO) -> Template:
        """
        Update an existing template.
        :param template_id: ID of the template to update
        :param template: Template to update
        :param requester: User who updates the template
        :return: Updated template
        """
        existing_template = await self.crud.get_by_id(template_id)

        if not existing_template:
            raise EntityNotFound("Template not found")

        body = model_db_dump(template, exclude_defaults=True, exclude_none=True)

        parents = body.get("parents") or []
        children = body.get("children") or []
        if set(parents) & set(children):
            raise ValueError("A template cannot be both a parent and a child of another template")

        if not has_field_changes(body, existing_template):
            raise ValueError("No changes detected; the template is already up to date.")

        self.revision_handler.original_entity_instance_dump = to_dict(existing_template)

        if existing_template.status == ModelStatus.DISABLED:
            # If the template is disabled, we can move it back
            existing_template.status = ModelStatus.ENABLED

        await self.crud.update(existing_template, body)

        await self.revision_handler.handle_revision(existing_template)
        await self.audit_log_handler.create_log(
            existing_template.id,
            requester.id,
            ModelActions.UPDATE,
            revision_number=existing_template.revision_number,
        )
        await self.crud.refresh(existing_template)
        await self.event_sender.send_event(TemplateResponse.model_validate(existing_template), ModelActions.UPDATE)
        return existing_template

    async def patch_action(self, template_id: str, body: PatchBodyModel, requester: UserDTO) -> Template:
        """
        Patch an existing template.
        :param template_id: ID of the template to patch
        :param body: PatchBodyModel to patch
        :param requester: User who patches the template
        :return: Patched template
        """
        existing_template = await self.crud.get_by_id(template_id)
        if not existing_template:
            raise EntityNotFound("Template not found")

        await self.audit_log_handler.create_log(
            existing_template.id, requester.id, body.action, revision_number=existing_template.revision_number
        )
        match body.action:
            case ModelActions.DISABLE:
                existing_template.status = ModelStatus.DISABLED
            case ModelActions.ENABLE:
                if existing_template.status == ModelStatus.DISABLED:
                    existing_template.status = ModelStatus.ENABLED
                else:
                    raise EntityWrongState("Template is already enabled")
            case _:
                raise ValueError("Invalid action")

        response = TemplateResponse.model_validate(existing_template)
        await self.event_sender.send_event(response, body.action)
        return existing_template

    async def delete(self, template_id: str, requester: UserDTO) -> None:
        existing_template = await self.crud.get_by_id(template_id)
        if not existing_template:
            raise EntityNotFound("Template not found")

        if existing_template.status == ModelStatus.ENABLED:
            raise EntityWrongState("Template must be disabled before deletion")

        if existing_template.children:
            raise DependencyError(
                message="Cannot delete a template that has children",
                metadata=[TemplateShort.model_validate(child).model_dump() for child in existing_template.children],
            )

        dependencies = await self.crud.get_dependencies(existing_template)
        dependencies_to_raise = []
        if dependencies:
            for dependency in dependencies:
                dependencies_to_raise.append(
                    {
                        "id": dependency.id,
                        "name": dependency.name,
                        "entityName": dependency.type,
                    }
                )

        if dependencies_to_raise:
            raise DependencyError(
                message=f"Cannot delete template, it is used by {len(dependencies_to_raise)} entities",
                metadata=dependencies_to_raise,
            )

        await self.audit_log_handler.create_log(template_id, requester.id, ModelActions.DELETE)
        await self.revision_handler.delete_revisions(template_id)
        if self.permission_service is not None:
            await self.permission_service.delete_entity_permissions("template", template_id)
        await self.crud.delete(existing_template)

    async def get_ancestors(self, template_ids: list[UUID]) -> dict[UUID, list[TemplateAncestor]]:
        """All templates above each given template in the parent chain, keyed by that template."""
        result: dict[UUID, list[TemplateAncestor]] = defaultdict(list)
        for row in await self.crud.get_ancestors(template_ids):
            result[row["root_id"]].append(TemplateAncestor(id=row["id"], name=row["name"], child_id=row["child_id"]))
        return result

    async def get_tree(
        self, template_id: str, direction: Literal["parents", "children"] = "children"
    ) -> TemplateTreeResponse | None:
        if direction == "parents":
            tree = await self.crud.get_tree_to_parent(template_id)
        else:
            tree = await self.crud.get_tree_to_children(template_id)

        if not tree:
            raise EntityNotFound("Template not found")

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

        def build_node(node_id: Any, ancestors: frozenset[Any]) -> TemplateTreeResponse:
            raw_node = info_by_id[node_id]
            ancestors = ancestors | {node_id}
            return TemplateTreeResponse(
                id=raw_node["id"],
                node_id=uuid4(),
                name=raw_node["name"],
                status=raw_node["status"],
                children=[
                    build_node(child_id, ancestors) for child_id in children_of[node_id] if child_id not in ancestors
                ],
            )

        return build_node(root_id, frozenset())

    async def get_actions(self, template_id: str | UUID, requester: UserDTO) -> list[str]:
        """
        Get all actions available for the template.
        :param template_id: ID of the template
        :return: List of actions
        """
        template = await self.crud.get_by_id(template_id, fields={"status": None})
        if not template:
            raise EntityNotFound("Template not found")

        return await get_template_actions(requester, template.status)
