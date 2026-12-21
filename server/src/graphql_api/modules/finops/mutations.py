import uuid
from typing import Any, cast

from datetime import UTC, date, datetime

import strawberry
from strawberry.types import Info

from application.finops.annotations.schema import AnnotationCreate, AnnotationUpdate
from application.finops.annotations.service import get_annotation_service
from application.finops.budgets.schema import BudgetCreate, BudgetUpdate
from application.finops.budgets.service import get_budget_service
from application.finops.cost_sources.dependencies import get_cost_source_service
from application.finops.cost_sources.schema import CostSourceCreate, CostSourceUpdate
from graphql_api.helpers import IsAuthenticated
from graphql_api.modules.finops.queries import check_finops_access
from graphql_api.modules.finops.types import (
    AnnotationInput,
    AnnotationType,
    BudgetInput,
    BudgetType,
    CostSourceCreateInput,
    CostSourceType,
    CostSourceUpdateInput,
)


def _set_fields(input: object) -> dict[str, Any]:
    return {key: value for key, value in vars(input).items() if value is not strawberry.UNSET}


@strawberry.type
class FinopsMutation:
    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_cost_source(self, info: Info, input: CostSourceCreateInput) -> CostSourceType:
        await check_finops_access(info, ["admin"])
        requester = info.context["request"].state.user
        service = get_cost_source_service(session=info.context["session"])
        body = CostSourceCreate(
            integration_id=input.integration_id,
            enabled=input.enabled,
            settings=cast(dict[str, Any], input.settings or {}),
            account_include=input.account_include or [],
            account_exclude=input.account_exclude or [],
            backfill_months=input.backfill_months,
        )
        return CostSourceType.from_pydantic(await service.create(body, requester=requester))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def update_cost_source(self, info: Info, id: uuid.UUID, input: CostSourceUpdateInput) -> CostSourceType:
        await check_finops_access(info, ["admin"])
        requester = info.context["request"].state.user
        service = get_cost_source_service(session=info.context["session"])
        body = CostSourceUpdate.model_validate(_set_fields(input))
        return CostSourceType.from_pydantic(await service.update(id, body, requester=requester))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_cost_source(self, info: Info, id: uuid.UUID) -> bool:
        await check_finops_access(info, ["admin"])
        requester = info.context["request"].state.user
        service = get_cost_source_service(session=info.context["session"])
        await service.delete(id, requester=requester)
        return True

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def sync_cost_source(
        self,
        info: Info,
        id: uuid.UUID,
        full: bool = False,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> CostSourceType:
        """Queue a cost sync; ``full`` refetches the whole history instead of the last two months.

        ``date_from`` and ``date_to`` sync the whole months between them instead.
        """
        await check_finops_access(info, ["admin"])
        requester = info.context["request"].state.user
        service = get_cost_source_service(session=info.context["session"])
        source = await service.request_sync(id, requester=requester, full=full, date_from=date_from, date_to=date_to)
        return CostSourceType.from_pydantic(source)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_budget(self, info: Info, input: BudgetInput) -> BudgetType:
        await check_finops_access(info, ["write"])
        requester = info.context["request"].state.user
        service = get_budget_service(info.context["session"])
        body = BudgetCreate.model_validate(vars(input))
        return BudgetType.from_pydantic(await service.create(body, requester, today=datetime.now(UTC).date()))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def update_budget(self, info: Info, id: uuid.UUID, input: BudgetInput) -> BudgetType:
        await check_finops_access(info, ["write"])
        requester = info.context["request"].state.user
        service = get_budget_service(info.context["session"])
        body = BudgetUpdate.model_validate(vars(input))
        return BudgetType.from_pydantic(await service.update(id, body, requester, today=datetime.now(UTC).date()))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_budget(self, info: Info, id: uuid.UUID) -> bool:
        await check_finops_access(info, ["write"])
        requester = info.context["request"].state.user
        service = get_budget_service(info.context["session"])
        await service.delete(id, requester)
        return True

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_cost_annotation(self, info: Info, input: AnnotationInput) -> AnnotationType:
        await check_finops_access(info, ["read"])
        requester = info.context["request"].state.user
        service = get_annotation_service(info.context["session"])
        body = AnnotationCreate.model_validate(vars(input))
        return AnnotationType.from_pydantic(await service.create(body, requester))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def update_cost_annotation(self, info: Info, id: uuid.UUID, input: AnnotationInput) -> AnnotationType:
        await check_finops_access(info, ["read"])
        requester = info.context["request"].state.user
        service = get_annotation_service(info.context["session"])
        body = AnnotationUpdate.model_validate(vars(input))
        return AnnotationType.from_pydantic(await service.update(id, body, requester))

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_cost_annotation(self, info: Info, id: uuid.UUID) -> bool:
        await check_finops_access(info, ["read"])
        requester = info.context["request"].state.user
        service = get_annotation_service(info.context["session"])
        await service.delete(id, requester)
        return True
