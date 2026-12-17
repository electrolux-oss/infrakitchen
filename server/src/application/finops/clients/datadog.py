"""Datadog costs from the Usage Metering API, ported from InfraWallet's DatadogClient.

Datadog reports costs per month only: historical costs for closed months, estimated (month to date)
costs for the current month and for the previous one until it is final. Monthly costs are spread evenly over the days,
for the current month over the days elapsed so far.
"""

import asyncio
import calendar
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, override

import httpx
from pydantic import BaseModel

from application.providers.datadog.datadog_client import DatadogClient

from ..cost_items.schema import CostRow
from ..cost_sources.schema import DatadogCostSettings
from ..sync.window import add_months
from .base import CostClient


RATE_LIMIT_RETRIES = 3
MAX_RATE_LIMIT_WAIT = 60


def rate_limit_wait(response: httpx.Response) -> int:
    # seconds until the rate limit period resets
    value = response.headers.get("X-RateLimit-Reset") or response.headers.get("Retry-After") or ""
    return int(value) if value.isdigit() else 10


def utc_today() -> date:
    return datetime.now(UTC).date()


def month_of(entry: dict[str, Any]) -> date | None:
    value = (entry.get("attributes") or {}).get("date")
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().replace(day=1)


def spread_monthly_costs(cost_by_org: list[dict[str, Any]], start: date, end: date, today: date) -> list[CostRow]:
    """Daily rows from Datadog cost-by-org entries, each monthly charge spread evenly over its days."""
    rows: list[CostRow] = []
    for entry in cost_by_org:
        attributes = entry.get("attributes") or {}
        month = month_of(entry)
        if month is None:
            continue
        current_month = month == today.replace(day=1)
        days = today.day if current_month else calendar.monthrange(month.year, month.month)[1]
        org_id = str(attributes.get("public_id") or attributes.get("org_name") or "datadog")
        org_name = str(attributes.get("org_name") or org_id)

        for charge in attributes.get("charges") or []:
            if charge.get("charge_type") == "total":
                continue
            try:
                cost = Decimal(str(charge.get("cost") or 0))
            except InvalidOperation:
                continue
            if cost == 0:
                continue
            product = str(charge.get("product_name") or "unknown")
            daily = cost / days
            for offset in range(days):
                usage_date = month + timedelta(days=offset)
                if start <= usage_date < end:
                    rows.append(
                        CostRow(
                            provider="datadog",
                            account_id=org_id,
                            account_name=org_name,
                            service=product,
                            usage_date=usage_date,
                            cost=daily,
                            raw_service=product,
                        )
                    )
    return rows


class DatadogCostClient(CostClient[DatadogCostSettings]):
    provider: ClassVar[str] = "datadog"
    settings_model: ClassVar[type[BaseModel]] = DatadogCostSettings
    default_backfill_months: ClassVar[int] = 12

    prepared: list[dict[str, Any]] | None = None

    async def get_costs(self, endpoint: str, first_month: date, last_month: date) -> list[dict[str, Any]]:
        client = DatadogClient(self.env)
        base_url = (client.base_url or "https://api.datadoghq.com").rstrip("/")
        params = {
            "start_month": f"{first_month.isoformat()}T00:00:00Z",
            # the API returns the months before end_month
            "end_month": f"{add_months(last_month, 1).isoformat()}T00:00:00Z",
            "view": self.settings.view,
        }
        async with httpx.AsyncClient(headers=client.headers, timeout=60) as http:
            response = await http.get(f"{base_url}/api/v2/usage/{endpoint}", params=params)
            for _ in range(RATE_LIMIT_RETRIES):
                if response.status_code != 429:
                    break
                wait = min(rate_limit_wait(response), MAX_RATE_LIMIT_WAIT)
                self.logger.warning(f"Datadog rate limit reached, retrying in {wait} seconds")
                await asyncio.sleep(wait)
                response = await http.get(f"{base_url}/api/v2/usage/{endpoint}", params=params)
        DatadogClient._error_handling(response)  # pyright: ignore[reportPrivateUsage]
        return list(response.json().get("data") or [])

    async def load_entries(self, first_month: date, last_month: date) -> list[dict[str, Any]]:
        today = utc_today()
        current_month = today.replace(day=1)
        previous_month = add_months(current_month, -1)
        # a closed month is final in historical_cost from the 16th of the following month
        final_until = previous_month if today.day >= 16 else add_months(current_month, -2)

        entries: list[dict[str, Any]] = []
        if first_month <= min(last_month, final_until):
            entries += await self.get_costs("historical_cost", first_month, min(last_month, final_until))
        # estimated_cost only covers the previous and the current month
        fetched_months = {month_of(entry) for entry in entries}
        estimated_first = max(first_month, previous_month)
        if previous_month in fetched_months:
            estimated_first = current_month
        if estimated_first <= last_month:
            entries += await self.get_costs("estimated_cost", estimated_first, last_month)
        return entries

    @override
    async def prepare(self, start: date, end: date) -> None:
        self.prepared = await self.load_entries(start.replace(day=1), (end - timedelta(days=1)).replace(day=1))

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        entries = self.prepared
        if entries is None:
            entries = await self.load_entries(start.replace(day=1), (end - timedelta(days=1)).replace(day=1))
        self.logger.info(f"Datadog cost entries for {start} - {end}: {len(entries)}")
        return spread_monthly_costs(entries, start, end, utc_today())
