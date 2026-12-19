import dataclasses

import strawberry
from strawberry.types import Info

from application.general_settings.dependencies import get_ai_assist_settings_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.ai_assist_settings.types import AiAssistSettingsInput, AiAssistSettingsType


@strawberry.type
class AiAssistSettingsMutation:
    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def update_ai_assist_settings(self, info: Info, input: AiAssistSettingsInput) -> AiAssistSettingsType:
        requester = info.context["request"].state.user
        # committed with the request session, like the other mutations
        updated = await get_ai_assist_settings_service(info.context["session"]).update(
            dataclasses.asdict(input), requester
        )
        return AiAssistSettingsType.from_settings(updated)
