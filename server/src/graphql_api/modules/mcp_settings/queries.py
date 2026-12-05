import strawberry
from strawberry.types import Info

from application.general_settings.dependencies import get_mcp_settings_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.mcp_settings.types import McpOptionType, mcp_options_from_settings


@strawberry.type
class McpSettingsQuery:
    @strawberry.field(permission_classes=[IsSuperAdmin])
    async def mcp_settings(self, info: Info) -> list[McpOptionType]:
        settings = await get_mcp_settings_service(info.context["session"]).get()
        return mcp_options_from_settings(settings)
