import strawberry
from strawberry.types import Info

from application.general_settings.dependencies import get_ai_assist_settings_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.ai_assist_settings.types import AiAssistSettingsType


@strawberry.type
class AiAssistSettingsQuery:
    @strawberry.field(permission_classes=[IsSuperAdmin])
    async def ai_assist_settings(self, info: Info) -> AiAssistSettingsType:
        settings = await get_ai_assist_settings_service(info.context["session"]).get()
        return AiAssistSettingsType.from_settings(settings)
