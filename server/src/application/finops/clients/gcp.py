"""Google Cloud costs from the BigQuery billing export, ported from InfraWallet's GCPClient.

The export has to be enabled in the billing account
(https://cloud.google.com/billing/docs/how-to/export-data-bigquery) and the integration's
service account needs BigQuery Job User on the billing project and Data Viewer on the dataset.
The BigQuery REST API is called directly, so no BigQuery client library is needed.
"""

import asyncio
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, override

import google.auth
import google.auth.transport.requests
import httpx
from pydantic import BaseModel

from core.errors import CannotProceed, CloudExecutionError, CloudWrongCredentials

from ..cost_items.schema import CostRow
from ..cost_sources.schema import BIGQUERY_ID_RE, GcpCostSettings
from .base import CostClient

BIGQUERY_URL = "https://bigquery.googleapis.com/bigquery/v2"
SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
QUERY_TIMEOUT_MS = 60000
MAX_POLLS = 30

# Costs are converted to USD (cost / currency_conversion_rate), like every other provider reports
# them, so totals and budgets add up whatever the billing account's currency is.
# A row is exported after its usage started, so the export_time condition doesn't drop anything;
# it lets BigQuery skip the older partitions of an export partitioned by it.
COST_QUERY = """
SELECT
  IFNULL(project.id, '') AS project_id,
  IFNULL(project.name, '') AS project_name,
  service.description AS service,
  FORMAT_DATE('%Y-%m-%d', DATE(usage_start_time)) AS usage_date,
  'USD' AS currency,
  SUM(
    (cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0))
    / IF(IFNULL(currency_conversion_rate, 0) = 0, 1, currency_conversion_rate)
  ) AS cost
FROM `{table}`
WHERE export_time >= TIMESTAMP(@start)
  AND DATE(usage_start_time) >= @start AND DATE(usage_start_time) < @end
GROUP BY project_id, project_name, service, usage_date
"""


def build_query(settings: GcpCostSettings) -> str:
    parts = (settings.billing_project_id, settings.dataset_id, settings.table_id)
    if not all(parts):
        raise CannotProceed("Set the BigQuery billing export project, dataset and table of the cost source")
    # validated by the settings model, checked again as they are inserted into SQL
    if not all(BIGQUERY_ID_RE.match(part) for part in parts):
        raise CannotProceed("Invalid BigQuery billing export table")
    return COST_QUERY.format(table=".".join(parts))


def transform_query_rows(schema_fields: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[CostRow]:
    names = [str(field.get("name")) for field in schema_fields]
    result: list[CostRow] = []
    for row in rows:
        values = dict(zip(names, [cell.get("v") for cell in row.get("f") or []], strict=False))
        try:
            cost = Decimal(str(values.get("cost") or 0))
            usage_date = date.fromisoformat(str(values.get("usage_date")))
        except (InvalidOperation, ValueError):
            continue
        project_id = str(values.get("project_id") or "")
        service = str(values.get("service") or "Unknown")
        result.append(
            CostRow(
                provider="gcp",
                # costs without a project, e.g. support, belong to the billing account
                account_id=project_id or "billing-account",
                account_name=str(values.get("project_name") or project_id or "Billing account"),
                service=service,
                usage_date=usage_date,
                cost=cost,
                currency=str(values.get("currency") or "USD"),
            )
        )
    return result


class GcpCostClient(CostClient[GcpCostSettings]):
    provider: ClassVar[str] = "gcp"
    settings_model: ClassVar[type[BaseModel]] = GcpCostSettings
    default_backfill_months: ClassVar[int] = 12

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        # a sync calls fetch_rows once per month: the credentials are kept between the calls
        self._credentials: Any = None

    async def access_token(self) -> str:
        credentials_path = self.env.get("GOOGLE_APPLICATION_CREDENTIALS")
        if not credentials_path:
            raise CloudWrongCredentials("No GCP credentials for the integration")

        def refresh() -> str:
            if self._credentials is None:
                self._credentials, _ = google.auth.load_credentials_from_file(credentials_path, scopes=SCOPES)
            if not self._credentials.valid:
                self._credentials.refresh(google.auth.transport.requests.Request())
            return str(self._credentials.token)

        return await asyncio.to_thread(refresh)

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        settings = self.settings
        query = build_query(settings)
        project = settings.billing_project_id
        body: dict[str, Any] = {
            "query": query,
            "useLegacySql": False,
            "parameterMode": "NAMED",
            "queryParameters": [
                {"name": "start", "parameterType": {"type": "DATE"}, "parameterValue": {"value": start.isoformat()}},
                {"name": "end", "parameterType": {"type": "DATE"}, "parameterValue": {"value": end.isoformat()}},
            ],
            "timeoutMs": QUERY_TIMEOUT_MS,
        }
        if settings.location:
            body["location"] = settings.location

        headers = {"Authorization": f"Bearer {await self.access_token()}"}
        rows: list[CostRow] = []
        async with httpx.AsyncClient(headers=headers, timeout=QUERY_TIMEOUT_MS / 1000 + 30) as http:
            response = await http.post(f"{BIGQUERY_URL}/projects/{project}/queries", json=body)
            result = self.check(response)
            job = result.get("jobReference") or {}
            # polls of an unfinished job; reading the result pages is not limited
            polls = 0
            while True:
                if result.get("jobComplete"):
                    rows += transform_query_rows(
                        (result.get("schema") or {}).get("fields") or [], result.get("rows") or []
                    )
                    if not result.get("pageToken"):
                        break
                else:
                    polls += 1
                    if polls > MAX_POLLS:
                        raise CloudExecutionError("The BigQuery billing export query did not finish in time")
                params: dict[str, Any] = {"timeoutMs": QUERY_TIMEOUT_MS}
                if job.get("location"):
                    params["location"] = job["location"]
                if result.get("jobComplete") and result.get("pageToken"):
                    params["pageToken"] = result["pageToken"]
                response = await http.get(
                    f"{BIGQUERY_URL}/projects/{project}/queries/{job.get('jobId')}", params=params
                )
                result = self.check(response)
        self.logger.info(f"Read {len(rows)} billing export rows for {start} - {end}")
        return rows

    @staticmethod
    def check(response: httpx.Response) -> dict[str, Any]:
        if response.status_code != 200:
            error = CloudWrongCredentials if response.status_code in (401, 403) else CloudExecutionError
            raise error(f"BigQuery error {response.status_code}: {response.text[:500]}")
        return response.json()
