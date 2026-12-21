import uuid
from datetime import date, datetime, timedelta
from enum import Enum
from typing import cast

import strawberry
from strawberry.scalars import JSON

from application.finops.annotations.schema import AnnotationResponse
from application.finops.budgets.schema import BudgetResponse
from application.finops.constants import ANNOTATION_ENTITY_NAME, BUDGET_ENTITY_NAME, ENTITY_NAME
from application.finops.cost_sources.schema import CostSourceResponse
from application.finops.reports.schema import (
    CostFilterOptions,
    CostGranularity,
    CostGroupBy,
    CostReport,
    CostSeries,
    IntegrationCostSummary,
)
from core.config import Settings
from graphql_api.modules.user.types import UserShortType


@strawberry.enum(name="CostGroupBy")
class CostGroupByEnum(Enum):
    PROVIDER = CostGroupBy.PROVIDER.value
    COST_SOURCE = CostGroupBy.COST_SOURCE.value
    ACCOUNT = CostGroupBy.ACCOUNT.value
    SERVICE = CostGroupBy.SERVICE.value


@strawberry.enum(name="CostGranularity")
class CostGranularityEnum(Enum):
    DAILY = CostGranularity.DAILY.value
    MONTHLY = CostGranularity.MONTHLY.value


@strawberry.type
class CostSourceIntegrationType:
    id: uuid.UUID
    name: str
    integration_provider: str


def next_sync_at(source: CostSourceResponse) -> datetime | None:
    """When the scheduler syncs the source again; None for a paused or a never synced source."""
    if not source.enabled or source.last_synced_at is None:
        return None
    return source.last_synced_at + timedelta(hours=Settings().FINOPS_SYNC_INTERVAL_HOURS)


@strawberry.type
class CostSourceType:
    id: uuid.UUID
    integration_id: uuid.UUID
    integration: CostSourceIntegrationType | None
    provider: str
    enabled: bool
    settings: JSON
    account_include: list[str]
    account_exclude: list[str]
    backfill_months: int | None
    sync_status: str
    last_synced_at: datetime | None
    next_sync_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    data_from: date | None
    data_to: date | None
    created_at: datetime | None
    updated_at: datetime | None

    @strawberry.field
    def entity_name(self) -> str:
        return ENTITY_NAME

    @classmethod
    def from_pydantic(cls, source: CostSourceResponse) -> "CostSourceType":
        integration = source.integration
        return cls(
            id=source.id,
            integration_id=source.integration_id,
            integration=CostSourceIntegrationType(
                id=integration.id, name=integration.name, integration_provider=integration.integration_provider
            )
            if integration
            else None,
            provider=source.provider,
            enabled=source.enabled,
            settings=cast(JSON, cast(object, source.settings)),
            account_include=source.account_include,
            account_exclude=source.account_exclude,
            backfill_months=source.backfill_months,
            sync_status=str(source.sync_status),
            last_synced_at=source.last_synced_at,
            next_sync_at=next_sync_at(source),
            last_success_at=source.last_success_at,
            last_error=source.last_error,
            data_from=source.data_from,
            data_to=source.data_to,
            created_at=source.created_at,
            updated_at=source.updated_at,
        )


@strawberry.type
class CostPointType:
    period: date
    amount: float


@strawberry.type
class CostSeriesType:
    key: str
    label: str
    provider: str | None
    total: float
    points: list[CostPointType]

    @classmethod
    def from_pydantic(cls, series: CostSeries) -> "CostSeriesType":
        return cls(
            key=series.key,
            label=series.label,
            provider=series.provider,
            total=series.total,
            points=[CostPointType(period=point.period, amount=point.amount) for point in series.points],
        )


@strawberry.type
class CostReportType:
    granularity: CostGranularityEnum
    group_by: CostGroupByEnum
    periods: list[date]
    currencies: list[str]
    total: float
    previous_total: float
    previous_from: date
    previous_to: date
    data_from: date | None
    series: list[CostSeriesType]

    @classmethod
    def from_pydantic(cls, report: CostReport) -> "CostReportType":
        return cls(
            granularity=CostGranularityEnum(report.granularity.value),
            group_by=CostGroupByEnum(report.group_by.value),
            periods=report.periods,
            currencies=report.currencies,
            total=report.total,
            previous_total=report.previous_total,
            previous_from=report.previous_from,
            previous_to=report.previous_to,
            data_from=report.data_from,
            series=[CostSeriesType.from_pydantic(series) for series in report.series],
        )


@strawberry.type
class CostAccountOptionType:
    id: str
    name: str
    provider: str


@strawberry.type
class CostSourceOptionType:
    id: uuid.UUID
    name: str
    provider: str


@strawberry.type
class CostServiceRefType:
    provider: str
    service: str


@strawberry.input
class CostServiceRefInput:
    provider: str
    service: str


