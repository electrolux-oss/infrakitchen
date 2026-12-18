from collections.abc import Sequence
from typing import Any
from uuid import UUID

from casbin.util.builtin_operators import key_match

from core.casbin.enforcer import CasbinEnforcer
from core.constants.model import ModelActions
from core.errors import AccessDenied
from core.personal_access_tokens.scopes import get_current_token_scopes, scope_allows


from ..users.accounts import primary_user_id
from ..users.model import UserDTO


# actions that satisfy a requested access level (higher levels imply lower ones)
ENTITY_ACCESS_ACTIONS: dict[str, tuple[str, ...]] = {
    "read": ("read", "write", "admin"),
    "write": ("write", "admin"),
    "admin": ("admin",),
}


def token_allows(action: str, entity_name: str | None) -> bool:
    """Scoped tokens (PATs, MCP OAuth) never exceed their scopes and never act as admin."""
    scopes = get_current_token_scopes()
    if scopes is None:
        return True
    return entity_name is not None and scope_allows(scopes, action, entity_name)


def _resolve_subject_id(user: UserDTO) -> UUID:
    """Casbin subject id for a user (see `primary_user_id`). Rejects deactivated accounts."""
    if user.deactivated is True:
        raise AccessDenied("User account is deactivated")
    if user.primary_account and user.primary_account[0].deactivated is True:
        raise AccessDenied("Primary account is deactivated")
    return primary_user_id(user)


async def user_has_access_to_entity(
    user: UserDTO | None, entity_id: str | UUID, action: str, entity_name: str | None = "resource"
) -> bool:
    if user is None:
        return False
    if not token_allows(action, entity_name):
        return False

    user_id = _resolve_subject_id(user)

    enforcer = await _get_casbin_enforcer()

    for act in ENTITY_ACCESS_ACTIONS[action]:
        if enforcer.enforce(f"user:{user_id}", f"{entity_name}:{entity_id}", act) is True:
            return True

    return False


async def user_has_access_to_api(user: UserDTO | None, api: str, action: str) -> bool:
    if user is None:
        return False

    user_id = _resolve_subject_id(user)

    enforcer = await _get_casbin_enforcer()

    for act in ENTITY_ACCESS_ACTIONS[action]:
        if enforcer.enforce(f"user:{user_id}", f"api:{api}", act) is True:
            return True

    return False


async def user_apis_permissions(user: UserDTO | None) -> dict[str, str]:
    def filter_policies(policies: list[list[str]]) -> dict[str, str]:
        filtered: dict[str, str] = {}
        for policy in policies:
            action = policy[2]
            entity = policy[1]
            if filtered.get(entity) is None:
                filtered[entity] = action
            else:
                # Keep the highest permission level
                if action == "admin":
                    filtered[entity] = "admin"
                    continue

                if filtered[entity] == "admin":
                    continue

                if action == "write":
                    filtered[entity] = action
                    continue

                if filtered[entity] != "read" and action == "read":
                    continue
                filtered[entity] = action
        return filtered

    if user is None:
        raise ValueError("User must not be None and must have an ID")

    user_id = _resolve_subject_id(user)

    enforcer = await _get_casbin_enforcer()
    policies = await enforcer.get_implicit_permissions_for_user(f"user:{user_id}")
    return filter_policies(policies)


async def user_api_permission(user: UserDTO | None, api: str) -> dict[str, str] | None:
    apis_permissions = await user_apis_permissions(user)
    if apis_permissions.get("*") == "admin":
        # User has super admin access
        level = "admin"
    else:
        level = apis_permissions.get(f"api:{api}")
    if level is None:
        return None
    levels = ["read", "write", "admin"]
    if level not in levels:
        return {f"api:{api}": level}
    # the highest level up to the policy's that the requester's token allows
    allowed = [action for action in levels[: levels.index(level) + 1] if token_allows(action, api)]
    return {f"api:{api}": allowed[-1]} if allowed else None


async def user_entity_permissions(user: UserDTO | None, entity_id: str | UUID, entity_name: str) -> list[str]:
    if user is None:
        raise ValueError("User must not be None and must have an ID")

    user_id = _resolve_subject_id(user)

    enforcer = await _get_casbin_enforcer()

    if enforcer.enforce(f"user:{user_id}", f"{entity_name}:{entity_id}", "admin") is True:
        permissions = ["read", "write", "admin"]
    elif enforcer.enforce(f"user:{user_id}", f"{entity_name}:{entity_id}", "write") is True:
        permissions = ["read", "write"]
    elif enforcer.enforce(f"user:{user_id}", f"{entity_name}:{entity_id}", "read") is True:
        permissions = ["read"]
    else:
        return []

    return [action for action in permissions if token_allows(action, entity_name)]


