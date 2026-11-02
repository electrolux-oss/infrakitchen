import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, UUID, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from application.integrations.model import Integration
from core.base_models import Base

from ..constants import SyncStatus


class FinopsCostSource(Base):
    """A cloud integration whose costs are synced into InfraKitchen."""

    __tablename__: str = "finops_cost_sources"

    integration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("integrations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    integration: Mapped[Integration] = relationship("Integration", lazy="joined")
    provider: Mapped[str] = mapped_column(String, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    # provider specific settings, see the settings_model of its cost client
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # regexes matched against the account id and name
    account_include: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    account_exclude: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    # months of history fetched by the first sync, the provider default when empty
    backfill_months: Mapped[int | None] = mapped_column(Integer, nullable=True)

    sync_status: Mapped[str] = mapped_column(
        String, default=SyncStatus.NEVER, server_default=SyncStatus.NEVER.value, nullable=False
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())
