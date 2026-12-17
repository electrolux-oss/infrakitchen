import json
import logging
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest

from core.errors import CannotProceed, CloudExecutionError

from application.finops.clients import azure as azure_module
from application.finops.clients import datadog as datadog_module
from application.finops.clients.azure import AzureCostClient, parse_usage_date, transform_query_rows
from application.finops.clients.datadog import DatadogCostClient, spread_monthly_costs
from application.finops.clients.gcp import GcpCostClient, build_query
from application.finops.clients.gcp import transform_query_rows as gcp_transform
from application.finops.clients.mongo_atlas import MongoAtlasCostClient, convert_service_name, parse_invoice_csv
from application.finops.cost_sources.schema import (
    AzureCostSettings,
    DatadogCostSettings,
    GcpCostSettings,
    MongoAtlasCostSettings,
)

LOGGER = logging.getLogger("test")
REAL_ASYNC_CLIENT = httpx.AsyncClient


def mock_transport(monkeypatch: pytest.MonkeyPatch, module: Any, handler) -> list[httpx.Request]:
    """Route the httpx clients the module creates to ``handler``; returns the sent requests."""
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    def client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return REAL_ASYNC_CLIENT(*args, transport=httpx.MockTransport(record), **kwargs)

    monkeypatch.setattr(module.httpx, "AsyncClient", client)
    return requests


def integration(provider: str) -> Any:
    return type("Integration", (), {"id": uuid4(), "configuration": None, "integration_provider": provider})()


