import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from ..constants import ENTITY_NAME, SyncStatus

BIGQUERY_ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")


class AwsCostSettings(BaseModel):
    # "account" reports only the integration's own account, "organization" every linked account
    # the credentials can see, use it for the management (payer) account
    scope: Literal["account", "organization"] = "account"
    # Cost Explorer record types left out. Everything else is kept, so the total matches the invoice
    # before credits: usage, tax, support, Savings Plan and reservation fees and covered usage, ...
    exclude_record_types: list[str] = Field(default_factory=lambda: ["Credit", "Refund"])


class AzureCostSettings(BaseModel):
    # empty uses the integration's subscription
    subscription_ids: list[str] = Field(default_factory=list)

    @field_validator("subscription_ids")
    @classmethod
    def validate_subscription_ids(cls, values: list[str]) -> list[str]:
        # inserted into the Cost Management URL path
        return [str(uuid.UUID(value.strip())) for value in values if value.strip()]


class GcpCostSettings(BaseModel):
    # BigQuery billing export, see https://cloud.google.com/billing/docs/how-to/export-data-bigquery
    billing_project_id: str = ""
    dataset_id: str = ""
    table_id: str = ""
    location: str = ""

    @field_validator("billing_project_id", "dataset_id", "table_id")
    @classmethod
    def validate_identifier(cls, value: str) -> str:
        # inserted into SQL as identifiers, so only plain names are allowed
        value = value.strip()
        if value and not BIGQUERY_ID_RE.match(value):
            raise ValueError(f"Invalid BigQuery identifier: {value!r}")
        return value


class DatadogCostSettings(BaseModel):
    view: Literal["summary", "sub-org"] = "summary"


class MongoAtlasCostSettings(BaseModel):
    include_credits: bool = False


def validate_patterns(patterns: list[str]) -> list[str]:
    cleaned = [pattern.strip() for pattern in patterns if pattern.strip()]
    for pattern in cleaned:
        try:
            _ = re.compile(pattern)
        except re.error as e:
            raise ValueError(f"Invalid regular expression {pattern!r}: {e}") from e
    return cleaned


class CostSourceCreate(BaseModel):
    integration_id: uuid.UUID
    enabled: bool = True
    settings: dict[str, Any] = Field(default_factory=dict)
    account_include: list[str] = Field(default_factory=list)
    account_exclude: list[str] = Field(default_factory=list)
    backfill_months: int | None = Field(default=None, ge=1, le=36)

    _validate_include = field_validator("account_include", "account_exclude")(validate_patterns)


class CostSourceUpdate(BaseModel):
    enabled: bool | None = None
    settings: dict[str, Any] | None = None
    account_include: list[str] | None = None
    account_exclude: list[str] | None = None
    backfill_months: int | None = Field(default=None, ge=1, le=36)

    @field_validator("account_include", "account_exclude")
    @classmethod
    def validate_lists(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else validate_patterns(value)


class IntegrationRef(BaseModel):
    id: uuid.UUID
    name: str
    integration_provider: str

    model_config = ConfigDict(from_attributes=True)


class CostSourceResponse(BaseModel):
    id: uuid.UUID
    integration_id: uuid.UUID
    integration: IntegrationRef | None = None
    provider: str
    enabled: bool
    settings: dict[str, Any] = Field(default_factory=dict)
    account_include: list[str] = Field(default_factory=list)
    account_exclude: list[str] = Field(default_factory=list)
    backfill_months: int | None = None
    sync_status: SyncStatus = SyncStatus.NEVER
    last_synced_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    data_from: date | None = None
    data_to: date | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return ENTITY_NAME
