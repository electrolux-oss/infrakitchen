import strawberry
from strawberry.types import Info

from application.announcements.dependencies import get_announcement_service
from graphql_api.helpers import IsSuperAdmin
from graphql_api.modules.announcement.types import AnnouncementType


@strawberry.type
class AnnouncementQuery:
    @strawberry.field(permission_classes=[IsSuperAdmin])
    async def announcements(self, info: Info) -> list[AnnouncementType]:
        """Every announcement, enabled or not; users see the enabled ones through globalConfig."""
        announcements = await get_announcement_service(info.context["session"]).get_all()
        return [AnnouncementType.from_pydantic(announcement) for announcement in announcements]
