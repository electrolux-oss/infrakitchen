import strawberry
from strawberry.types import Info

from application.general_settings.dependencies import get_mcp_settings_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.mcp_settings.types import McpOptionChangeInput, McpOptionType, mcp_options_from_settings


@strawberry.type
class McpSettingsMutation:
    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def update_mcp_settings(self, info: Info, changes: list[McpOptionChangeInput]) -> list[McpOptionType]:
        """Turn the listed MCP options on or off; every option not listed keeps its state."""
        requester = info.context["request"].state.user
        # committed with the request session, like the other mutations
        updated = await get_mcp_settings_service(info.context["session"]).update(
            {change.key: change.enabled for change in changes}, requester
        )
        return mcp_options_from_settings(updated)
