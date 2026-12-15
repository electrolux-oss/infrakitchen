import logging
from collections import Counter, defaultdict
from typing import Any
from uuid import UUID

from application.blueprints.model import blueprint_workflows
from application.integrations.service import IntegrationService
from application.resources.crud import ResourceCRUD
from application.resources.functions import validate_not_state_backend_integrations
from application.workflows.functions import resolve_parent_nodes, step_key
from application.workflows.model import Workflow
from application.workflows.schema import WorkflowCreate, WorkflowRequest, WorkflowStepCreate
from application.workflows.service import WorkflowService
from core.audit_logs.handler import AuditLogHandler
from core.base_models import PatchBodyModel
from core.constants.model import ModelActions, ModelStatus
from core.errors import EntityNotFound, EntityWrongState
from core.database import FieldSpec
from core.revisions.handler import RevisionHandler
from core.users.model import UserDTO
from core.utils.event_sender import EventSender
from core.utils.model_tools import model_db_dump

from .crud import BlueprintCRUD
from .functions import NameKey, get_blueprint_actions, node_labels, preview_resource_name
from .model import Blueprint, BlueprintNode
from .schema import (
    BlueprintCreate,
    BlueprintNode as BlueprintNodeSchema,
    BlueprintResponse,
    BlueprintUpdate,
    WiringRule,
    validate_nodes,
)

logger = logging.getLogger(__name__)


