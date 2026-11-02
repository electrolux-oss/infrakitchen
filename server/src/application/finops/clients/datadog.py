"""Datadog costs from the Usage Metering API, ported from InfraWallet's DatadogClient.

Datadog reports costs per month only: historical costs for closed months older than two months,
estimated (month to date) costs for the recent ones. Monthly costs are spread evenly over the days,
for the current month over the days elapsed so far.
"""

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

CATEGORY = "Observability"

PRODUCT_NAMES = {
    "apm_host": "APM Hosts",
    "apm_host_enterprise": "APM Enterprise Hosts",
    "application_vulnerability_management_oss_host": "Application Security - SCA Host",
    "application_security_host": "ASM - Threat Management Hosts",
    "audit_trail": "Audit Trail",
    "bits_ai_investigations": "Bits AI SRE Investigations",
    "ci_pipeline": "CI Visibility Committers",
    "ci_pipeline_indexed_spans": "CI Visibility Spans",
    "cloud_cost_management": "Cloud Cost Hosts",
    "cspm_container": "Cloud Security Management Containers Pro",
    "cspm_host": "Cloud Security Management Hosts Pro",
    "csm_container_pro": "Cloud Security Management Pro Containers",
    "csm_host_pro": "Cloud Security Management Pro Hosts",
    "cws_container": "Workload Protection Containers",
    "cws_host": "Workload Protection Hosts",
    "infra_container": "Containers",
    "infra_container_excl_agent": "Containers",
    "timeseries": "Custom Metrics",
    "error_tracking": "Error Tracking",
    "error_tracking_tiered": "Error Tracking Events",
    "incident_management": "Incident Management",
    "incident_management_seats": "Incident Management",
    "llm_observability_min_spend": "LLM Spans",
    "logs_indexed_15day": "Indexed Logs (15 Day Retention)",
    "logs_indexed_180day": "Indexed Logs (180 Day Retention)",
    "logs_indexed_1day": "Indexed Logs (1 Day Retention)",
    "logs_indexed_30day": "Indexed Logs (30 Day Retention)",
    "logs_indexed_360day": "Indexed Logs (360 Day Retention)",
    "logs_indexed_3day": "Indexed Logs (3 Day Retention)",
    "logs_indexed_45day": "Indexed Logs (45 Day Retention)",
    "logs_indexed_60day": "Indexed Logs (60 Day Retention)",
    "logs_indexed_7day": "Indexed Logs (7 Day Retention)",
    "logs_indexed_90day": "Indexed Logs (90 Day Retention)",
    "apm_trace_search": "Indexed Spans",
    "infra_host": "Infra Hosts",
    "logs_ingested": "Ingested Logs",
    "ingested_spans": "Ingested Spans",
    "iot": "IoT Devices",
    "npm_host": "Network Hosts",
    "prof_container": "Profiled Containers",
    "prof_host": "Profiled Hosts",
    "rum_lite": "RUM Sessions",
    "rum_replay": "RUM with Session Replay Sessions",
    "siem_indexed": "Security Analyzed and Indexed Logs",
    "sensitive_data_scanner": "Sensitive Data Scanner",
    "serverless_apps": "Serverless App Instances",
    "serverless_apps_apm": "Serverless Apps APM",
    "serverless_apm": "Serverless Traced Invocations",
    "serverless_infra": "Serverless Workload Functions",
    "siem": "SIEM - Analyzed Logs",
    "synthetics_api_tests": "Synthetics API Test Runs",
    "synthetics_browser_checks": "Synthetics Browser Test Runs",
    "synthetics_mobile_app_testing": "Synthetics Mobile App Test Runs",
    "ci_testing": "Test Visibility Committers",
    "ci_test_indexed_spans": "Test Visibility Spans",
}


def utc_today() -> date:
    return datetime.now(UTC).date()


def spread_monthly_costs(cost_by_org: list[dict[str, Any]], start: date, end: date, today: date) -> list[CostRow]:
    """Daily rows from Datadog cost-by-org entries, each monthly charge spread evenly over its days."""
    rows: list[CostRow] = []
    for entry in cost_by_org:
        attributes = entry.get("attributes") or {}
        month_value = attributes.get("date")
        if not month_value:
            continue
        month = datetime.fromisoformat(str(month_value).replace("Z", "+00:00")).date().replace(day=1)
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
                            service=PRODUCT_NAMES.get(product, product),
                            usage_date=usage_date,
                            cost=daily,
                            category=CATEGORY,
                            raw_service=product,
                        )
                    )
    return rows


class DatadogCostClient(CostClient[DatadogCostSettings]):
    provider: ClassVar[str] = "datadog"
    settings_model: ClassVar[type[BaseModel]] = DatadogCostSettings
    default_backfill_months: ClassVar[int] = 12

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
        DatadogClient._error_handling(response)  # pyright: ignore[reportPrivateUsage]
        return list(response.json().get("data") or [])

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        today = utc_today()
        first_month = start.replace(day=1)
        last_month = (end - timedelta(days=1)).replace(day=1)
        # closed months older than this have final costs
        historical_cutoff = add_months(today, -2)

        entries: list[dict[str, Any]] = []
        if first_month < historical_cutoff:
            historical_last = min(last_month, add_months(historical_cutoff, -1))
            entries += await self.get_costs("historical_cost", first_month, historical_last)
        if last_month >= historical_cutoff:
            entries += await self.get_costs("estimated_cost", max(first_month, historical_cutoff), last_month)
        self.logger.info(f"Fetched {len(entries)} Datadog cost entries for {start} - {end}")
        return spread_monthly_costs(entries, start, end, today)