async def require_entity_write_access(
    user: UserDTO | None,
    entity_name: str,
    entity_ids: Sequence[str | UUID] | None,
    exempt_ids: set[str] | None = None,
) -> None:
    """Raise AccessDenied unless the user has write or admin on every entity not in exempt_ids."""
    for entity_id in entity_ids or []:
        if exempt_ids and str(entity_id) in exempt_ids:
            continue
        permissions = await user_entity_permissions(user, entity_id, entity_name)
        if "write" not in permissions and "admin" not in permissions:
            raise AccessDenied(f"You don't have write access to {entity_name} {entity_id}")


async def user_entity_ids(user: UserDTO | None, entity_name: str, action: str) -> set[str] | None:
    """IDs of `entity_name` entities the user may perform `action` on.

    Returns None when access is unrestricted (a wildcard policy such as `*` or
    `integration:*`). Matching follows the Casbin model (roles + keyMatch), so the
    result agrees with `user_entity_permissions` for every id.
    """
    if user is None:
        raise ValueError("User must not be None and must have an ID")
    if action not in ENTITY_ACCESS_ACTIONS:
        raise ValueError(f"Unknown action: {action}")
    if not token_allows(action, entity_name):
        return set()

    user_id = _resolve_subject_id(user)
    enforcer = await _get_casbin_enforcer()
    policies = await enforcer.get_implicit_permissions_for_user(f"user:{user_id}")

    allowed_actions = ENTITY_ACCESS_ACTIONS[action]
    prefix = f"{entity_name}:"
    ids: set[str] = set()
    for policy in policies:
        policy_object, policy_action = policy[1], policy[2]
        if policy_action not in allowed_actions:
            continue
        if "*" in policy_object:
            if key_match(f"{prefix}any", policy_object):
                return None
            continue
        if policy_object.startswith(prefix):
            ids.add(policy_object.removeprefix(prefix))
    return ids


async def user_is_super_admin(user: UserDTO | None) -> bool:
    if user is None:
        return False
    if get_current_token_scopes() is not None:
        return False

    user_id = _resolve_subject_id(user)

    casbin_enforcer = CasbinEnforcer()
    if casbin_enforcer.enforcer is None:
        _ = await casbin_enforcer.get_enforcer()
    if casbin_enforcer.enforcer is None:
        raise RuntimeError("Casbin enforcer is not initialized")

    requester_roles = await casbin_enforcer.get_user_roles(user_id)

    if "super" not in requester_roles:
        return False
    return True


async def _get_casbin_enforcer():
    casbin_enforcer = CasbinEnforcer()
    if casbin_enforcer.enforcer is None:
        _ = await casbin_enforcer.get_enforcer()
    if casbin_enforcer.enforcer is None:
        raise RuntimeError("Casbin enforcer is not initialized")
    return casbin_enforcer.enforcer


def _expand_subjects_to_user_ids(enforcer: Any, subjects: set[str]) -> set[str]:
    """Resolve policy subjects (``user:<id>`` or role names, possibly nested) to user IDs."""
    user_ids: set[str] = set()
    visited_roles: set[str] = set()
    pending = list(subjects)
    while pending:
        subject = pending.pop()
        if subject.startswith("user:"):
            user_ids.add(subject.removeprefix("user:"))
            continue
        if subject in visited_roles:
            continue
        visited_roles.add(subject)
        pending.extend(member for member, *_ in enforcer.get_filtered_named_grouping_policy("g", 1, subject))
    return user_ids


async def get_entity_admin_user_ids(entities: list[tuple[str, str | UUID]]) -> set[str]:
    """IDs of users holding ``admin`` on any of the given ``(entity_name, entity_id)`` pairs.

    The global ``*`` (super admin) policy is ignored, so super admins are only included
    when they were granted admin on the entity itself.
    """
    enforcer = await _get_casbin_enforcer()
    objects = [f"{entity_name}:{entity_id}" for entity_name, entity_id in entities]
    subjects = {
        subject
        for subject, policy_object, *_ in enforcer.get_filtered_policy(2, "admin")
        if policy_object != "*" and any(key_match(obj, policy_object) for obj in objects)
    }
    return _expand_subjects_to_user_ids(enforcer, subjects)


async def get_super_admin_user_ids() -> set[str]:
    enforcer = await _get_casbin_enforcer()
    return _expand_subjects_to_user_ids(enforcer, {"super"})


async def get_user_actions(requester: UserDTO | None) -> list[str]:
    if await user_is_super_admin(requester) is False:
        return []
    return [ModelActions.EDIT, ModelActions.DELETE, ModelActions.REMOVE_ACCESS]
