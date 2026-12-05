import strawberry
from strawberry.types import Info

from application.general_settings.dependencies import get_general_settings_service
from application.general_settings.model import PLATFORM_NAME_SUFFIX
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.general_settings.types import GeneralSettingsInput, GeneralSettingsType


@strawberry.type
class GeneralSettingsMutation:
    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def update_general_settings(self, info: Info, input: GeneralSettingsInput) -> GeneralSettingsType:
        requester = info.context["request"].state.user
        # committed with the request session, like the other mutations
        updated = await get_general_settings_service(info.context["session"]).update(
            {PLATFORM_NAME_SUFFIX: input.platform_name_suffix}, requester
        )
        return GeneralSettingsType(platform_name_suffix=updated[PLATFORM_NAME_SUFFIX.key])
