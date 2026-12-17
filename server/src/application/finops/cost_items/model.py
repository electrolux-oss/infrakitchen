import uuid
from datetime import date
from decimal import Decimal
from sqlalchemy import UUID, BigInteger, Date, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import Base

from ..constants import DEFAULT_CURRENCY


class _CostItemColumns:
    """Columns shared by the daily and monthly cost tables."""

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)  # pyright: ignore[reportIncompatibleVariableOverride]
    cost_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("finops_cost_sources.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String, nullable=False)
    account_id: Mapped[str] = mapped_column(String, nullable=False)
    account_name: Mapped[str] = mapped_column(String, nullable=False)
    service: Mapped[str] = mapped_column(String, nullable=False)
    # not set yet, reserved for user defined categories
    category: Mapped[str] = mapped_column(String, default="", nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)


class FinopsCostItemDaily(_CostItemColumns, Base):  # pyright: ignore[reportIncompatibleVariableOverride]
    __tablename__: str = "finops_cost_items_daily"

    usage_date: Mapped[date] = mapped_column(Date, nullable=False)

    __table_args__ = (
        Index("ix_finops_cost_items_daily_usage_date", "usage_date"),
        Index("ix_finops_cost_items_daily_source_date", "cost_source_id", "usage_date"),
        Index("ix_finops_cost_items_daily_provider_date", "provider", "usage_date"),
    )


class FinopsCostItemMonthly(_CostItemColumns, Base):  # pyright: ignore[reportIncompatibleVariableOverride]
    """Daily costs summed per month, rebuilt by every sync for the months it touched."""

    __tablename__: str = "finops_cost_items_monthly"

    # first day of the month
    usage_month: Mapped[date] = mapped_column(Date, nullable=False)

    __table_args__ = (
        Index("ix_finops_cost_items_monthly_usage_month", "usage_month"),
        Index("ix_finops_cost_items_monthly_source_month", "cost_source_id", "usage_month"),
        Index("ix_finops_cost_items_monthly_provider_month", "provider", "usage_month"),
    )
