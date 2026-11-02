"""FinOps demo data: every fixture cloud integration becomes a cost source with about a year
of generated daily costs, plus a few budgets for the current year.

The costs are generated, nothing is fetched from a provider. They are deterministic per
integration, so recreating the fixtures gives the same numbers.
"""

import logging
import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from application.finops.budgets.model import FinopsBudget
from application.finops.budgets.schema import BudgetScope
from application.finops.category_mapping import get_category_mapper
from application.finops.clients.aws import convert_service_name as aws_service_name
from application.finops.clients.azure import convert_service_name as azure_service_name
from application.finops.clients.datadog import PRODUCT_NAMES
from application.finops.clients.mongo_atlas import convert_service_name as atlas_service_name
from application.finops.clients import SUPPORTED_PROVIDERS, parse_settings
from application.finops.constants import SyncStatus
from application.finops.cost_items.crud import CostItemCRUD
from application.finops.cost_items.model import FinopsCostItemDaily as Daily
from application.finops.cost_items.schema import CostRow
from application.finops.cost_sources.crud import CostSourceCRUD
from application.finops.cost_sources.model import FinopsCostSource
from application.finops.sync.window import add_months, month_chunks
from application.integrations.model import Integration
from core.feature_flags.model import FeatureFlag
from core.users.model import UserDTO

logger = logging.getLogger(__name__)

HISTORY_MONTHS = 12
# cost multiplier per environment, taken from the integration name
ENV_SCALE = {"prod": 1.0, "staging": 0.45, "dev": 0.25}
# monthly cost growth, so the charts show a trend
MONTHLY_GROWTH = 0.025

# provider service name as the billing API reports it -> average daily cost in USD for prod
SERVICES: dict[str, dict[str, float]] = {
    "aws": {
        "Amazon Elastic Compute Cloud - Compute": 42.0,
        "Amazon Relational Database Service": 26.0,
        "Amazon Simple Storage Service": 8.5,
        "Amazon Elastic Container Service for Kubernetes": 7.2,
        "Amazon Virtual Private Cloud": 5.1,
        "Amazon CloudFront": 4.3,
        "AWS Lambda": 2.8,
        "Amazon DynamoDB": 3.4,
        "AmazonCloudWatch": 2.2,
        "AWS Key Management Service": 0.6,
    },
    "azurerm": {
        "Virtual Machines": 21.0,
        "SQL Database": 11.0,
        "Azure App Service": 8.0,
        "Storage": 6.0,
        "Bandwidth": 2.1,
        "Azure Monitor": 1.8,
    },
    "gcp": {
        "Compute Engine": 18.0,
        "Cloud SQL": 9.5,
        "BigQuery": 7.0,
        "Kubernetes Engine": 6.0,
        "Cloud Storage": 4.8,
        "Networking": 3.1,
    },
    "datadog": {
        "infra_host": 15.0,
        "apm_host": 10.0,
        "logs_ingested": 6.0,
        "logs_indexed_15day": 5.0,
        "timeseries": 3.0,
    },
    "mongodb_atlas": {
        "Atlas AWS Instance M30": 12.0,
        "Atlas Cloud Backup Storage": 2.0,
        "Atlas AWS Data Transfer (Same Region)": 0.9,
    },
}
# services that run less over the weekend
WEEKDAY_SERVICES = {"Amazon Elastic Compute Cloud - Compute", "AWS Lambda", "Virtual Machines", "Compute Engine"}


@dataclass(frozen=True)
class FixtureAccount:
    account_id: str
    account_name: str
    scale: float


def env_scale(name: str) -> float:
    lowered = name.lower()
    return next((scale for env, scale in ENV_SCALE.items() if env in lowered), 1.0)


def fixture_accounts(integration: Integration) -> list[FixtureAccount]:
    configuration: dict[str, Any] = integration.configuration or {}
    scale = env_scale(integration.name)
    match integration.integration_provider:
        case "aws":
            account = str(configuration.get("aws_account") or integration.name)
            return [FixtureAccount(account, integration.name, scale)]
        case "azurerm":
            subscription = str(configuration.get("subscription_id") or integration.name)
            return [FixtureAccount(subscription, integration.name, scale)]
        case "gcp":
            project = str(configuration.get("gcp_project_id") or integration.name)
            return [FixtureAccount(project, project, scale)]
        case "datadog":
            return [FixtureAccount("dd-org-main", "Main organization", scale)]
        case "mongodb_atlas":
            return [FixtureAccount("atlas-shop", "shop", 0.7), FixtureAccount("atlas-search", "search", 0.4)]
        case _:
            return []


def display_service(provider: str, service: str) -> str:
    match provider:
        case "aws":
            return aws_service_name(service)
        case "azurerm":
            return azure_service_name(service)
        case "datadog":
            return PRODUCT_NAMES.get(service, service)
        case "mongodb_atlas":
            return atlas_service_name(service)
        case _:
            return service


