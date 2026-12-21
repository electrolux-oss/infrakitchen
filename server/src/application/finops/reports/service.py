from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from application.integrations.model import Integration

from ..cost_items.model import FinopsCostItemDaily, FinopsCostItemMonthly
from ..cost_sources.model import FinopsCostSource
from ..sync.window import add_months
from .schema import (
    CostAccountOption,
    CostFilter,
    CostFilterOptions,
    CostServiceRef,
    CostGranularity,
    CostGroupBy,
    CostPoint,
    CostReport,
    CostSeries,
    CostServiceTotal,
    CostSourceOption,
    IntegrationCostSummary,
)

OTHERS_KEY = "__others__"
OTHERS_LABEL = "Others"

type CostTable = type[FinopsCostItemDaily] | type[FinopsCostItemMonthly]


@dataclass(frozen=True)
class GroupedCost:
    key: str
    label: str
    provider: str | None
    period: date
    amount: Decimal


def periods_between(date_from: date, date_to: date, granularity: CostGranularity) -> list[date]:
    """Every period of the report, so periods without costs show as zero."""
    periods: list[date] = []
    if granularity == CostGranularity.MONTHLY:
        current = date_from.replace(day=1)
        while current <= date_to:
            periods.append(current)
            current = add_months(current, 1)
        return periods
    current = date_from
    while current <= date_to:
        periods.append(current)
        current += timedelta(days=1)
    return periods