class TestDatadog:
    ENTRIES = [
        {
            "attributes": {
                "org_name": "acme",
                "public_id": "abc123",
                "date": "2026-09-01T00:00:00Z",
                "charges": [
                    {"product_name": "infra_host", "charge_type": "committed", "cost": 300},
                    {"product_name": "infra_host", "charge_type": "total", "cost": 300},
                    {"product_name": "logs_ingested", "charge_type": "on_demand", "cost": 0},
                ],
            }
        },
        {
            "attributes": {
                "org_name": "acme",
                "public_id": "abc123",
                "date": "2026-11-01T00:00:00Z",
                "charges": [{"product_name": "apm_host", "charge_type": "on_demand", "cost": 20}],
            }
        },
    ]

    def test_spread_adds_up_to_the_monthly_cost(self):
        rows = spread_monthly_costs(self.ENTRIES, date(2026, 9, 1), date(2026, 12, 1), today=date(2026, 11, 2))
        september = [row for row in rows if row.usage_date.month == 9]
        assert len(september) == 30
        assert sum(row.cost for row in september) == Decimal(300)
        assert {row.service for row in september} == {"infra_host"}
        assert september[0].account_id == "abc123"

    def test_current_month_spread_over_elapsed_days(self):
        rows = spread_monthly_costs(self.ENTRIES, date(2026, 11, 1), date(2026, 11, 3), today=date(2026, 11, 2))
        assert [row.usage_date for row in rows] == [date(2026, 11, 1), date(2026, 11, 2)]
        assert sum(row.cost for row in rows) == Decimal(20)

    def test_window_limits_rows(self):
        rows = spread_monthly_costs(self.ENTRIES, date(2026, 9, 10), date(2026, 9, 12), today=date(2026, 11, 2))
        assert [row.usage_date for row in rows] == [date(2026, 9, 10), date(2026, 9, 11)]

    async def test_uses_historical_and_estimated_endpoints(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": []})

        requests = mock_transport(monkeypatch, datadog_module, handler)
        monkeypatch.setattr(datadog_module, "utc_today", lambda: date(2026, 11, 2))
        env = {"DD_HOST": "https://api.datadoghq.eu/", "DD_API_KEY": "k", "DD_APP_KEY": "a"}
        client = DatadogCostClient(integration("datadog"), DatadogCostSettings(view="sub-org"), env, LOGGER)

        _ = await client.fetch_rows(date(2026, 7, 1), date(2026, 8, 1))
        _ = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        assert requests[0].url.path == "/api/v2/usage/historical_cost"
        assert requests[0].url.params["start_month"] == "2026-07-01T00:00:00Z"
        assert requests[0].url.params["end_month"] == "2026-08-01T00:00:00Z"
        assert requests[0].url.params["view"] == "sub-org"
        assert requests[0].headers["DD-API-KEY"] == "k"
        # before the 16th the previous month is not final yet
        assert requests[1].url.path == "/api/v2/usage/estimated_cost"
        assert requests[1].url.params["start_month"] == "2026-10-01T00:00:00Z"
        assert requests[1].url.host == "api.datadoghq.eu"

    async def test_previous_month_is_historical_from_the_16th(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("historical_cost"):
                return httpx.Response(200, json={"data": self.ENTRIES})
            return httpx.Response(200, json={"data": []})

        requests = mock_transport(monkeypatch, datadog_module, handler)
        monkeypatch.setattr(datadog_module, "utc_today", lambda: date(2026, 12, 16))
        env = {"DD_API_KEY": "k", "DD_APP_KEY": "a"}
        client = DatadogCostClient(integration("datadog"), DatadogCostSettings(), env, LOGGER)

        rows = await client.fetch_rows(date(2026, 9, 1), date(2026, 12, 17))

        assert [request.url.path.rsplit("/", 1)[1] for request in requests] == ["historical_cost", "estimated_cost"]
        assert requests[0].url.params["end_month"] == "2026-12-01T00:00:00Z"
        assert requests[1].url.params["start_month"] == "2026-12-01T00:00:00Z"
        assert rows

    async def test_previous_month_falls_back_to_estimated(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": []})

        requests = mock_transport(monkeypatch, datadog_module, handler)
        monkeypatch.setattr(datadog_module, "utc_today", lambda: date(2026, 12, 16))
        env = {"DD_API_KEY": "k", "DD_APP_KEY": "a"}
        client = DatadogCostClient(integration("datadog"), DatadogCostSettings(), env, LOGGER)

        _ = await client.fetch_rows(date(2026, 11, 1), date(2026, 12, 17))

        assert [request.url.path.rsplit("/", 1)[1] for request in requests] == ["historical_cost", "estimated_cost"]
        assert requests[1].url.params["start_month"] == "2026-11-01T00:00:00Z"

    async def test_prepared_window_is_fetched_once(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": self.ENTRIES})

        requests = mock_transport(monkeypatch, datadog_module, handler)
        monkeypatch.setattr(datadog_module, "utc_today", lambda: date(2026, 11, 20))
        env = {"DD_API_KEY": "k", "DD_APP_KEY": "a"}
        client = DatadogCostClient(integration("datadog"), DatadogCostSettings(), env, LOGGER)

        await client.prepare(date(2026, 1, 1), date(2026, 11, 21))
        for month in (9, 10, 11):
            _ = await client.fetch_rows(date(2026, month, 1), date(2026, month + 1, 1))

        assert len(requests) == 2

    async def test_retries_when_rate_limited(self, monkeypatch: pytest.MonkeyPatch):
        calls: list[int] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(1)
            if len(calls) == 1:
                return httpx.Response(429, headers={"X-RateLimit-Reset": "3"})
            return httpx.Response(200, json={"data": self.ENTRIES})

        waits: list[float] = []

        async def fake_sleep(seconds: float):
            waits.append(seconds)

        _ = mock_transport(monkeypatch, datadog_module, handler)
        monkeypatch.setattr(datadog_module.asyncio, "sleep", fake_sleep)
        monkeypatch.setattr(datadog_module, "utc_today", lambda: date(2026, 11, 2))
        env = {"DD_API_KEY": "k", "DD_APP_KEY": "a"}
        client = DatadogCostClient(integration("datadog"), DatadogCostSettings(), env, LOGGER)

        rows = await client.fetch_rows(date(2026, 9, 1), date(2026, 10, 1))

        assert waits == [3]
        assert rows


ATLAS_CSV = """Invoice Number,abc
Organization ID,Organization Name
5f00,acme
\n\
Date,Organization ID,Project ID,Project,Cluster,SKU,Quantity,Amount
10/01/2026,5f00,p1,shop,cluster-0,ATLAS_AWS_INSTANCE_M10,24,"$1,234.50"
10/01/2026,5f00,p1,shop,,Credit,1,-100
10/02/2026,5f00,p2,search,cluster-1,ATLAS_AWS_DATA_TRANSFER,3,0.75
09/30/2026,5f00,p2,search,cluster-1,ATLAS_AWS_DATA_TRANSFER,3,9
"""


class TestMongoAtlas:
    def test_parse_invoice_csv(self):
        rows = parse_invoice_csv(ATLAS_CSV, date(2026, 10, 1), date(2026, 11, 1))
        assert [(row.account_id, row.account_name, row.usage_date, row.cost) for row in rows] == [
            ("p1", "shop", date(2026, 10, 1), Decimal("1234.50")),
            ("p2", "search", date(2026, 10, 2), Decimal("0.75")),
        ]
        assert rows[0].service == "AWS Instance M10"
        assert rows[0].raw_service == "ATLAS_AWS_INSTANCE_M10"

    def test_credits(self):
        rows = parse_invoice_csv(ATLAS_CSV, date(2026, 10, 1), date(2026, 11, 1), include_credits=True)
        assert Decimal(-100) in [row.cost for row in rows]

    def test_service_name(self):
        assert convert_service_name("ATLAS_AWS_INSTANCE_M10") == "AWS Instance M10"
        assert convert_service_name("Atlas AWS Instance M10") == "Atlas AWS Instance M10"

    async def test_fetch_rows(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/invoices"):
                return httpx.Response(200, json={"results": [{"id": "inv1"}]})
            assert request.headers["Accept"] == "application/vnd.atlas.2023-01-01+csv"
            return httpx.Response(200, text=ATLAS_CSV)

        from application.finops.clients import mongo_atlas as atlas_module

        requests = mock_transport(monkeypatch, atlas_module, handler)
        env = {"MONGODB_ATLAS_PUBLIC_KEY": "pub", "MONGODB_ATLAS_PRIVATE_KEY": "priv", "MONGODB_ATLAS_ORG_ID": "5f00"}
        client = MongoAtlasCostClient(integration("mongodb_atlas"), MongoAtlasCostSettings(), env, LOGGER)
        rows = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        assert len(rows) == 2
        assert requests[0].url.path == "/api/atlas/v2/orgs/5f00/invoices"
        assert requests[0].url.params["fromDate"] == "2026-10-01"
        assert requests[1].url.path == "/api/atlas/v2/orgs/5f00/invoices/inv1/csv"

    async def test_invoice_list_error(self, monkeypatch: pytest.MonkeyPatch):
        from application.finops.clients import mongo_atlas as atlas_module

        # not JSON: reported with its status, not as a decoding error
        _ = mock_transport(monkeypatch, atlas_module, lambda request: httpx.Response(502, text="<html>"))
        env = {"MONGODB_ATLAS_PUBLIC_KEY": "pub", "MONGODB_ATLAS_PRIVATE_KEY": "priv", "MONGODB_ATLAS_ORG_ID": "5f00"}
        client = MongoAtlasCostClient(integration("mongodb_atlas"), MongoAtlasCostSettings(), env, LOGGER)
        with pytest.raises(CloudExecutionError, match="502"):
            _ = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))


AZURE_PAGE_1 = {
    "properties": {
        "nextLink": "https://management.azure.com/next-page",
        "columns": [
            {"name": "totalCostUSD", "type": "Number"},
            {"name": "UsageDate", "type": "Number"},
            {"name": "ServiceName", "type": "String"},
            {"name": "Currency", "type": "String"},
        ],
        "rows": [[12.5, 20261001, "Azure App Service", "EUR"], [3, 20261002, "Virtual Machines", "EUR"]],
    }
}
AZURE_PAGE_2 = {
    "properties": {
        "nextLink": None,
        "columns": AZURE_PAGE_1["properties"]["columns"],
        "rows": [[1.25, 20261002, "Storage", "EUR"]],
    }
}


class TestAzure:
    def test_parse_usage_date(self):
        assert parse_usage_date(20261007) == date(2026, 10, 7)
        assert parse_usage_date("2026-10-01T00:00:00") == date(2026, 10, 1)
        assert parse_usage_date("bad") is None

    def test_transform(self):
        rows = transform_query_rows([AZURE_PAGE_1, AZURE_PAGE_2], "sub-1", "Production")
        assert [(row.service, row.cost, row.usage_date) for row in rows] == [
            ("App Service", Decimal("12.5"), date(2026, 10, 1)),
            ("Virtual Machines", Decimal(3), date(2026, 10, 2)),
            ("Storage", Decimal("1.25"), date(2026, 10, 2)),
        ]
        assert rows[0].raw_service == "Azure App Service"
        assert rows[0].currency == "USD"
        assert rows[0].account_name == "Production"

    async def test_paging_and_rate_limit(self, monkeypatch: pytest.MonkeyPatch):
        query_calls = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/query"):
                query_calls["count"] += 1
                if query_calls["count"] == 1:
                    return httpx.Response(
                        429, headers={"x-ms-ratelimit-microsoft.costmanagement-entity-retry-after": "7"}
                    )
                body = json.loads(request.content)
                assert body["timePeriod"] == {"from": "2026-10-01T00:00:00Z", "to": "2026-10-31T23:59:59Z"}
                return httpx.Response(200, json=AZURE_PAGE_1)
            if request.url.path == "/next-page":
                return httpx.Response(200, json=AZURE_PAGE_2)
            return httpx.Response(200, json={"displayName": "Production"})

        requests = mock_transport(monkeypatch, azure_module, handler)
        sleep = AsyncMock()
        monkeypatch.setattr(azure_module.asyncio, "sleep", sleep)
        env = {
            "AZURE_TENANT_ID": "t",
            "AZURE_CLIENT_ID": "c",
            "AZURE_CLIENT_SECRET": "s",
            "AZURE_SUBSCRIPTION_ID": "sub-1",
        }
        client = AzureCostClient(integration("azurerm"), AzureCostSettings(), env, LOGGER)
        with patch.object(azure_module.AzureClient, "get_azure_token", AsyncMock()):
            rows = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        assert len(rows) == 3
        assert rows[0].account_name == "Production"
        sleep.assert_awaited_once_with(7.0)
        assert [request.url.path for request in requests].count("/next-page") == 1

    async def test_token_and_names_are_fetched_once_per_sync(self, monkeypatch: pytest.MonkeyPatch):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "GET":
                return httpx.Response(200, json={"displayName": "Production"})
            return httpx.Response(200, json=AZURE_PAGE_2)

        requests = mock_transport(monkeypatch, azure_module, handler)
        env = {
            "AZURE_TENANT_ID": "t",
            "AZURE_CLIENT_ID": "c",
            "AZURE_CLIENT_SECRET": "s",
            "AZURE_SUBSCRIPTION_ID": "sub-1",
        }
        client = AzureCostClient(integration("azurerm"), AzureCostSettings(), env, LOGGER)
        token = AsyncMock()
        with patch.object(azure_module.AzureClient, "get_azure_token", token):
            _ = await client.fetch_rows(date(2026, 9, 1), date(2026, 10, 1))
            _ = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        token.assert_awaited_once()
        assert [request.method for request in requests].count("GET") == 1

    async def test_rate_limit_exhausted(self, monkeypatch: pytest.MonkeyPatch):
        _ = mock_transport(monkeypatch, azure_module, lambda request: httpx.Response(429))
        monkeypatch.setattr(azure_module.asyncio, "sleep", AsyncMock())
        client = AzureCostClient(integration("azurerm"), AzureCostSettings(), {}, LOGGER)
        async with httpx.AsyncClient() as http:
            with pytest.raises(CloudExecutionError, match="retries exhausted"):
                _ = await client.request(http, "POST", "https://management.azure.com/x")


class TestGcp:
    def test_build_query(self):
        query = build_query(GcpCostSettings(billing_project_id="bp", dataset_id="billing", table_id="export_v1"))
        assert "FROM `bp.billing.export_v1`" in query
        assert "@start" in query
        # costs in USD whatever the billing currency, older export partitions skipped
        assert "currency_conversion_rate" in query
        assert "export_time >= TIMESTAMP(@start)" in query
        with pytest.raises(CannotProceed):
            _ = build_query(GcpCostSettings())

    def test_transform(self):
        fields = [{"name": n} for n in ("project_id", "project_name", "service", "usage_date", "currency", "cost")]
        rows = gcp_transform(
            fields,
            [
                {
                    "f": [
                        {"v": "p-1"},
                        {"v": "Shop"},
                        {"v": "Compute Engine"},
                        {"v": "2026-10-01"},
                        {"v": "EUR"},
                        {"v": "10.5"},
                    ]
                },
                {"f": [{"v": ""}, {"v": ""}, {"v": "Support"}, {"v": "2026-10-01"}, {"v": "EUR"}, {"v": "3"}]},
            ],
        )
        assert [(row.account_id, row.account_name, row.cost, row.currency) for row in rows] == [
            ("p-1", "Shop", Decimal("10.5"), "EUR"),
            ("billing-account", "Billing account", Decimal(3), "EUR"),
        ]

    async def test_fetch_rows_polls_and_pages(self, monkeypatch: pytest.MonkeyPatch):
        from application.finops.clients import gcp as gcp_module

        fields = {
            "fields": [{"name": n} for n in ("project_id", "project_name", "service", "usage_date", "currency", "cost")]
        }
        row = {"f": [{"v": "p"}, {"v": "P"}, {"v": "BigQuery"}, {"v": "2026-10-03"}, {"v": "USD"}, {"v": "1"}]}
        responses = [
            {"jobComplete": False, "jobReference": {"jobId": "j1", "location": "EU"}},
            {"jobComplete": True, "schema": fields, "rows": [row], "pageToken": "t2"},
            {"jobComplete": True, "schema": fields, "rows": [row]},
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=responses.pop(0))

        requests = mock_transport(monkeypatch, gcp_module, handler)
        settings = GcpCostSettings(billing_project_id="bp", dataset_id="billing", table_id="export")
        client = GcpCostClient(integration("gcp"), settings, {}, LOGGER)
        monkeypatch.setattr(client, "access_token", AsyncMock(return_value="token"))

        rows = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        assert len(rows) == 2
        first = json.loads(requests[0].content)
        assert first["queryParameters"][0]["parameterValue"]["value"] == "2026-10-01"
        assert requests[0].headers["Authorization"] == "Bearer token"
        assert requests[1].url.path == "/bigquery/v2/projects/bp/queries/j1"
        assert requests[1].url.params["location"] == "EU"
        assert "pageToken" not in requests[1].url.params
        assert requests[2].url.params["pageToken"] == "t2"

    async def test_result_pages_are_not_counted_as_polls(self, monkeypatch: pytest.MonkeyPatch):
        from application.finops.clients import gcp as gcp_module

        fields = {"fields": [{"name": n} for n in ("project_id", "usage_date", "cost")]}
        row = {"f": [{"v": "p"}, {"v": "2026-10-03"}, {"v": "1"}]}
        responses = [
            {"jobComplete": True, "jobReference": {"jobId": "j1"}, "schema": fields, "rows": [row], "pageToken": "a"},
            {"jobComplete": True, "schema": fields, "rows": [row], "pageToken": "b"},
            {"jobComplete": True, "schema": fields, "rows": [row]},
        ]
        _ = mock_transport(monkeypatch, gcp_module, lambda request: httpx.Response(200, json=responses.pop(0)))
        monkeypatch.setattr(gcp_module, "MAX_POLLS", 1)
        settings = GcpCostSettings(billing_project_id="bp", dataset_id="billing", table_id="export")
        client = GcpCostClient(integration("gcp"), settings, {}, LOGGER)
        monkeypatch.setattr(client, "access_token", AsyncMock(return_value="token"))

        assert len(await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))) == 3