def generate_cost_rows(
    provider: str, accounts: list[FixtureAccount], start: date, end: date, seed: str, today: date
) -> list[CostRow]:
    """Daily costs with a growth trend, weekly pattern and noise, deterministic for a seed."""
    rng = random.Random(seed)
    mapper = get_category_mapper()
    first_month = add_months(today, -HISTORY_MONTHS)
    rows: list[CostRow] = []
    for account in accounts:
        for service, daily in SERVICES[provider].items():
            # every service and account gets its own level, so the breakdowns differ
            level = daily * account.scale * rng.uniform(0.7, 1.3)
            category = (
                "Observability"
                if provider == "datadog"
                else mapper.category_for_any(provider, service, display_service(provider, service))
            )
            day = start
            while day < end:
                months_in = (day.year - first_month.year) * 12 + day.month - first_month.month
                trend = (1 + MONTHLY_GROWTH) ** months_in
                weekly = 0.75 if service in WEEKDAY_SERVICES and day.weekday() >= 5 else 1.0
                # a mid-month bump, e.g. batch jobs
                seasonal = 1 + 0.08 * math.sin(day.day / 31 * 2 * math.pi)
                noise = rng.uniform(0.9, 1.1)
                cost = Decimal(str(round(level * trend * weekly * seasonal * noise, 6)))
                rows.append(
                    CostRow(
                        provider=provider,
                        account_id=account.account_id,
                        account_name=account.account_name,
                        service=display_service(provider, service),
                        usage_date=day,
                        cost=cost,
                        category=category,
                    )
                )
                day += timedelta(days=1)
    return rows


def fixture_settings(integration: Integration) -> dict[str, Any]:
    settings: dict[str, Any] = {}
    if integration.integration_provider == "gcp":
        settings = {"billing_project_id": "billing-admin", "dataset_id": "billing_export", "table_id": "gcp_billing"}
    return parse_settings(integration.integration_provider, settings).model_dump()


async def enable_finops_flag(session: AsyncSession) -> None:
    """Turn FinOps on; the app keeps the value of flags that already exist."""
    flag = (await session.execute(select(FeatureFlag).where(FeatureFlag.name == "FinOps"))).scalar_one_or_none()
    if flag is None:
        session.add(FeatureFlag(name="FinOps", config_name="finops", enabled=True))
    else:
        flag.enabled = True


async def insert_cost_sources(
    session: AsyncSession, user: UserDTO, today: date | None = None
) -> list[FinopsCostSource]:
    """A cost source with generated costs for every cloud integration that supports cost sync."""
    today = today or datetime.now(UTC).date()
    start = add_months(today, -HISTORY_MONTHS)
    end = today + timedelta(days=1)
    source_crud = CostSourceCRUD(session)
    cost_items = CostItemCRUD(session)

    integrations = (
        await session.execute(
            select(Integration)
            .where(Integration.integration_type == "cloud", Integration.integration_provider.in_(SUPPORTED_PROVIDERS))
            .order_by(Integration.name)
        )
    ).scalars()

    sources: list[FinopsCostSource] = []
    for integration in list(integrations.unique().all()):
        if await source_crud.get_by_integration_id(integration.id) is not None:
            continue
        now = datetime.now(UTC)
        source = await source_crud.create(
            {
                "integration_id": integration.id,
                "provider": integration.integration_provider,
                "enabled": True,
                "settings": fixture_settings(integration),
                "account_include": [],
                "account_exclude": [],
                "sync_status": SyncStatus.OK,
                "last_synced_at": now,
                "last_success_at": now,
                "data_from": start,
                "data_to": today,
                "created_by": user.id,
            }
        )
        rows = generate_cost_rows(
            integration.integration_provider,
            fixture_accounts(integration),
            start,
            end,
            seed=integration.name,
            today=today,
        )
        for chunk_start, chunk_end in month_chunks(start, end):
            _ = await cost_items.replace_window(source.id, chunk_start, chunk_end, rows)
        sources.append(source)
        logger.info(f"Created cost source for {integration.name} with {len(rows)} cost rows")

    await enable_finops_flag(session)
    await session.commit()
    return sources


async def insert_budgets(session: AsyncSession, user: UserDTO, today: date | None = None) -> None:
    """Budgets for the current year: one on track, one at risk and one over budget pace."""
    today = today or datetime.now(UTC).date()
    year = today.year
    sources = list((await session.execute(select(FinopsCostSource))).unique().scalars().all())
    datadog = next((source for source in sources if source.provider == "datadog"), None)

    budgets = [
        ("Cloud total", BudgetScope.ALL, "", 1.25),
        ("AWS", BudgetScope.PROVIDER, "aws", 0.98),
    ]
    if datadog is not None:
        budgets.append(("Observability", BudgetScope.COST_SOURCE, str(datadog.id), 0.75))

    for name, scope_type, scope_value, factor in budgets:
        exists = (
            await session.execute(
                select(FinopsBudget.id).where(
                    FinopsBudget.year == year,
                    FinopsBudget.scope_type == scope_type,
                    FinopsBudget.scope_value == scope_value,
                )
            )
        ).scalar_one_or_none()
        if exists is not None:
            continue
        # the amount is relative to what the generated costs project for the year
        session.add(
            FinopsBudget(
                name=name,
                year=year,
                scope_type=scope_type,
                scope_value=scope_value,
                cost_source_id=UUID(scope_value) if scope_type == BudgetScope.COST_SOURCE else None,
                amount=Decimal(round(await projected_year_cost(session, scope_type, scope_value, today) * factor, -2)),
                created_by=user.id,
            )
        )
    await session.commit()


async def projected_year_cost(session: AsyncSession, scope_type: str, scope_value: str, today: date) -> float:
    """Cost of the last 12 months for the budget's scope, an estimate of the cost for a year."""
    statement = select(func.coalesce(func.sum(Daily.cost), 0)).where(
        Daily.usage_date >= today - timedelta(days=365), Daily.usage_date <= today
    )
    if scope_type == BudgetScope.PROVIDER:
        statement = statement.where(Daily.provider == scope_value)
    elif scope_type == BudgetScope.COST_SOURCE:
        statement = statement.where(Daily.cost_source_id == UUID(scope_value))
    return max(float((await session.execute(statement)).scalar_one()), 100.0)


async def insert_finops(session: AsyncSession, user: UserDTO) -> None:
    _ = await insert_cost_sources(session, user)
    await insert_budgets(session, user)
