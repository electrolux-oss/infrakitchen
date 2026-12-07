import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from sqlalchemy import UUID, Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import Base

ANNOUNCEMENT_MESSAGE_MAX_LENGTH = 500


class AnnouncementColor(StrEnum):
    # lowercase members: GraphQL uses the member names as the enum values
    blue = "blue"
    green = "green"
    orange = "orange"
    red = "red"


DEFAULT_ANNOUNCEMENT_COLOR = AnnouncementColor.blue


class Announcement(Base):
    """A message an admin shows at the top of every page, for example planned maintenance."""

    __tablename__: str = "announcements"

    message: Mapped[str] = mapped_column(Text, nullable=False)
    color: Mapped[str] = mapped_column(String(20), nullable=False, default=DEFAULT_ANNOUNCEMENT_COLOR)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)


class AnnouncementDTO(BaseModel):
    id: uuid.UUID
    message: str
    color: AnnouncementColor
    enabled: bool
    created_at: datetime
    updated_at: datetime
    created_by: uuid.UUID | None = None
    updated_by: uuid.UUID | None = None

    model_config = ConfigDict(from_attributes=True)
