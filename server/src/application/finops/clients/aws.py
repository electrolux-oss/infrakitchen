"""AWS costs from Cost Explorer (GetCostAndUsage), ported from InfraWallet's AwsClient.

Cost Explorer charges for every request, so a sync asks for one month per request and
only follows pagination.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, override

from pydantic import BaseModel

from application.providers.aws.aws_client import AwsClient

from ..cost_items.schema import CostRow
from ..cost_sources.schema import AwsCostSettings
from .base import CostClient

SERVICE_PREFIXES = ("Amazon", "AWS")
SERVICE_ALIASES = {
    "Elastic Compute Cloud - Compute": "EC2 - Instances",
    "Virtual Private Cloud": "VPC (Virtual Private Cloud)",
    "Relational Database Service": "RDS (Relational Database Service)",
    "Simple Storage Service": "S3 (Simple Storage Service)",
    "Managed Streaming for Apache Kafka": "MSK (Managed Streaming for Apache Kafka)",
    "Elastic Container Service for Kubernetes": "EKS (Elastic Container Service for Kubernetes)",
    "Elastic Container Service": "ECS (Elastic Container Service)",
    "EC2 Container Registry (ECR)": "ECR (Elastic Container Registry)",
    "Simple Queue Service": "SQS (Simple Queue Service)",
    "Simple Notification Service": "SNS (Simple Notification Service)",
    "Database Migration Service": "DMS (Database Migration Service)",
}
# Cost Explorer has a single endpoint per partition
PARTITION_REGIONS = {"aws-cn": "cn-northwest-1", "aws-us-gov": "us-gov-west-1"}


def convert_service_name(service: str) -> str:
    """Short service name, e.g. "Amazon Simple Storage Service" -> "S3 (Simple Storage Service)"."""
    name = service
    for prefix in SERVICE_PREFIXES:
        if name.startswith(prefix):
            name = name[len(prefix) :].strip()
    return SERVICE_ALIASES.get(name, name)


def account_names(pages: list[dict[str, Any]]) -> dict[str, str]:
    names: dict[str, str] = {}
    for page in pages:
        for attributes in page.get("DimensionValueAttributes") or []:
            account_id = attributes.get("Value")
            name = (attributes.get("Attributes") or {}).get("description")
            if account_id and name:
                names[account_id] = name
    return names


def transform_cost_and_usage(pages: list[dict[str, Any]], metric: str = "UnblendedCost") -> list[CostRow]:
    """Rows from GetCostAndUsage pages grouped by LINKED_ACCOUNT and SERVICE; the category is left empty."""
    names = account_names(pages)
    rows: list[CostRow] = []
    for page in pages:
        for result in page.get("ResultsByTime") or []:
            start = (result.get("TimePeriod") or {}).get("Start")
            if not start:
                continue
            usage_date = date.fromisoformat(start)
            for group in result.get("Groups") or []:
                keys = group.get("Keys") or []
                if len(keys) != 2:
                    continue
                account_id, service = str(keys[0]), str(keys[1])
                amount = ((group.get("Metrics") or {}).get(metric)) or {}
                try:
                    cost = Decimal(str(amount.get("Amount", "0")))
                except InvalidOperation:
                    continue
                rows.append(
                    CostRow(
                        provider="aws",
                        account_id=account_id,
                        account_name=names.get(account_id) or account_id,
                        service=convert_service_name(service),
                        usage_date=usage_date,
                        cost=cost,
                        currency=amount.get("Unit") or "USD",
                        raw_service=service,
                    )
                )
    return rows


class AwsCostClient(CostClient[AwsCostSettings]):
    provider: ClassVar[str] = "aws"
    settings_model: ClassVar[type[BaseModel]] = AwsCostSettings
    # Cost Explorer keeps about 13 months of history unless extended in the billing console
    default_backfill_months: ClassVar[int] = 12

    def cost_filter(self) -> dict[str, Any] | None:
        conditions: list[dict[str, Any]] = []
        if self.settings.exclude_record_types:
            conditions.append(
                {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": self.settings.exclude_record_types}}}
            )
        account = getattr(self.integration.configuration, "aws_account", None)
        if self.settings.scope == "account" and account:
            conditions.append({"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [account]}})
        if len(conditions) > 1:
            return {"And": conditions}
        return conditions[0] if conditions else None

    def region(self) -> str:
        partition = (getattr(self.integration.configuration, "aws_partition", None) or "aws").strip()
        return PARTITION_REGIONS.get(partition, "us-east-1")

    @override
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        pages: list[dict[str, Any]] = []
        client = AwsClient(self.env, region=self.region(), api_type="ce")
        cost_filter = self.cost_filter()
        async with client.client as ce:
            token: str | None = None
            while True:
                request: dict[str, Any] = {
                    "TimePeriod": {"Start": start.isoformat(), "End": end.isoformat()},
                    "Granularity": "DAILY",
                    "GroupBy": [
                        {"Type": "DIMENSION", "Key": "LINKED_ACCOUNT"},
                        {"Type": "DIMENSION", "Key": "SERVICE"},
                    ],
                    "Metrics": ["UnblendedCost"],
                }
                if cost_filter is not None:
                    request["Filter"] = cost_filter
                if token:
                    request["NextPageToken"] = token
                page: dict[str, Any] = await ce.get_cost_and_usage(**request)  # pyright: ignore[reportAttributeAccessIssue]
                pages.append(page)
                token = page.get("NextPageToken")
                if not token:
                    break
        self.logger.info(f"Fetched {len(pages)} Cost Explorer page(s) for {start} - {end}")
        return transform_cost_and_usage(pages)
