import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..clients import SUPPORTED_PROVIDERS


class BudgetScope(StrEnum):
    ALL = "all"
    PROVIDER = "provider"
    COST_SOURCE = "cost_source"


class BudgetHealth(StrEnum):
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"


class BudgetBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    year: int = Field(..., ge=2000, le=2100)
    scope_type: BudgetScope = BudgetScope.ALL
    scope_value: str = ""
    amount: Decimal = Field(..., gt=0)

    @model_validator(mode="after")
    def validate_scope(self) -> "BudgetBase":
        match self.scope_type:
            case BudgetScope.ALL:
                self.scope_value = ""
            case BudgetScope.PROVIDER:
                if self.scope_value not in SUPPORTED_PROVIDERS:
                    raise ValueError(f"Unknown provider: {self.scope_value!r}")
            case BudgetScope.COST_SOURCE:
                _ = uuid.UUID(self.scope_value)
        return self


class BudgetCreate(BudgetBase):
    pass


class BudgetUpdate(BudgetBase):
    pass


class BudgetMonth(BaseModel):
    month: date
    actual: float
    budget: float


class BudgetAnalytics(BaseModel):
    year_to_date: float
    month_to_date: float
    projected_current_month: float
    monthly_run_rate: float
    projected_annual: float
    remaining: float
    # percent of the budget spent, and the percent expected by now when spending evenly
    utilization: float
    expected_utilization: float
    health: BudgetHealth
    monthly: list[BudgetMonth]


class BudgetResponse(BaseModel):
    id: uuid.UUID
    name: str
    year: int
    scope_type: BudgetScope
    scope_value: str
    amount: Decimal
    currency: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    analytics: BudgetAnalytics | None = None

    model_config = ConfigDict(from_attributes=True)
