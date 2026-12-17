from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import UUID as SAUUID, delete, func, insert, literal, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..cost_sources.model import FinopsCostSource
from .model import FinopsCostItemDaily, FinopsCostItemMonthly
from .schema import CostRow

INSERT_CHUNK_SIZE = 5000


def month_start(day: date) -> date:
    return day.replace(day=1)


class CostItemCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def replace_window(self, cost_source_id: UUID, start: date, end: date, rows: Sequence[CostRow]) -> int:
        """Replace the source's costs for ``start <= usage_date < end`` with ``rows``.

        Runs in the caller's transaction, so a failed sync keeps the previous costs.
        The monthly rollup of every month the window touches is rebuilt from the daily rows.
        """
        # one sync of a source at a time
        _ = await self.session.execute(
            select(FinopsCostSource.id).where(FinopsCostSource.id == cost_source_id).with_for_update()
        )

        _ = await self.session.execute(
            delete(FinopsCostItemDaily).where(
                FinopsCostItemDaily.cost_source_id == cost_source_id,
                FinopsCostItemDaily.usage_date >= start,
                FinopsCostItemDaily.usage_date < end,
            )
        )

        values = [
            {
                "cost_source_id": cost_source_id,
                "provider": row.provider,
                "account_id": row.account_id,
                "account_name": row.account_name,
                "service": row.service,
                "usage_date": row.usage_date,
                "cost": row.cost,
                "currency": row.currency,
            }
            for row in rows
            if start <= row.usage_date < end
        ]
        for i in range(0, len(values), INSERT_CHUNK_SIZE):
            _ = await self.session.execute(insert(FinopsCostItemDaily), values[i : i + INSERT_CHUNK_SIZE])

        await self.rebuild_monthly(cost_source_id, month_start(start), end)
        return len(values)

    async def has_rows(self, cost_source_id: UUID, start: date, end: date) -> bool:
        result = await self.session.execute(
            select(FinopsCostItemDaily.id)
            .where(
                FinopsCostItemDaily.cost_source_id == cost_source_id,
                FinopsCostItemDaily.usage_date >= start,
                FinopsCostItemDaily.usage_date < end,
            )
            .limit(1)
        )
        return result.first() is not None

    async def rebuild_monthly(self, cost_source_id: UUID, first_month: date, end: date) -> None:
        """Sum the daily costs of the months from ``first_month`` to the month before ``end``."""
        _ = await self.session.execute(
            delete(FinopsCostItemMonthly).where(
                FinopsCostItemMonthly.cost_source_id == cost_source_id,
                FinopsCostItemMonthly.usage_month >= first_month,
                FinopsCostItemMonthly.usage_month < end,
            )
        )
        daily = FinopsCostItemDaily
        usage_month = func.date_trunc(literal_column("'month'"), daily.usage_date).cast(
            FinopsCostItemMonthly.usage_month.type
        )
        columns = (
            daily.provider,
            daily.account_id,
            daily.account_name,
            daily.service,
            daily.category,
            daily.currency,
        )
        aggregated = (
            select(
                literal(cost_source_id, SAUUID(as_uuid=True)).label("cost_source_id"),
                *columns,
                usage_month.label("usage_month"),
                func.sum(daily.cost).label("cost"),
            )
            .where(
                daily.cost_source_id == cost_source_id,
                daily.usage_date >= first_month,
                daily.usage_date < end,
            )
            .group_by(*columns, usage_month)
        )
        _ = await self.session.execute(
            insert(FinopsCostItemMonthly).from_select(
                [
                    "cost_source_id",
                    "provider",
                    "account_id",
                    "account_name",
                    "service",
                    "category",
                    "currency",
                    "usage_month",
                    "cost",
                ],
                aggregated,
            )
        )

    async def date_range(self, cost_source_id: UUID) -> tuple[date | None, date | None]:
        result = await self.session.execute(
            select(func.min(FinopsCostItemDaily.usage_date), func.max(FinopsCostItemDaily.usage_date)).where(
                FinopsCostItemDaily.cost_source_id == cost_source_id
            )
        )
        first, last = result.one()
        return first, last
