import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.audit_logs.handler import AuditLogHandler
from core.constants.model import ModelActions
from core.errors import EntityExistsError, EntityNotFound
from core.users.model import UserDTO

from ..constants import BUDGET_ENTITY_NAME
from ..cost_items.model import FinopsCostItemMonthly
from ..cost_sources.model import FinopsCostSource
from .model import FinopsBudget
from .schema import (
    BudgetAnalytics,
    BudgetCreate,
    BudgetHealth,
    BudgetMonth,
    BudgetResponse,
    BudgetScope,
    BudgetUpdate,
)

# percentage points spent ahead of an even spread
WARNING_MARGIN = 10.0
CRITICAL_MARGIN = 20.0


def budget_analytics(amount: float, year: int, monthly_actuals: dict[date, float], today: date) -> BudgetAnalytics:
    """Spending of an annual budget so far and its projection to the end of the year.

    The current month is projected from its daily average; the remaining whole months
    from the average of the completed months (or the projected current month in January).
    """
    actual = [monthly_actuals.get(date(year, month, 1), 0.0) for month in range(1, 13)]
    year_to_date = sum(actual)

    if year < today.year:
        # a closed year: everything is final
        completed_months, month_to_date, projected_current, remaining_months = 12, 0.0, 0.0, 0
        elapsed_fraction = 1.0
    elif year > today.year:
        completed_months, month_to_date, projected_current, remaining_months = 0, 0.0, 0.0, 12
        elapsed_fraction = 0.0
    else:
        completed_months = today.month - 1
        days_in_month = calendar.monthrange(year, today.month)[1]
        month_to_date = actual[today.month - 1]
        projected_current = month_to_date / today.day * days_in_month
        remaining_months = 12 - today.month
        elapsed_fraction = (completed_months + today.day / days_in_month) / 12

    completed = sum(actual[:completed_months])
    if completed_months:
        run_rate = completed / completed_months
    else:
        run_rate = projected_current
    projected_annual = completed + projected_current + run_rate * remaining_months

    utilization = year_to_date / amount * 100 if amount else 0.0
    expected = elapsed_fraction * 100
    if utilization - expected > CRITICAL_MARGIN or (year < today.year and year_to_date > amount):
        health = BudgetHealth.CRITICAL
    elif utilization - expected > WARNING_MARGIN or projected_annual > amount:
        health = BudgetHealth.WARNING
    else:
        health = BudgetHealth.HEALTHY

    return BudgetAnalytics(
        year_to_date=round(year_to_date, 2),
        month_to_date=round(month_to_date, 2),
        projected_current_month=round(projected_current, 2),
        monthly_run_rate=round(run_rate, 2),
        projected_annual=round(projected_annual, 2),
        remaining=round(amount - year_to_date, 2),
        utilization=round(utilization, 1),
        expected_utilization=round(expected, 1),
        health=health,
        monthly=[
            BudgetMonth(month=date(year, month, 1), actual=round(actual[month - 1], 2), budget=round(amount / 12, 2))
            for month in range(1, 13)
        ],
    )


