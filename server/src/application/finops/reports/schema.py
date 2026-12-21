import uuid
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

MAX_REPORT_DAYS = 3 * 366


class CostGroupBy(StrEnum):
    PROVIDER = "provider"
    COST_SOURCE = "cost_source"
    ACCOUNT = "account"
    SERVICE = "service"


class CostGranularity(StrEnum):
    DAILY = "daily"
    MONTHLY = "monthly"


class CostServiceRef(BaseModel):
    """A service of one provider; the same name can exist under several providers."""

    provider: str
    service: str


class CostFilter(BaseModel):
    # both dates are inclusive
    date_from: date
    date_to: date
    providers: list[str] = Field(default_factory=list)
    cost_source_ids: list[uuid.UUID] = Field(default_factory=list)
    account_ids: list[str] = Field(default_factory=list)
    services: list[CostServiceRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_range(self) -> "CostFilter":
        if self.date_to < self.date_from:
            raise ValueError("date_to must not be before date_from")
        if (self.date_to - self.date_from).days > MAX_REPORT_DAYS:
            raise ValueError("The report period must not be longer than 3 years")
        return self


class CostPoint(BaseModel):
    period: date
    amount: float


class CostSeries(BaseModel):
    key: str
    label: str
    total: float
    points: list[CostPoint]
    # set when the series is a single provider, e.g. grouped by provider or cost source
    provider: str | None = None


class CostReport(BaseModel):
    granularity: CostGranularity
    group_by: CostGroupBy
    periods: list[date]
    currencies: list[str]
    total: float
    # total of the days right before the report, as many as it covers
    previous_total: float
    previous_from: date
    previous_to: date
    # first day with cost data for the filters, whatever the dates; None without any
    data_from: date | None = None
    series: list[CostSeries]


class CostAccountOption(BaseModel):
    id: str
    name: str
    provider: str


class CostSourceOption(BaseModel):
    id: uuid.UUID
    name: str
    provider: str


class CostFilterOptions(BaseModel):
    providers: list[str]
    accounts: list[CostAccountOption]
    services: list[CostServiceRef]
    cost_sources: list[CostSourceOption]


class CostServiceTotal(BaseModel):
    service: str
    amount: float


class IntegrationCostSummary(BaseModel):
    cost_source_id: uuid.UUID
    month_to_date: float
    last_month: float
    # last six months, oldest first
    monthly: list[CostPoint]
    top_services: list[CostServiceTotal]
