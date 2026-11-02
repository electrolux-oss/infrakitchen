import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import UUID, DateTime, ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import Base

from ..constants import DEFAULT_CURRENCY


class FinopsBudget(Base):
    """Annual budget for all costs, one provider or one cost source."""

    __tablename__: str = "finops_budgets"

    name: Mapped[str] = mapped_column(String, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_type: Mapped[str] = mapped_column(String, nullable=False)
    # provider name or cost source id, empty for all costs
    scope_value: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    # set for a cost source budget, so the budget goes with its cost source
    cost_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("finops_cost_sources.id", ondelete="CASCADE"), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())

    __table_args__ = (Index("uq_finops_budgets_scope", "year", "scope_type", "scope_value", unique=True),)
