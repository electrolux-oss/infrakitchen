from enum import Enum
from typing import Any

import strawberry

from core.casbin.enforcer import CasbinEnforcer
from core.database import FieldSpec
from core.errors import AccessDenied, AccessUnauthorized
from core.models.encrypted_secret import EncryptedSecretStr
from strawberry.permission import BasePermission
from strawberry.types import Info
from strawberry.types.nodes import SelectedField, Selection

from core.audit_logs.functions import audit_permission_denial
from core.personal_access_tokens.scopes import get_current_token_scopes, scope_allows
from core.sso.functions import get_user_from_token
from core.users.functions import user_entity_ids, user_has_access_to_api, user_is_super_admin
from core.users.model import UserDTO


# --- Auth permission ---


class IsAuthenticated(BasePermission):
    message = "Not authenticated. Please provide a valid bearer token in the Authorization header."

    async def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        return info.context.get("user") is not None


class IsSuperAdmin(BasePermission):
    message = "Access denied. You must be a super admin to perform this action."

    async def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        user = info.context.get("user")
        return user is not None and await user_is_super_admin(user)


async def check_api_permission(info: Info, entity_name: str, policies: list[str]) -> None:
    user: UserDTO | None = info.context.get("user")
    if user is None:
        raise AccessUnauthorized("Not authenticated.")

    # Agent tokens (scoped PATs) clamp the effective permission set: every
    # requested policy must be covered by the token's granted scopes.
    token_scopes = get_current_token_scopes()
    entity = entity_name.removesuffix("s")
    if token_scopes is not None:
        if not any(scope_allows(token_scopes, policy, entity) for policy in policies):
            await audit_permission_denial(
                None,
                user.id,
                entity_name=entity_name,
                policies=policies,
                limited_by="token_scopes",
            )
            raise AccessDenied(
                f"Access denied. The token's granted scopes do not allow {', '.join(policies)} {entity_name}."
            )
        # Fall through to the normal Casbin check so entity-level, project-
        # scoped and deactivated-user rules still apply.

    await check_user_api_permission(info, entity_name, policies)


async def check_user_api_permission(info: Info, entity_name: str, policies: list[str]) -> None:
    """Casbin check of the authenticated user's own permissions, without the token scope clamp."""
    user: UserDTO | None = info.context.get("user")
    if user is None:
        raise AccessUnauthorized("Not authenticated.")

    token_scopes = get_current_token_scopes()
    entity = entity_name.removesuffix("s")

    casbin_enforcer = CasbinEnforcer()
    if casbin_enforcer.enforcer is None:
        _ = await casbin_enforcer.get_enforcer()
    if casbin_enforcer.enforcer is None:
        raise RuntimeError("Casbin enforcer is not initialized")

    if user.deactivated is True:
        raise AccessUnauthorized("Not authenticated.")

    if entity in (
        "resource",
        "resource_temp_state",
        "executor",
        "favorite",
        "integration",
        "workspace",
    ):
        # Some entities have their own permission control system using the `user_has_access_to_entity` function
        if await user_has_access_to_api(user, entity, "read"):
            return

    for method in policies:
        if await user_has_access_to_api(user, entity, method):
            return

    limited_by = "owner_permissions" if token_scopes is not None else "user_permissions"
    await audit_permission_denial(
        None,
        user.id,
        entity_name=entity_name,
        policies=policies,
        limited_by=limited_by,
    )
    raise AccessDenied(f"Access denied. You do not have permission to {', '.join(policies)} {entity_name}.")


@strawberry.enum(description="Access level a list query can be limited to.")
class EntityAccess(Enum):
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"


async def resolve_access_restriction(
    info: Info,
    entity_name: str,
    access: EntityAccess | None,
    include_ids: list[Any] | None = None,
) -> set[str] | None:
    """Ids a list query must be limited to for the requested `access` level.

    None means no restriction (no `access` requested, or the user has wildcard access).
    `include_ids` are always kept (e.g. entities already attached or inherited from a parent).
    """
    if access is None:
        return None
    user: UserDTO | None = info.context.get("user")
    if user is None:
        raise AccessUnauthorized("Not authenticated.")
    ids = await user_entity_ids(user, entity_name, access.value)
    if ids is None:
        return None
    return ids | {str(entity_id) for entity_id in include_ids or []}


# --- Field introspection ---


