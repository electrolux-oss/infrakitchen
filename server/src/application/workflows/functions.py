from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from uuid import UUID

from application.workflows.schema import WiringRule
from core.constants.model import ModelActions, ModelStatus
from core.users.functions import user_api_permission
from core.users.model import UserDTO


async def get_workflow_actions(requester: UserDTO, status: str) -> list[str]:
    apis = await user_api_permission(requester, "workflow")
    if not apis:
        return []
    requester_permissions = [apis.get("api:workflow", "")]

    actions: list[str] = []

    if "write" in requester_permissions or "admin" in requester_permissions:
        actions.append(ModelActions.EXECUTE)

    if status in (ModelStatus.PENDING, ModelStatus.ERROR):
        if "write" in requester_permissions or "admin" in requester_permissions:
            actions.append(ModelActions.EDIT)

    if "admin" in requester_permissions:
        actions.append(ModelActions.DELETE)

    return actions


def step_key(step: Any) -> UUID:
    """Blueprint node of a step; steps not created from a node are identified by their template."""
    return step.node_id or step.template_id


def wired_source_node_ids(target_node_id: UUID, wiring: Iterable[WiringRule]) -> set[UUID]:
    return {rule.source_node for rule in wiring if rule.target_node == target_node_id}


def resolve_parent_nodes(
    node_id: UUID,
    parent_template_ids: Iterable[UUID],
    nodes_by_template: Mapping[UUID, Sequence[UUID]],
    wiring: Iterable[WiringRule],
) -> tuple[dict[UUID, UUID], list[UUID]]:
    """
    The nodes creating the parents of ``node_id``, by parent template. A parent template used once is
    that node, one used more than once is the copy wired into ``node_id``. Parent templates without a
    node, e.g. external ones, are left out.

    :return: the parent nodes, and the parent templates where not exactly one copy is wired
    """
    wired = wired_source_node_ids(node_id, wiring)
    parents: dict[UUID, UUID] = {}
    ambiguous: list[UUID] = []
    for template_id in parent_template_ids:
        copies = list(nodes_by_template.get(template_id, []))
        if len(copies) > 1:
            copies = [copy for copy in copies if copy in wired]
            if len(copies) != 1:
                ambiguous.append(template_id)
                continue
        if copies:
            parents[template_id] = copies[0]
    return parents, ambiguous
