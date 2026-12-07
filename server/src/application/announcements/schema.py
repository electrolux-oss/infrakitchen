from pydantic import BaseModel, Field, field_validator

from .model import ANNOUNCEMENT_MESSAGE_MAX_LENGTH, DEFAULT_ANNOUNCEMENT_COLOR, AnnouncementColor


class AnnouncementInput(BaseModel):
    """An announcement as an admin creates or edits it."""

    message: str = Field(min_length=1, max_length=ANNOUNCEMENT_MESSAGE_MAX_LENGTH)
    color: AnnouncementColor = DEFAULT_ANNOUNCEMENT_COLOR
    enabled: bool = True

    @field_validator("message", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
