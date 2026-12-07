import uuid

import strawberry
from pydantic import ValidationError
from strawberry.types import Info

from application.announcements import schema as announcement_schema
from application.announcements.dependencies import get_announcement_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.announcement.types import AnnouncementInput, AnnouncementType


def _validate(input: AnnouncementInput) -> announcement_schema.AnnouncementInput:
    # GraphQL already checks the color; the schema strips the message and checks its length
    try:
        return announcement_schema.AnnouncementInput.model_validate(
            {"message": input.message, "color": input.color, "enabled": input.enabled}
        )
    except ValidationError as error:
        raise ValueError(error.errors()[0]["msg"]) from error


@strawberry.type
class AnnouncementMutation:
    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def create_announcement(self, info: Info, input: AnnouncementInput) -> AnnouncementType:
        requester = info.context["request"].state.user
        service = get_announcement_service(info.context["session"])
        created = await service.create(_validate(input), requester)
        return AnnouncementType.from_pydantic(created)

    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def update_announcement(self, info: Info, id: uuid.UUID, input: AnnouncementInput) -> AnnouncementType:
        requester = info.context["request"].state.user
        service = get_announcement_service(info.context["session"])
        updated = await service.update(id, _validate(input), requester)
        return AnnouncementType.from_pydantic(updated)

    @strawberry.mutation(permission_classes=[IsSuperAdmin])
    async def delete_announcement(self, info: Info, id: uuid.UUID) -> bool:
        requester = info.context["request"].state.user
        await get_announcement_service(info.context["session"]).delete(id, requester)
        return True
