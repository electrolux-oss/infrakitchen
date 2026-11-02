"""Azure costs from the Cost Management query API, ported from InfraWallet's AzureClient.

Cost Management is rate limited per subscription; a 429 response is retried after the delay
it asks for.
"""

import asyncio
import time
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, override

import httpx
from pydantic import BaseModel

from application.providers.azurerm.azure_client import AzureClient
from core.errors import CloudExecutionError

from ..cost_items.schema import CostRow
from ..cost_sources.schema import AzureCostSettings
from .base import CostClient

MANAGEMENT_URL = "https://management.azure.com"
API_VERSION = "2023-11-01"
MAX_RETRIES = 5
DEFAULT_RETRY_SECONDS = 60
# access tokens last about an hour
TOKEN_REUSE_SECONDS = 30 * 60
RETRY_AFTER_HEADERS = (
    "x-ms-ratelimit-microsoft.costmanagement-entity-retry-after",
    "x-ms-ratelimit-microsoft.costmanagement-tenant-retry-after",
    "x-ms-ratelimit-microsoft.costmanagement-qpu-retry-after",
    "retry-after",
)


def convert_service_name(service: str) -> str:
    return service.removeprefix("Azure").strip() or service


def retry_delay(response: httpx.Response) -> float:
    for header in RETRY_AFTER_HEADERS:
        value = response.headers.get(header)
        if value:
            try:
                return float(value)
            except ValueError:
                continue
    return DEFAULT_RETRY_SECONDS


def parse_usage_date(value: Any) -> date | None:
    """UsageDate is a number like 20261007, BillingMonth an ISO date-time."""
    text = str(value)
    try:
        if text.isdigit() and len(text) == 8:
            return date(int(text[:4]), int(text[4:6]), int(text[6:]))
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def transform_query_rows(pages: list[dict[str, Any]], subscription_id: str, subscription_name: str) -> list[CostRow]:
    rows: list[CostRow] = []
    for page in pages:
        properties = page.get("properties") or {}
        columns = [str(column.get("name", "")) for column in properties.get("columns") or []]
        index = {name.lower(): i for i, name in enumerate(columns)}
        cost_index = next((i for name, i in index.items() if name in ("totalcostusd", "costusd", "cost")), None)
        date_index = index.get("usagedate", index.get("billingmonth"))
        service_index = index.get("servicename")
        if cost_index is None or date_index is None or service_index is None:
            continue
        for record in properties.get("rows") or []:
            usage_date = parse_usage_date(record[date_index])
            if usage_date is None:
                continue
            try:
                cost = Decimal(str(record[cost_index]))
            except InvalidOperation:
                continue
            service = str(record[service_index] or "Unknown")
            rows.append(
                CostRow(
                    provider="azurerm",
                    account_id=subscription_id,
                    account_name=subscription_name,
                    service=convert_service_name(service),
                    usage_date=usage_date,
                    # the query sums CostUSD, whatever the billing currency is
                    cost=cost,
                    raw_service=service,
                )
            )
    return rows


class AzureCostClient(CostClient[AzureCostSettings]):
    provider: ClassVar[str] = "azurerm"
    settings_model: ClassVar[type[BaseModel]] = AzureCostSettings
    # Cost Management keeps about 12 months of actual costs per query
    default_backfill_months: ClassVar[int] = 11

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        # a sync calls fetch_rows once per month: the token and the names are kept between the calls
        self._client: AzureClient | None = None
        self._token_at: float = 0.0
        self._subscription_names: dict[str, str] = {}

    async def azure_client(self) -> AzureClient:
        if self._client is None or time.monotonic() - self._token_at > TOKEN_REUSE_SECONDS:
            client = AzureClient(self.env)
            await client.get_azure_token()
            self._client, self._token_at = client, time.monotonic()
        return self._client

    def subscription_ids(self, client: AzureClient) -> list[str]:
        return self.settings.subscription_ids or [str(client.subscription_id)]

    async def request(self, http: httpx.AsyncClient, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        for attempt in range(MAX_RETRIES + 1):
            response = await http.request(method, url, **kwargs)
            if response.status_code != 429:
                AzureClient._error_handling(response)  # pyright: ignore[reportPrivateUsage]
                return response.json()
            if attempt == MAX_RETRIES:
                break
            delay = retry_delay(response)
            self.logger.warning(f"Azure Cost Management rate limit, retrying in {delay:.0f}s")
            await asyncio.sleep(delay)
        raise CloudExecutionError("Azure Cost Management rate limit, retries exhausted")

    async def subscription_name(self, http: httpx.AsyncClient, subscription_id: str) -> str:
        if subscription_id in self._subscription_names:
            return self._subscription_names[subscription_id]
        try:
            subscription = await self.request(
                http, "GET", f"{MANAGEMENT_URL}/subscriptions/{subscription_id}", params={"api-version": "2022-12-01"}
            )
            name = str(subscription.get("displayName") or subscription_id)
        except Exception as e:
            self.logger.warning(f"Cannot read the name of subscription {subscription_id}: {e}")
            name = subscription_id
        self._subscription_names[subscription_id] = name
        return name

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        client = await self.azure_client()
        body = {
            "type": "ActualCost",
            "timeframe": "Custom",
            "timePeriod": {
                "from": f"{start.isoformat()}T00:00:00Z",
                # inclusive end
                "to": f"{(end - timedelta(days=1)).isoformat()}T23:59:59Z",
            },
            "dataset": {
                "granularity": "Daily",
                "aggregation": {"totalCostUSD": {"name": "CostUSD", "function": "Sum"}},
                "grouping": [{"type": "Dimension", "name": "ServiceName"}],
            },
        }

        rows: list[CostRow] = []
        async with httpx.AsyncClient(headers=client.headers, timeout=120) as http:
            for subscription_id in self.subscription_ids(client):
                name = await self.subscription_name(http, subscription_id)
                url: str | None = (
                    f"{MANAGEMENT_URL}/subscriptions/{subscription_id}/providers/Microsoft.CostManagement/query"
                    f"?api-version={API_VERSION}"
                )
                pages: list[dict[str, Any]] = []
                while url:
                    page = await self.request(http, "POST", url, json=body)
                    pages.append(page)
                    url = (page.get("properties") or {}).get("nextLink")
                rows += transform_query_rows(pages, subscription_id, name)
                self.logger.info(f"Fetched {len(pages)} cost page(s) for subscription {name}")
        return rows
