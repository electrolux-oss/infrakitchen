from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from application.finops.budgets.model import FinopsBudget
from application.finops.budgets.schema import BudgetCreate, BudgetHealth, BudgetScope
from application.finops.budgets.service import BudgetService, budget_analytics
from core.errors import EntityExistsError


def months(year: int, amounts: Sequence[float]) -> dict[date, float]:
    return {date(year, i + 1, 1): amount for i, amount in enumerate(amounts)}


class TestBudgetAnalytics:
    def test_mid_year_on_track(self):
        # 1000 a month, budget 12000, June 15th with half of June spent
        actuals = months(2026, [1000] * 5 + [500])
        result = budget_analytics(12000, 2026, actuals, today=date(2026, 6, 15))

        assert result.year_to_date == 5500
        assert result.month_to_date == 500
        assert result.projected_current_month == 1000
        assert result.monthly_run_rate == 1000
        # 5 completed + projected June + 6 remaining months, the current month counted once
        assert result.projected_annual == 12000
        assert result.remaining == 6500
        assert result.expected_utilization == pytest.approx(45.8, abs=0.1)
        assert result.health == BudgetHealth.HEALTHY
        assert len(result.monthly) == 12
        assert result.monthly[0].budget == 1000

    def test_overspending_is_critical(self):
        actuals = months(2026, [3000, 3000, 3000])
        result = budget_analytics(12000, 2026, actuals, today=date(2026, 3, 31))
        # 75% spent when 25% is expected
        assert result.utilization == 75
        assert result.health == BudgetHealth.CRITICAL

    def test_projection_over_budget_is_warning(self):
        actuals = months(2026, [1050] * 6)
        result = budget_analytics(12000, 2026, actuals, today=date(2026, 6, 30))
        assert result.projected_annual == 12600
        assert result.health == BudgetHealth.WARNING

    def test_january_uses_the_current_month(self):
        result = budget_analytics(12000, 2026, months(2026, [100]), today=date(2026, 1, 10))
        assert result.projected_current_month == 310
        assert result.monthly_run_rate == 310
        assert result.projected_annual == 310 * 12

    def test_december(self):
        actuals = months(2026, [1000] * 11 + [310])
        result = budget_analytics(12000, 2026, actuals, today=date(2026, 12, 31))
        assert result.projected_annual == 11310
        assert result.expected_utilization == 100

    def test_closed_year(self):
        result = budget_analytics(12000, 2025, months(2025, [1100] * 12), today=date(2026, 2, 1))
        assert result.projected_annual == 13200
        assert result.month_to_date == 0
        assert result.health == BudgetHealth.CRITICAL

    def test_future_year(self):
        result = budget_analytics(12000, 2027, {}, today=date(2026, 11, 2))
        assert result.year_to_date == 0
        assert result.health == BudgetHealth.HEALTHY


class TestBudgetSchema:
    def test_all_scope_clears_value(self):
        body = BudgetCreate(name="Total", year=2026, scope_type=BudgetScope.ALL, scope_value="aws", amount=Decimal(1))
        assert body.scope_value == ""

    def test_provider_scope(self):
        with pytest.raises(ValueError):
            _ = BudgetCreate(
                name="x", year=2026, scope_type=BudgetScope.PROVIDER, scope_value="github", amount=Decimal(1)
            )

    def test_cost_source_scope(self):
        with pytest.raises(ValueError):
            _ = BudgetCreate(
                name="x", year=2026, scope_type=BudgetScope.COST_SOURCE, scope_value="nope", amount=Decimal(1)
            )


class TestBudgetService:
    async def test_actuals_query_filters_scope(self):
        session = MagicMock()
        result = Mock()
        result.all.return_value = [(date(2026, 1, 1), 5)]
        session.execute = AsyncMock(return_value=result)
        source_id = uuid4()
        budget = FinopsBudget(name="b", year=2026, scope_type="cost_source", scope_value=str(source_id), amount=100)

        actuals = await BudgetService(session, Mock()).monthly_actuals(budget)

        assert actuals == {date(2026, 1, 1): 5.0}
        sql = str(session.execute.await_args.args[0].compile(dialect=postgresql.dialect()))
        assert "finops_cost_items_monthly.cost_source_id =" in sql

    async def test_duplicate_scope(self, mock_user_dto):
        session = MagicMock()
        result = Mock()
        result.scalar_one_or_none.return_value = uuid4()
        session.execute = AsyncMock(return_value=result)
        service = BudgetService(session, Mock(create_log=AsyncMock()))
        with pytest.raises(EntityExistsError):
            _ = await service.create(
                BudgetCreate(name="b", year=2026, amount=Decimal(1)), mock_user_dto, date(2026, 1, 1)
            )
