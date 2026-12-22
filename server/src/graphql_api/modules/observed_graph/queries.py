import uuid

import strawberry
from strawberry.types import Info

from application.observed_graph.dependencies import get_observed_graph_service
from core.config import InfrakitchenConfig
from core.errors import AccessDenied, CannotProceed
from core.personal_access_tokens.scopes import get_current_token_scopes, scope_allows
from core.users.functions import user_entity_ids, user_has_access_to_api, user_has_access_to_entity
from graphql_api.helpers import IsAuthenticated, check_api_permission

from .types import ObservedConflictsType, ObservedLandscapeType, ObservedUnitGraphType, ObservedUnitKind


async def _readable_entity_ids(info: Info, entity_name: str) -> set[uuid.UUID] | None:
    """Return readable UUIDs for `entity_name`, `None` for unrestricted access, or empty set for no access."""
    user = info.context.get("user")
    if user is None:
        return set()
    token_scopes = get_current_token_scopes()
    if token_scopes is not None and not scope_allows(token_scopes, "read", entity_name):
        return set()
    if not await user_has_access_to_api(user, entity_name, "read"):
        return set()
    raw_ids = await user_entity_ids(user, entity_name, "read")
    if raw_ids is None:
        return None
    out: set[uuid.UUID] = set()
    for s in raw_ids:
        try:
            out.add(uuid.UUID(str(s)))
        except ValueError:
            continue
    return out


def _require_observed_graph_enabled() -> None:
    if not InfrakitchenConfig().observed_graph:
        raise CannotProceed("Observed Graph is disabled, enable it in the feature flags")


@strawberry.type
class ObservedGraphQuery:
    @strawberry.field(permission_classes=[IsAuthenticated])
    async def observed_unit_graph(
        self, info: Info, unit_kind: ObservedUnitKind, unit_id: uuid.UUID
    ) -> ObservedUnitGraphType:
        _require_observed_graph_enabled()
        kind = unit_kind.value
        await check_api_permission(info, kind, ["read"])
        user = info.context.get("user")
        if not await user_has_access_to_entity(user, unit_id, action="read", entity_name=kind):
            raise AccessDenied(f"Access denied to {kind} {unit_id}.")

        allowed_resources = await _readable_entity_ids(info, "resource")
        allowed_executors = await _readable_entity_ids(info, "executor")

        dto = await get_observed_graph_service(info.context["session"]).get_unit_graph(
            kind,  # type: ignore[arg-type]
            unit_id,
            allowed_resource_ids=allowed_resources,
            allowed_executor_ids=allowed_executors,
        )
        return ObservedUnitGraphType.from_pydantic(dto)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def observed_conflicts(
        self,
        info: Info,
        dual_limit: int = 100,
        dual_offset: int = 0,
        shared_limit: int = 100,
        shared_offset: int = 0,
    ) -> ObservedConflictsType:
        _require_observed_graph_enabled()
        allowed_resources = await _readable_entity_ids(info, "resource")
        allowed_executors = await _readable_entity_ids(info, "executor")
        if allowed_resources == set() and allowed_executors == set():
            raise AccessDenied("Access denied to read observed conflicts.")

        dto = await get_observed_graph_service(info.context["session"]).get_conflicts(
            allowed_resource_ids=allowed_resources,
            allowed_executor_ids=allowed_executors,
            dual_limit=max(1, min(dual_limit, 500)),
            dual_offset=max(0, dual_offset),
            shared_limit=max(1, min(shared_limit, 500)),
            shared_offset=max(0, shared_offset),
        )
        return ObservedConflictsType.from_pydantic(dto)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def observed_landscape(
        self,
        info: Info,
        resource_ids: list[uuid.UUID],
    ) -> ObservedLandscapeType:
        _require_observed_graph_enabled()
        allowed_resources = await _readable_entity_ids(info, "resource")
        allowed_executors = await _readable_entity_ids(info, "executor")
        if allowed_resources == set() and allowed_executors == set():
            raise AccessDenied("Access denied to read observed landscape.")

        dto = await get_observed_graph_service(info.context["session"]).get_landscape(
            resource_ids=resource_ids,
            allowed_resource_ids=allowed_resources,
            allowed_executor_ids=allowed_executors,
        )
        return ObservedLandscapeType.from_pydantic(dto)
