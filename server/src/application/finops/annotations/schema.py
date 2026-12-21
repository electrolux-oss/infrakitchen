import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class AnnotationBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    annotation_date: date


class AnnotationCreate(AnnotationBase):
    pass


class AnnotationUpdate(AnnotationBase):
    pass


class AnnotationResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    annotation_date: date
    created_by: uuid.UUID | None = None
    created_by_identifier: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
