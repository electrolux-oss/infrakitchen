import uuid
from datetime import datetime

import strawberry

from application.announcements.model import AnnouncementColor, AnnouncementDTO

# registers the enum in place, so the class itself is the GraphQL type
_ = strawberry.enum(AnnouncementColor, name="AnnouncementColor")


@strawberry.type
class AnnouncementType:
    id: uuid.UUID
    message: str
    color: AnnouncementColor
    enabled: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_pydantic(cls, announcement: AnnouncementDTO) -> "AnnouncementType":
        return cls(
            id=announcement.id,
            message=announcement.message,
            color=announcement.color,
            enabled=announcement.enabled,
            created_at=announcement.created_at,
            updated_at=announcement.updated_at,
        )


@strawberry.input
class AnnouncementInput:
    message: str
    color: AnnouncementColor
    enabled: bool