def get_selection_fields(selection: Selection | None) -> set[str]:
    """Extract the set of field names requested in a GraphQL selection node."""
    if selection is None:
        return set()
    fields: set[str] = set()
    for sub in getattr(selection, "selections", []):
        if isinstance(sub, SelectedField):
            fields.add(sub.name)
    return fields


def get_entity_selection(selections: list[Selection] | Selection | None, entity_name: str) -> SelectedField | None:
    """Extract the SelectedField node corresponding to a specific entity name from a GraphQL selection.
    This is useful for determining which fields are requested for a specific entity in the query, especially when
    the same entity may be selected at multiple levels (e.g. "integration" at both top-level and inside a nested field).
    Returns the SelectedField node for the specified entity name, or None if not found.
    """
    if selections is None:
        return None

    if isinstance(selections, list):
        for selection in selections:
            if isinstance(selection, SelectedField) and selection.name == entity_name:
                return selection
            for sub in getattr(selection, "selections", []):
                if isinstance(sub, SelectedField) and sub.name == entity_name:
                    return sub
    else:
        if isinstance(selections, SelectedField) and selections.name == entity_name:
            return selections
        for sub in getattr(selections, "selections", []):
            if isinstance(sub, SelectedField) and sub.name == entity_name:
                return sub

    return None


def build_field_spec(selection: SelectedField | None) -> FieldSpec | None:
    """Convert a GraphQL SelectedField tree into a FieldSpec dict.

    Returns None when no fields are selected (meaning "load everything").
    Leaf fields map to None, nested selections map to a recursive FieldSpec.

    Example result: {"name": None, "children": {"id": None, "name": None}}
    """
    if selection is None:
        return None
    result: FieldSpec = {}
    for sub in getattr(selection, "selections", []):
        if isinstance(sub, SelectedField):
            sub_selections = getattr(sub, "selections", [])
            if sub_selections:
                result[sub.name] = build_field_spec(sub)
            else:
                result[sub.name] = None
    return result or None


# --- Sensitive value masking ---

MASKED_SECRET = "********"
ENCRYPTED_SECRET_PREFIX = "EncryptedSecretStr:"


def mask_sensitive_values(value: Any) -> Any:
    """Recursively mask encrypted secret payloads for API-safe responses."""
    if isinstance(value, dict):
        return {k: mask_sensitive_values(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_sensitive_values(v) for v in value]
    if isinstance(value, tuple):
        return tuple(mask_sensitive_values(v) for v in value)
    if isinstance(value, EncryptedSecretStr):
        return MASKED_SECRET
    if isinstance(value, str) and value.startswith(ENCRYPTED_SECRET_PREFIX):
        return MASKED_SECRET
    return value


# --- Filter / sort / pagination parsers ---


def parse_sort(sort: list[str] | None) -> tuple[str, str] | None:
    """Convert a [field, direction] list into the tuple expected by evaluate_sqlalchemy_sorting."""
    if sort and len(sort) >= 2:
        return (sort[0], sort[1])
    return None


MAX_PAGE_SIZE = 1000


def parse_range(range: list[int] | None) -> tuple[int, int] | None:  # noqa: A002
    """Convert a [skip, end] list into the tuple expected by evaluate_sqlalchemy_pagination.

    Client ranges are capped at MAX_PAGE_SIZE rows so one query cannot pull a whole table.
    """
    if range and len(range) >= 2:
        skip, end = range[0], range[1]
        if skip < 0 or end < skip:
            raise ValueError("Invalid range: expected [skip, end] with 0 <= skip <= end")
        return (skip, min(end, skip + MAX_PAGE_SIZE))
    return None


async def authenticate_subscription(info: Info) -> UserDTO:
    """Authenticate the GraphQL WS ``connection_init`` token.

    Clients must send ``{"type": "connection_init", "payload": {"token": "<token>"}}``
    when opening the WebSocket. The token is resolved through the same shared
    auth path as HTTP requests, so JWTs and personal access tokens behave the same.

    Raises:
        PermissionError: If the token is missing or invalid.
    """
    connection_params: dict[str, str] = info.context.get("connection_params") or {}  # type: ignore[assignment]
    token = connection_params.get("token")
    if not token:
        raise PermissionError("Authentication required: send token in connection_init payload")

    service = info.context.get("sso_service")
    if service is None:
        raise PermissionError("Authentication service unavailable")

    try:
        user = await get_user_from_token(service, token)
    except Exception as error:
        raise PermissionError("Invalid authentication token") from error

    info.context["user"] = user
    request = info.context.get("request")
    if request is not None and hasattr(request, "state"):
        request.state.user = user

    return user
