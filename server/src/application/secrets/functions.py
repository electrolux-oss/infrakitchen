from uuid import UUID

from core.constants.model import ModelActions, ModelStatus
from core.users.functions import user_api_permission, user_entity_permissions
from core.users.model import UserDTO


async def get_secret_actions(requester: UserDTO, secret_id: str | UUID, status: ModelStatus) -> list[str]:
    """Get all actions available for a secret based on user permissions and secret status.

    Admin on the secret itself (`secret:<id>`) or on the whole API (`api:secret`) grants the actions.
    """
    entity_permissions = await user_entity_permissions(requester, secret_id, "secret")
    apis = await user_api_permission(requester, "secret")
    is_admin = "admin" in entity_permissions or (apis is not None and apis.get("api:secret") == "admin")
    if not is_admin:
        return []

    actions: list[str] = []

    if status == ModelStatus.ENABLED:
        actions.append(ModelActions.EDIT)
        actions.append(ModelActions.DISABLE)
    if status == ModelStatus.DISABLED:
        actions.append(ModelActions.ENABLE)
        actions.append(ModelActions.DELETE)

    return actions
