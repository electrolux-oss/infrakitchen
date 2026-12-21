import uuid
from datetime import UTC, date, datetime
from typing import Any, cast

import strawberry
from strawberry.scalars import JSON
from strawberry.types import Info

from application.finops.annotations.service import get_annotation_service
from application.finops.budgets.service import get_budget_service
from application.finops.constants import PERMISSION_ENTITY
from application.finops.cost_sources.dependencies import get_cost_source_service
from application.finops.reports.schema import CostFilter, CostGranularity, CostGroupBy, CostServiceRef
from application.finops.reports.service import CostReportService
from core.config import InfrakitchenConfig
from core.errors import CannotProceed
from graphql_api.helpers import IsAuthenticated, check_api_permission, parse_range, parse_sort
from graphql_api.modules.finops.types import (
    AnnotationType,
    BudgetType,
    CostFilterInput,
    CostFilterOptionsType,
    CostGranularityEnum,
    CostGroupByEnum,
    CostReportType,
    CostSourceType,
    IntegrationCostSummaryType,
)

MAX_TOP_N = 50


async def check_finops_access(info: Info, policies: list[str]) -> None:
    if not InfrakitchenConfig().finops:
        raise CannotProceed("FinOps is disabled, enable it in the feature flags")
    await check_api_permission(info, PERMISSION_ENTITY, policies)


def to_cost_filter(filter: CostFilterInput) -> CostFilter:
    return CostFilter(
        date_from=filter.date_from,
        date_to=filter.date_to,
        providers=filter.providers or [],
        cost_source_ids=filter.cost_source_ids or [],
        account_ids=filter.account_ids or [],
        services=[CostServiceRef(provider=s.provider, service=s.service) for s in filter.services or []],
    )


@strawberry.type
class FinopsQuery:
    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_sources(
        self,
        info: Info,
        filter: JSON | None = None,
        sort: list[str] | None = None,
        range: list[int] | None = None,
    ) -> list[CostSourceType]:
        await check_finops_access(info, ["read"])
        service = get_cost_source_service(session=info.context["session"])
        sources = await service.get_all(
            filter=cast(dict[str, Any], cast(object, filter)) if filter else None,
            sort=parse_sort(sort),
            range=parse_range(range),
        )
        return [CostSourceType.from_pydantic(source) for source in sources]

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_sources_count(self, info: Info, filter: JSON | None = None) -> int:
        await check_finops_access(info, ["read"])
        service = get_cost_source_service(session=info.context["session"])
        return await service.count(filter=cast(dict[str, Any], cast(object, filter)) if filter else None)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_source(self, info: Info, id: uuid.UUID) -> CostSourceType | None:
        await check_finops_access(info, ["read"])
        service = get_cost_source_service(session=info.context["session"])
        source = await service.get_by_id(id)
        return CostSourceType.from_pydantic(source) if source else None

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_report(
        self,
        info: Info,
        filter: CostFilterInput,
        group_by: CostGroupByEnum,
        granularity: CostGranularityEnum,
        top_n: int | None = 10,
    ) -> CostReportType:
        await check_finops_access(info, ["read"])
        if top_n is not None and not 1 <= top_n <= MAX_TOP_N:
            raise ValueError(f"top_n must be between 1 and {MAX_TOP_N}")
        service = CostReportService(info.context["session"])
        report = await service.report(
            filter=to_cost_filter(filter),
            group_by=CostGroupBy(group_by.value),
            granularity=CostGranularity(granularity.value),
            top_n=top_n,
        )
        return CostReportType.from_pydantic(report)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_filter_options(self, info: Info, date_from: date, date_to: date) -> CostFilterOptionsType:
        await check_finops_access(info, ["read"])
        service = CostReportService(info.context["session"])
        return CostFilterOptionsType.from_pydantic(await service.filter_options(date_from, date_to))

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def integration_cost_summary(
        self, info: Info, integration_id: uuid.UUID
    ) -> IntegrationCostSummaryType | None:
        await check_finops_access(info, ["read"])
        service = CostReportService(info.context["session"])
        summary = await service.integration_summary(integration_id, today=datetime.now(UTC).date())
        return IntegrationCostSummaryType.from_pydantic(summary) if summary else None

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_budget_years(self, info: Info) -> list[int]:
        await check_finops_access(info, ["read"])
        return await get_budget_service(info.context["session"]).years()

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_budgets(self, info: Info, year: int) -> list[BudgetType]:
        await check_finops_access(info, ["read"])
        service = get_budget_service(info.context["session"])
        budgets = await service.list(year, today=datetime.now(UTC).date())
        return [BudgetType.from_pydantic(budget) for budget in budgets]

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def cost_annotations(
        self, info: Info, date_from: date | None = None, date_to: date | None = None
    ) -> list[AnnotationType]:
        await check_finops_access(info, ["read"])
        service = get_annotation_service(info.context["session"])
        return [AnnotationType.from_pydantic(item) for item in await service.list(date_from, date_to)]