def build_series(rows: Iterable[GroupedCost], periods: list[date], top_n: int | None) -> list[CostSeries]:
    """Series per group sorted by total, the groups after the first ``top_n`` summed into "Others"."""
    amounts: dict[str, dict[date, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    labels: dict[str, str] = {}
    providers: dict[str, str | None] = {}
    for row in rows:
        amounts[row.key][row.period] += row.amount
        labels.setdefault(row.key, row.label)
        providers.setdefault(row.key, row.provider)

    totals = {key: sum(by_period.values(), Decimal(0)) for key, by_period in amounts.items()}
    ordered = sorted(totals, key=lambda key: (-totals[key], labels[key].lower(), labels[key]))
    if top_n is not None and top_n > 0 and len(ordered) > top_n:
        shown, folded = ordered[:top_n], ordered[top_n:]
    else:
        shown, folded = ordered, []

    def series(key: str, label: str, by_period: dict[date, Decimal], provider: str | None) -> CostSeries:
        return CostSeries(
            key=key,
            label=label,
            provider=provider,
            total=float(sum(by_period.values(), Decimal(0))),
            points=[CostPoint(period=period, amount=float(by_period.get(period, Decimal(0)))) for period in periods],
        )

    result = [series(key, labels[key], amounts[key], providers[key]) for key in shown]
    if folded:
        others: dict[date, Decimal] = defaultdict(Decimal)
        for key in folded:
            for period, amount in amounts[key].items():
                others[period] += amount
        result.append(series(OTHERS_KEY, f"{OTHERS_LABEL} ({len(folded)})", others, None))
    return result


def previous_period(filter: CostFilter, granularity: CostGranularity) -> tuple[date, date]:
    """The days right before the report, as many as it covers (inclusive dates).

    A monthly report covers whole months from the month of ``date_from`` up to ``date_to``,
    e.g. this month so far is compared with the same number of days before it.
    """
    start = filter.date_from.replace(day=1) if granularity == CostGranularity.MONTHLY else filter.date_from
    previous_to = start - timedelta(days=1)
    return previous_to - (filter.date_to - start), previous_to


class CostReportService:
    """Cost reports read from the synced cost tables; nothing here calls a provider."""

    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    @staticmethod
    def table_for(granularity: CostGranularity) -> tuple[CostTable, Any]:
        if granularity == CostGranularity.MONTHLY:
            return FinopsCostItemMonthly, FinopsCostItemMonthly.usage_month
        return FinopsCostItemDaily, FinopsCostItemDaily.usage_date

    @staticmethod
    def apply_filter[*Ts](statement: Select[*Ts], table: CostTable, period: Any, filter: CostFilter) -> Select[*Ts]:
        start = filter.date_from
        if table is FinopsCostItemMonthly:
            # monthly rows are dated on the first day of the month
            start = start.replace(day=1)
        statement = statement.where(period >= start, period <= filter.date_to)
        if filter.providers:
            statement = statement.where(table.provider.in_(filter.providers))
        if filter.cost_source_ids:
            statement = statement.where(table.cost_source_id.in_(filter.cost_source_ids))
        if filter.account_ids:
            statement = statement.where(table.account_id.in_(filter.account_ids))
        if filter.services:
            statement = statement.where(
                tuple_(table.provider, table.service).in_([(item.provider, item.service) for item in filter.services])
            )
        return statement

    @staticmethod
    def group_columns(table: CostTable, group_by: CostGroupBy) -> tuple[list[Any], Any]:
        """Columns to group by, and the expression labelling the group."""
        match group_by:
            case CostGroupBy.PROVIDER:
                return [table.provider], table.provider
            case CostGroupBy.COST_SOURCE:
                return [table.cost_source_id, table.provider, Integration.name], Integration.name
            case CostGroupBy.ACCOUNT:
                return [table.account_id, table.provider], func.max(table.account_name)
            case CostGroupBy.SERVICE:
                return [table.service, table.provider], table.service

    async def report(
        self,
        filter: CostFilter,
        group_by: CostGroupBy,
        granularity: CostGranularity,
        top_n: int | None = 10,
    ) -> CostReport:
        table, period = self.table_for(granularity)
        group_columns, label = self.group_columns(table, group_by)

        statement = select(
            *group_columns, label.label("label"), period.label("period"), func.sum(table.cost).label("amount")
        )
        if group_by == CostGroupBy.COST_SOURCE:
            statement = statement.join(FinopsCostSource, FinopsCostSource.id == table.cost_source_id).join(
                Integration, Integration.id == FinopsCostSource.integration_id
            )
        statement = self.apply_filter(statement, table, period, filter).group_by(*group_columns, period)
        result = await self.session.execute(statement)

        rows: list[GroupedCost] = []
        for row in result.all():
            key_parts = [str(value) for value in row[: len(group_columns)]]
            if group_by == CostGroupBy.COST_SOURCE:
                key_parts = key_parts[:1]
            # services and accounts of different providers may share a name
            provider = row.provider if "provider" in row._fields else None
            rows.append(
                GroupedCost(
                    key="/".join(key_parts),
                    label=str(row.label),
                    provider=provider,
                    period=row.period,
                    amount=row.amount or Decimal(0),
                )
            )

        periods = periods_between(filter.date_from, filter.date_to, granularity)
        series = build_series(rows, periods, top_n)
        previous_from, previous_to = previous_period(filter, granularity)
        return CostReport(
            granularity=granularity,
            group_by=group_by,
            periods=periods,
            currencies=await self.currencies(table, period, filter),
            total=sum(item.total for item in series),
            previous_total=await self.previous_total(filter, previous_from, previous_to),
            previous_from=previous_from,
            previous_to=previous_to,
            data_from=await self.data_from(filter),
            series=series,
        )

    async def currencies(self, table: CostTable, period: Any, filter: CostFilter) -> list[str]:
        statement = self.apply_filter(select(table.currency).distinct(), table, period, filter)
        result = await self.session.execute(statement)
        return sorted(result.scalars().all())

    async def data_from(self, filter: CostFilter) -> date | None:
        table, period = self.table_for(CostGranularity.DAILY)
        anywhere = filter.model_copy(update={"date_from": date(1970, 1, 1)})
        statement = self.apply_filter(select(func.min(period)), table, period, anywhere)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def previous_total(self, filter: CostFilter, previous_from: date, previous_to: date) -> float:
        previous = filter.model_copy(update={"date_from": previous_from, "date_to": previous_to})
        # read day by day, so the period has exactly the length of the report's
        table, period = self.table_for(CostGranularity.DAILY)
        statement = self.apply_filter(select(func.coalesce(func.sum(table.cost), 0)), table, period, previous)
        result = await self.session.execute(statement)
        return float(result.scalar_one() or 0)

    async def filter_options(self, date_from: date, date_to: date) -> CostFilterOptions:
        table = FinopsCostItemMonthly
        in_range = (table.usage_month >= date_from.replace(day=1), table.usage_month <= date_to)

        async def distinct(column: Any) -> list[str]:
            # case-insensitive, so "s3" does not sort after every capitalised name
            result = await self.session.execute(
                select(column).where(*in_range).group_by(column).order_by(func.lower(column), column)
            )
            return [str(value) for value in result.scalars().all()]

        services = await self.session.execute(
            select(table.provider, table.service)
            .where(*in_range)
            .group_by(table.provider, table.service)
            .order_by(func.lower(table.service), table.service, table.provider)
        )
        accounts = await self.session.execute(
            select(table.account_id, func.max(table.account_name), table.provider)
            .where(*in_range)
            .group_by(table.account_id, table.provider)
            .order_by(func.lower(func.max(table.account_name)), table.account_id)
        )
        sources = await self.session.execute(
            select(FinopsCostSource.id, Integration.name, FinopsCostSource.provider)
            .join(Integration, Integration.id == FinopsCostSource.integration_id)
            .order_by(func.lower(Integration.name), Integration.name)
        )
        return CostFilterOptions(
            providers=await distinct(table.provider),
            accounts=[
                CostAccountOption(id=account_id, name=name, provider=provider)
                for account_id, name, provider in accounts.all()
            ],
            services=[CostServiceRef(provider=provider, service=service) for provider, service in services.all()],
            cost_sources=[
                CostSourceOption(id=source_id, name=name, provider=provider)
                for source_id, name, provider in sources.all()
            ],
        )

    async def integration_summary(self, integration_id: UUID, today: date) -> IntegrationCostSummary | None:
        source_result = await self.session.execute(
            select(FinopsCostSource.id).where(FinopsCostSource.integration_id == integration_id)
        )
        source_id = source_result.scalar_one_or_none()
        if source_id is None:
            return None

        table = FinopsCostItemMonthly
        this_month = today.replace(day=1)
        first_month = add_months(this_month, -5)
        monthly_result = await self.session.execute(
            select(table.usage_month, func.sum(table.cost))
            .where(table.cost_source_id == source_id, table.usage_month >= first_month)
            .group_by(table.usage_month)
        )
        by_month = {month: float(amount or 0) for month, amount in monthly_result.all()}
        months = [add_months(first_month, i) for i in range(6)]

        services_result = await self.session.execute(
            select(table.service, func.sum(table.cost).label("amount"))
            .where(table.cost_source_id == source_id, table.usage_month == this_month)
            .group_by(table.service)
            .order_by(func.sum(table.cost).desc())
            .limit(5)
        )
        return IntegrationCostSummary(
            cost_source_id=source_id,
            month_to_date=by_month.get(this_month, 0.0),
            last_month=by_month.get(add_months(this_month, -1), 0.0),
            monthly=[CostPoint(period=month, amount=by_month.get(month, 0.0)) for month in months],
            top_services=[
                CostServiceTotal(service=service, amount=float(amount or 0))
                for service, amount in services_result.all()
            ],
        )
