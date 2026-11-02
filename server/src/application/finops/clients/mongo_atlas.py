"""MongoDB Atlas costs from the organization's invoices, ported from InfraWallet's MongoAtlasClient.

Each invoice has a CSV with one line per day, project, cluster and SKU. The CSV starts with
an organization summary; the line items follow under their own header row.
"""

import csv
import io
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, override

import httpx
from pydantic import BaseModel

from application.providers.mongo_atlas.mongo_atlas_client import MongoAtlasClient
from core.errors import CannotProceed, CloudExecutionError, CloudWrongCredentials

from ..cost_items.schema import CostRow
from ..cost_sources.schema import MongoAtlasCostSettings
from .base import CostClient

JSON_ACCEPT = "application/vnd.atlas.2023-01-01+json"
CSV_ACCEPT = "application/vnd.atlas.2023-01-01+csv"
LINE_ITEM_COLUMNS = {"Date", "SKU", "Amount"}
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d")


def parse_usage_date(value: str) -> date | None:
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), date_format).date()
        except ValueError:
            continue
    return None


def convert_service_name(sku: str) -> str:
    """Readable SKU, e.g. "ATLAS_AWS_INSTANCE_M10" -> "AWS Instance M10"."""
    name = sku.removeprefix("ATLAS_").replace("_", " ").strip()
    return " ".join(word if word.isupper() and len(word) <= 3 else word.capitalize() for word in name.split())


def parse_invoice_csv(content: str, start: date, end: date, include_credits: bool = False) -> list[CostRow]:
    rows: list[CostRow] = []
    header: list[str] | None = None
    for record in csv.reader(io.StringIO(content)):
        cells = [cell.strip() for cell in record]
        if header is None:
            if LINE_ITEM_COLUMNS.issubset(cells):
                header = cells
            continue
        if not any(cells):
            continue
        line = dict(zip(header, cells, strict=False))
        sku = line.get("SKU", "")
        if not sku or (not include_credits and "credit" in sku.lower()):
            continue
        usage_date = parse_usage_date(line.get("Date", ""))
        if usage_date is None or not start <= usage_date < end:
            continue
        try:
            cost = Decimal(line.get("Amount", "0").replace("$", "").replace(",", "") or "0")
        except InvalidOperation:
            continue
        project = line.get("Project") or "Unknown"
        rows.append(
            CostRow(
                provider="mongodb_atlas",
                account_id=line.get("Project ID") or project,
                account_name=project,
                service=convert_service_name(sku),
                usage_date=usage_date,
                cost=cost,
                raw_service=sku,
            )
        )
    return rows


class MongoAtlasCostClient(CostClient[MongoAtlasCostSettings]):
    provider: ClassVar[str] = "mongodb_atlas"
    settings_model: ClassVar[type[BaseModel]] = MongoAtlasCostSettings
    default_backfill_months: ClassVar[int] = 12

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        client = MongoAtlasClient(self.env)
        if not client.organization_id:
            raise CannotProceed("The MongoDB Atlas integration has no organization id")
        base = f"{client.base_url}/orgs/{client.organization_id}/invoices"

        rows: list[CostRow] = []
        async with httpx.AsyncClient(auth=client.auth, timeout=120) as http:
            response = await http.get(
                base,
                params={
                    "fromDate": start.isoformat(),
                    # an invoice can include usage of the month before it
                    "toDate": (end + timedelta(days=31)).isoformat(),
                    "itemsPerPage": 500,
                },
                headers={"Accept": JSON_ACCEPT},
            )
            if response.status_code == 401:
                raise CloudWrongCredentials("Unauthorized access to MongoDB Atlas")
            if response.status_code != 200:
                raise CloudExecutionError(
                    f"Cannot list MongoDB Atlas invoices: {response.status_code} {response.text[:500]}"
                )
            invoices: dict[str, Any] = response.json()
            for invoice in invoices.get("results") or []:
                csv_response = await http.get(f"{base}/{invoice['id']}/csv", headers={"Accept": CSV_ACCEPT})
                if csv_response.status_code != 200:
                    raise CloudExecutionError(
                        f"Cannot download MongoDB Atlas invoice {invoice['id']}: {csv_response.status_code}"
                    )
                rows += parse_invoice_csv(csv_response.text, start, end, self.settings.include_credits)
        self.logger.info(f"Read {len(invoices.get('results') or [])} MongoDB Atlas invoice(s) for {start} - {end}")
        return rows