class BudgetService:
    def __init__(self, session: AsyncSession, audit_log_handler: AuditLogHandler):
        self.session: AsyncSession = session
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def monthly_actuals(self, budget: FinopsBudget) -> dict[date, float]:
        table = FinopsCostItemMonthly
        statement = (
            select(table.usage_month, func.sum(table.cost))
            .where(table.usage_month >= date(budget.year, 1, 1), table.usage_month < date(budget.year + 1, 1, 1))
            .group_by(table.usage_month)
        )
        if budget.scope_type == BudgetScope.PROVIDER:
            statement = statement.where(table.provider == budget.scope_value)
        elif budget.scope_type == BudgetScope.COST_SOURCE:
            statement = statement.where(table.cost_source_id == UUID(budget.scope_value))
        result = await self.session.execute(statement)
        return {month: float(amount or 0) for month, amount in result.all()}

    async def to_response(
        self, budget: FinopsBudget, today: date, monthly_actuals: dict[date, float] | None = None
    ) -> BudgetResponse:
        if monthly_actuals is None:
            monthly_actuals = await self.monthly_actuals(budget)
        response = BudgetResponse.model_validate(budget)
        response.analytics = budget_analytics(float(budget.amount), budget.year, monthly_actuals, today)
        return response

    async def years(self) -> list[int]:
        result = await self.session.execute(select(FinopsBudget.year).distinct().order_by(FinopsBudget.year.desc()))
        return list(result.scalars().all())

    async def list(self, year: int, today: date) -> list[BudgetResponse]:
        result = await self.session.execute(
            select(FinopsBudget).where(FinopsBudget.year == year).order_by(FinopsBudget.name)
        )
        budgets = list(result.scalars().all())
        if not budgets:
            return []

        # the year's costs per month, provider and cost source in one query, shared by every budget
        table = FinopsCostItemMonthly
        costs = await self.session.execute(
            select(table.usage_month, table.provider, table.cost_source_id, func.sum(table.cost))
            .where(table.usage_month >= date(year, 1, 1), table.usage_month < date(year + 1, 1, 1))
            .group_by(table.usage_month, table.provider, table.cost_source_id)
        )
        rows = [(month, provider, source_id, float(amount or 0)) for month, provider, source_id, amount in costs.all()]

        def actuals(budget: FinopsBudget) -> dict[date, float]:
            by_month: dict[date, float] = defaultdict(float)
            for month, provider, source_id, amount in rows:
                if budget.scope_type == BudgetScope.PROVIDER and provider != budget.scope_value:
                    continue
                if budget.scope_type == BudgetScope.COST_SOURCE and str(source_id) != budget.scope_value:
                    continue
                by_month[month] += amount
            return dict(by_month)

        return [await self.to_response(budget, today, actuals(budget)) for budget in budgets]

    async def _get(self, budget_id: UUID) -> FinopsBudget:
        budget = await self.session.get(FinopsBudget, budget_id)
        if budget is None:
            raise EntityNotFound("Budget not found")
        return budget

    async def _ensure_unique(self, body: BudgetCreate | BudgetUpdate, budget_id: UUID | None = None) -> None:
        statement = select(FinopsBudget.id).where(
            FinopsBudget.year == body.year,
            FinopsBudget.scope_type == body.scope_type,
            FinopsBudget.scope_value == body.scope_value,
        )
        existing = (await self.session.execute(statement)).scalar_one_or_none()
        if existing is not None and existing != budget_id:
            raise EntityExistsError(f"A {body.year} budget with this scope already exists")

    async def _cost_source_id(self, body: BudgetCreate | BudgetUpdate) -> UUID | None:
        if body.scope_type != BudgetScope.COST_SOURCE:
            return None
        cost_source_id = UUID(body.scope_value)
        if await self.session.get(FinopsCostSource, cost_source_id) is None:
            raise EntityNotFound("Cost source not found")
        return cost_source_id

    async def create(self, body: BudgetCreate, requester: UserDTO, today: date) -> BudgetResponse:
        await self._ensure_unique(body)
        budget = FinopsBudget(
            name=body.name,
            year=body.year,
            scope_type=body.scope_type,
            scope_value=body.scope_value,
            cost_source_id=await self._cost_source_id(body),
            amount=Decimal(body.amount),
            created_by=requester.id,
        )
        self.session.add(budget)
        await self.session.flush()
        await self.audit_log_handler.create_log(budget.id, requester.id, ModelActions.CREATE)
        await self.session.refresh(budget)
        return await self.to_response(budget, today)

    async def update(self, budget_id: UUID, body: BudgetUpdate, requester: UserDTO, today: date) -> BudgetResponse:
        budget = await self._get(budget_id)
        await self._ensure_unique(body, budget_id)
        for key, value in body.model_dump().items():
            setattr(budget, key, value)
        budget.cost_source_id = await self._cost_source_id(body)
        await self.session.flush()
        await self.audit_log_handler.create_log(budget.id, requester.id, ModelActions.UPDATE)
        await self.session.refresh(budget)
        return await self.to_response(budget, today)

    async def delete(self, budget_id: UUID, requester: UserDTO) -> None:
        budget = await self._get(budget_id)
        await self.audit_log_handler.create_log(budget.id, requester.id, ModelActions.DELETE)
        await self.session.delete(budget)
        await self.session.flush()


def get_budget_service(session: AsyncSession) -> BudgetService:
    return BudgetService(
        session=session, audit_log_handler=AuditLogHandler(session=session, entity_name=BUDGET_ENTITY_NAME)
    )