@strawberry.type
class CostFilterOptionsType:
    providers: list[str]
    accounts: list[CostAccountOptionType]
    services: list[CostServiceRefType]
    cost_sources: list[CostSourceOptionType]

    @classmethod
    def from_pydantic(cls, options: CostFilterOptions) -> "CostFilterOptionsType":
        return cls(
            providers=options.providers,
            accounts=[CostAccountOptionType(id=a.id, name=a.name, provider=a.provider) for a in options.accounts],
            services=[CostServiceRefType(provider=s.provider, service=s.service) for s in options.services],
            cost_sources=[
                CostSourceOptionType(id=s.id, name=s.name, provider=s.provider) for s in options.cost_sources
            ],
        )


@strawberry.type
class CostServiceTotalType:
    service: str
    amount: float


@strawberry.type
class IntegrationCostSummaryType:
    cost_source_id: uuid.UUID
    month_to_date: float
    last_month: float
    monthly: list[CostPointType]
    top_services: list[CostServiceTotalType]

    @classmethod
    def from_pydantic(cls, summary: IntegrationCostSummary) -> "IntegrationCostSummaryType":
        return cls(
            cost_source_id=summary.cost_source_id,
            month_to_date=summary.month_to_date,
            last_month=summary.last_month,
            monthly=[CostPointType(period=point.period, amount=point.amount) for point in summary.monthly],
            top_services=[
                CostServiceTotalType(service=item.service, amount=item.amount) for item in summary.top_services
            ],
        )


@strawberry.input
class CostFilterInput:
    date_from: date
    date_to: date
    providers: list[str] | None = None
    cost_source_ids: list[uuid.UUID] | None = None
    account_ids: list[str] | None = None
    services: list[CostServiceRefInput] | None = None


@strawberry.input
class CostSourceCreateInput:
    integration_id: uuid.UUID
    enabled: bool = True
    settings: JSON | None = None
    account_include: list[str] | None = None
    account_exclude: list[str] | None = None
    backfill_months: int | None = None


@strawberry.input
class CostSourceUpdateInput:
    enabled: bool | None = strawberry.UNSET
    settings: JSON | None = strawberry.UNSET
    account_include: list[str] | None = strawberry.UNSET
    account_exclude: list[str] | None = strawberry.UNSET
    backfill_months: int | None = strawberry.UNSET


@strawberry.type
class BudgetMonthType:
    month: date
    actual: float
    budget: float


@strawberry.type
class BudgetAnalyticsType:
    year_to_date: float
    month_to_date: float
    projected_current_month: float
    monthly_run_rate: float
    projected_annual: float
    remaining: float
    utilization: float
    expected_utilization: float
    health: str
    monthly: list[BudgetMonthType]


@strawberry.type
class BudgetType:
    id: uuid.UUID
    name: str
    year: int
    scope_type: str
    scope_value: str
    amount: float
    currency: str
    analytics: BudgetAnalyticsType | None

    @strawberry.field
    def entity_name(self) -> str:
        return BUDGET_ENTITY_NAME

    @classmethod
    def from_pydantic(cls, budget: BudgetResponse) -> "BudgetType":
        analytics = budget.analytics
        return cls(
            id=budget.id,
            name=budget.name,
            year=budget.year,
            scope_type=str(budget.scope_type),
            scope_value=budget.scope_value,
            amount=float(budget.amount),
            currency=budget.currency,
            analytics=BudgetAnalyticsType(
                year_to_date=analytics.year_to_date,
                month_to_date=analytics.month_to_date,
                projected_current_month=analytics.projected_current_month,
                monthly_run_rate=analytics.monthly_run_rate,
                projected_annual=analytics.projected_annual,
                remaining=analytics.remaining,
                utilization=analytics.utilization,
                expected_utilization=analytics.expected_utilization,
                health=str(analytics.health),
                monthly=[BudgetMonthType(month=m.month, actual=m.actual, budget=m.budget) for m in analytics.monthly],
            )
            if analytics
            else None,
        )


@strawberry.input
class BudgetInput:
    name: str
    year: int
    amount: float
    scope_type: str = "all"
    scope_value: str = ""


@strawberry.type
class AnnotationType:
    id: uuid.UUID
    title: str
    description: str
    annotation_date: date
    creator: UserShortType | None
    created_at: datetime | None

    @strawberry.field
    def entity_name(self) -> str:
        return ANNOTATION_ENTITY_NAME

    @classmethod
    def from_pydantic(cls, annotation: AnnotationResponse) -> "AnnotationType":
        return cls(
            id=annotation.id,
            title=annotation.title,
            description=annotation.description,
            annotation_date=annotation.annotation_date,
            creator=UserShortType(id=annotation.created_by, identifier=annotation.created_by_identifier)
            if annotation.created_by
            else None,
            created_at=annotation.created_at,
        )


@strawberry.input
class AnnotationInput:
    title: str
    annotation_date: date
    description: str = ""