class BlueprintService:
    """
    Manages blueprint CRUD and orchestrates blueprint execution.

    Execution flow:
    1. Resolve node dependency order from wiring rules (topological sort)
    2. Create a BlueprintExecution with one step per node (copy of a template)
    3. For each step (in order):
       a. Resolve variables: merge defaults + wiring outputs from previous steps + overrides
       b. Create a Resource via the ResourceService
       c. Mark step done / error
    4. Mark execution done / error
    """

    def __init__(
        self,
        crud: BlueprintCRUD,
        workflow_service: WorkflowService,
        integration_service: IntegrationService,
        resource_crud: ResourceCRUD,
        revision_handler: RevisionHandler,
        event_sender: EventSender,
        audit_log_handler: AuditLogHandler,
    ):
        self.crud = crud
        self.workflow_service = workflow_service
        self.integration_service = integration_service
        self.resource_crud = resource_crud
        self.revision_handler = revision_handler
        self.event_sender = event_sender
        self.audit_log_handler = audit_log_handler

    async def get_by_id(self, blueprint_id: str | UUID) -> BlueprintResponse | None:
        blueprint = await self.crud.get_by_id(blueprint_id)
        if blueprint is None:
            return None
        return BlueprintResponse.model_validate(blueprint)

    async def get_all(self, **kwargs) -> list[BlueprintResponse]:
        blueprints = await self.crud.get_all(**kwargs)
        return [BlueprintResponse.model_validate(bp) for bp in blueprints]

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        return await self.crud.count(filter=filter)

    async def query_by_id(self, blueprint_id: str | UUID, fields: FieldSpec | None = None) -> Blueprint | None:
        """Return the ORM model directly, with optimized loading based on requested fields."""
        return await self.crud.get_by_id(blueprint_id, fields=fields)

    async def query_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
    ) -> list[Blueprint]:
        """Return ORM models directly, with optimized loading based on requested fields."""
        return await self.crud.get_all(filter=filter, range=range, sort=sort, fields=fields)

    async def get_actions(self, blueprint_id: str | UUID, requester: UserDTO) -> list[str]:
        blueprint = await self.crud.get_by_id(blueprint_id, fields={"status": None})
        if not blueprint:
            raise EntityNotFound("Blueprint not found")
        return await get_blueprint_actions(requester, blueprint.status)

    async def create_blueprint(self, blueprint: BlueprintCreate, requester: UserDTO) -> Blueprint:
        """Create a new blueprint and return the ORM model."""
        body = blueprint.model_dump(exclude_unset=True)
        body["created_by"] = requester.id

        # Convert wiring rules to plain dicts for JSON storage
        if "wiring" in body:
            body["wiring"] = [w if isinstance(w, dict) else w.model_dump() for w in body["wiring"]]

        new_blueprint = await self.crud.create(body)
        result = await self.crud.get_by_id(new_blueprint.id)
        if result is None:
            raise EntityNotFound("Blueprint not found after creation")
        self._validate_nodes(result)

        await self.revision_handler.handle_revision(new_blueprint)
        await self.audit_log_handler.create_log(new_blueprint.id, requester.id, ModelActions.CREATE)
        await self.event_sender.send_event(BlueprintResponse.model_validate(result), ModelActions.CREATE)
        return result

    async def update_blueprint(
        self, blueprint_id: str | UUID, blueprint: BlueprintUpdate, requester: UserDTO
    ) -> Blueprint:
        """Update an existing blueprint and return the ORM model."""

        body = model_db_dump(blueprint, exclude_defaults=True, exclude_none=True)
        if not body:
            raise ValueError("No fields to update")

        if blueprint.nodes is not None or blueprint.external_template_ids is not None:
            nodes, external_template_ids = await self._nodes_after_update(blueprint_id, blueprint)
            validate_nodes(nodes, external_template_ids)
            body["nodes"] = [node.model_dump() for node in nodes]
            body["external_template_ids"] = external_template_ids

        if "wiring" in body:
            body["wiring"] = [w if isinstance(w, dict) else w.model_dump() for w in body["wiring"]]

        updated = await self.crud.update(blueprint_id, body)
        if updated is None:
            raise EntityNotFound("Blueprint not found")
        if "nodes" in body or "wiring" in body:
            self._validate_nodes(updated)

        await self.audit_log_handler.create_log(updated.id, requester.id, ModelActions.UPDATE)
        await self.event_sender.send_event(BlueprintResponse.model_validate(updated), ModelActions.UPDATE)
        return updated

    async def _nodes_after_update(
        self, blueprint_id: str | UUID, update: BlueprintUpdate
    ) -> tuple[list[BlueprintNodeSchema], list[UUID]]:
        """The nodes and external templates after ``update``, which may change only one of them."""
        nodes, external_template_ids = update.nodes, update.external_template_ids
        if nodes is None or external_template_ids is None:
            existing = await self.crud.get_by_id(blueprint_id)
            if existing is None:
                raise EntityNotFound("Blueprint not found")
            if nodes is None:
                nodes = [BlueprintNodeSchema.model_validate(node) for node in existing.nodes]
            if external_template_ids is None:
                external_template_ids = [node.template_id for node in existing.external_nodes]
        return nodes, external_template_ids

    @staticmethod
    def _validate_nodes(blueprint: Blueprint) -> None:
        """
        Checks that need the templates of the nodes: node names are unique, and a node whose parent
        template has several copies is wired from exactly one of them, which becomes its parent.
        """
        nodes = list(blueprint.nodes)
        labels = node_labels(nodes)
        if duplicates := [name for name, count in Counter(labels.values()).items() if count > 1]:
            raise ValueError(f"Two templates of the blueprint are named '{duplicates[0]}', give them different labels")

        wiring = [WiringRule(**w) for w in blueprint.wiring or []]
        nodes_by_template: dict[UUID, list[UUID]] = defaultdict(list)
        for node in nodes:
            nodes_by_template[node.template_id].append(node.node_id)
        for node in nodes:
            parent_ids = [parent.id for parent in node.template.parents]
            _, ambiguous = resolve_parent_nodes(node.node_id, parent_ids, nodes_by_template, wiring)
            if ambiguous:
                parent = next(parent for parent in node.template.parents if parent.id == ambiguous[0])
                raise ValueError(
                    f"Connect exactly one of the '{parent.name}' copies to '{labels[node.node_id]}' "
                    "to choose its parent"
                )

    async def patch_action(self, blueprint_id: str, body: PatchBodyModel, requester: UserDTO) -> Blueprint:
        """
        Patch an existing blueprint and return the ORM model.
        :param blueprint_id: ID of the blueprint to patch
        :param body: PatchBodyModel to patch
        :param requester: User who patches the blueprint (for audit logging)
        :return: Patched blueprint ORM instance
        """
        existing_blueprint = await self.crud.get_by_id(blueprint_id)
        if not existing_blueprint:
            raise EntityNotFound("Blueprint not found")

        await self.audit_log_handler.create_log(existing_blueprint.id, requester.id, body.action)
        match body.action:
            case ModelActions.DISABLE:
                existing_blueprint.status = ModelStatus.DISABLED
            case ModelActions.ENABLE:
                if existing_blueprint.status == ModelStatus.DISABLED:
                    existing_blueprint.status = ModelStatus.ENABLED
                else:
                    raise EntityWrongState("Blueprint is already enabled")
            case _:
                raise ValueError(f"Action {body.action} is not supported")

        await self.event_sender.send_event(BlueprintResponse.model_validate(existing_blueprint), body.action)
        return existing_blueprint

    async def delete(self, blueprint_id: str | UUID, requester: UserDTO) -> None:
        await self.crud.delete(blueprint_id)
        await self.audit_log_handler.create_log(blueprint_id, requester.id, ModelActions.DELETE)

    async def create_workflow(
        self,
        blueprint_id: str | UUID,
        request: WorkflowRequest,
        requester: UserDTO,
    ) -> Workflow:
        """
        Create a BlueprintExecution with steps in topological order.
        """
        blueprint = await self.crud.get_by_id(blueprint_id)
        if blueprint is None:
            raise EntityNotFound("Blueprint not found")

        self._validate_constants(blueprint, request.variable_overrides, request.dependency_config_overrides)

        # Integrations are optional, but state backend ones can be used only through the storage
        if request.integration_ids:
            integrations = await self.integration_service.get_all_dto(filter={"id": request.integration_ids})
            validate_not_state_backend_integrations(integrations)

        # Blueprints saved before these checks ran on save may not pass them
        self._validate_nodes(blueprint)

        wiring_rules = [WiringRule(**w) for w in (blueprint.wiring or [])]
        nodes = list(blueprint.nodes)
        template_of_node = {n.node_id: n.template_id for n in nodes}
        labels = node_labels(nodes)

        ordered_nodes = self._topological_sort([n.node_id for n in nodes], wiring_rules)

        steps: list[WorkflowStepCreate] = []
        for node_id, position in ordered_nodes:
            key = str(node_id)
            merged_vars = self._resolve_variables_for_step(
                node_id=node_id,
                default_variables=blueprint.default_variables or {},
                variable_overrides=request.variable_overrides,
                wiring_rules=wiring_rules,
                completed_outputs={},  # no outputs yet; will be resolved at runtime
            )
            steps.append(
                WorkflowStepCreate(
                    template_id=template_of_node[node_id],
                    node_id=node_id,
                    node_label=labels[node_id],
                    resource_name=request.name_overrides.get(key) or None,
                    position=position,
                    resolved_variables=merged_vars,
                    resolved_dependency_config=dict(request.dependency_config_overrides.get(key, {})),
                    parent_resource_ids=request.parent_overrides.get(key, []),
                    source_code_version_id=request.source_code_version_overrides.get(key),
                    integration_ids=request.integration_ids,
                    secret_ids=request.secret_ids,
                    storage_id=request.storage_id,
                )
            )

        await self._validate_resource_names(nodes, steps, wiring_rules)

        workflow_create = WorkflowCreate(
            wiring_snapshot=wiring_rules,
            created_by=requester.id,
            steps=steps,
        )

        execution = await self.workflow_service.create(workflow_create.model_dump(mode="json"), requester)

        # Link the workflow to this blueprint via the association table
        _ = await self.crud.session.execute(
            blueprint_workflows.insert().values(blueprint_id=blueprint.id, workflow_id=execution.id)
        )

        workflow_orm = await self.workflow_service.crud.get_by_id(execution.id)
        if workflow_orm is None:
            raise ValueError("Workflow was not persisted")

        return workflow_orm

    async def _validate_resource_names(
        self,
        nodes: list[BlueprintNode],
        steps: list[WorkflowStepCreate],
        wiring_rules: list[WiringRule],
    ) -> None:
        """
        Every copy of a template must get its own resource name: reject copies whose names come out
        the same, and names known up front that are already taken.
        """
        template_of_node = {n.node_id: n.template for n in nodes}
        nodes_by_template: dict[UUID, list[UUID]] = defaultdict(list)
        for node in nodes:
            nodes_by_template[node.template_id].append(node.node_id)

        previews: dict[UUID, dict[NameKey, str | None]] = defaultdict(dict)
        for step in steps:
            node_id = step_key(step)
            template = template_of_node[node_id]

            pattern = step.resource_name or (template.configuration or {}).get("naming_convention")
            if not pattern:
                raise ValueError(f"Set a resource name for '{step.node_label}': its template has no naming convention")

            # Placeholders filled from the parents during the run differ when the parents do
            parents, _ = resolve_parent_nodes(
                node_id, [p.id for p in template.parents], nodes_by_template, wiring_rules
            )
            parent_key = ",".join(
                sorted([str(rid) for rid in step.parent_resource_ids] + [str(n) for n in parents.values()])
            )
            sources = {
                rule.target_variable: f"{rule.source_node}.{rule.source_type}.{rule.source_output}"
                for rule in wiring_rules
                if rule.target_node == node_id
            }
            values = {**step.resolved_dependency_config, **step.resolved_variables}
            preview = preview_resource_name(pattern, values, sources, parent_key)

            same_name = previews[step.template_id]
            if preview.key in same_name:
                raise ValueError(
                    f"'{same_name[preview.key]}' and '{step.node_label}' would both be named '{preview.display}', "
                    "give them different names"
                )
            same_name[preview.key] = step.node_label

            if preview.resolved and await self.resource_crud.count(
                filter={"name": preview.display, "template_id": step.template_id}
            ):
                raise ValueError(f"Resource name '{preview.display}' of '{step.node_label}' is already taken")

    @staticmethod
    def _validate_constants(
        blueprint: Any,
        variable_overrides: dict[str, dict[str, Any]],
        dependency_config_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """
        Ensure every constant declared in ``blueprint.configuration.constants``
        has a non-empty value supplied for each of its wired targets
        (``blueprint.configuration.constant_wires``): through ``variable_overrides``
        for input variables, ``dependency_config_overrides`` for dependency config.
        """
        configuration = blueprint.configuration or {}
        constants = configuration.get("constants") or []
        constant_wires = configuration.get("constant_wires") or []
        if not constants:
            return

        # Group wires by constant id (stored in source_template_id).
        wires_by_constant: dict[str, list[WiringRule]] = defaultdict(list)
        for wire in constant_wires:
            rule = WiringRule.model_validate(wire)
            wires_by_constant[str(rule.source_template_id)].append(rule)

        missing: list[str] = []
        for constant in constants:
            constant_id = str(constant["id"])
            name = constant.get("name") or constant_id
            wires = wires_by_constant.get(constant_id, [])
            if not wires:
                # Constant declared but not wired anywhere - nothing to validate.
                continue
            for wire in wires:
                overrides = (
                    dependency_config_overrides or {} if wire.target_type == "dependency_config" else variable_overrides
                )
                value = (overrides.get(str(wire.target_node)) or {}).get(wire.target_variable)
                if value is None or (isinstance(value, str) and value.strip() == ""):
                    missing.append(name)
                    break

        if missing:
            unique = sorted(set(missing))
            raise ValueError(f"Missing required constant values: {', '.join(unique)}")

    @staticmethod
    def _topological_sort(node_ids: list[UUID], wiring_rules: list[WiringRule]) -> list[tuple[UUID, int]]:
        """
        Sort blueprint nodes so that sources come before targets.
        Returns list of (node_id, position) tuples where position is the
        BFS level - nodes at the same level can execute in parallel.
        """
        id_set = set(node_ids)

        # Build adjacency: source → targets
        graph: dict[UUID, set[UUID]] = defaultdict(set)
        in_degree: dict[UUID, int] = {nid: 0 for nid in node_ids}

        for rule in wiring_rules:
            source, target = rule.source_node, rule.target_node
            if source in id_set and target in id_set:
                if target not in graph[source]:
                    graph[source].add(target)
                    in_degree[target] = in_degree.get(target, 0) + 1

        # Kahn's algorithm with level tracking
        queue = [nid for nid in node_ids if in_degree.get(nid, 0) == 0]
        result: list[tuple[UUID, int]] = []
        level = 0

        while queue:
            next_queue: list[UUID] = []
            for node in queue:
                result.append((node, level))
                for neighbor in graph.get(node, set()):
                    in_degree[neighbor] -= 1
                    if in_degree[neighbor] == 0:
                        next_queue.append(neighbor)
            queue = next_queue
            level += 1

        if len(result) != len(node_ids):
            raise ValueError("Circular dependency detected in blueprint wiring")

        return result

    @staticmethod
    def _resolve_variables_for_step(
        node_id: UUID,
        default_variables: dict[str, Any],
        variable_overrides: dict[str, Any],
        wiring_rules: list[WiringRule],
        completed_outputs: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Merge variables for the step of a blueprint node:
        1. Start with blueprint default_variables for this node
        2. Apply wired outputs from completed upstream steps
        3. Apply runtime variable_overrides
        """
        node_key = str(node_id)

        # 1) Blueprint defaults
        variables: dict[str, Any] = dict(default_variables.get(node_key, {}))

        # 2) Wired outputs from upstream
        for rule in wiring_rules:
            if str(rule.target_node) == node_key and rule.target_type == "variable":
                source_outputs = completed_outputs.get(str(rule.source_node), {})
                if rule.source_output in source_outputs:
                    variables[rule.target_variable] = source_outputs[rule.source_output]

        # 3) Runtime overrides
        variables.update(variable_overrides.get(node_key, {}))

        return variables
