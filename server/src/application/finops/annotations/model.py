import uuid
from datetime import date, datetime

from sqlalchemy import UUID, Date, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.base_models import Base
from core.users.model import User


class FinopsAnnotation(Base):
    """A note on a date of the cost graphs, like a cost optimization that has been done."""

    __tablename__: str = "finops_annotations"

    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    annotation_date: Mapped[date] = mapped_column(Date, nullable=False)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    creator: Mapped[User | None] = relationship("User", lazy="joined")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())

    __table_args__ = (Index("ix_finops_annotations_date", "annotation_date"),)
