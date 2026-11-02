import json
import logging
import os
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from application.finops.category_mapping import DEFAULT_MAPPINGS_PATH, CategoryMapper, load_mappings
from application.finops.clients.aws import (
    AwsCostClient,
    convert_service_name,
    transform_cost_and_usage,
)
from application.finops.cost_items.model import FinopsCostItemDaily, FinopsCostItemMonthly
from application.finops.cost_items.schema import CostRow
from application.finops.clients import parse_settings
from application.finops.cost_sources.schema import (
    AwsCostSettings,
    AzureCostSettings,
    CostSourceCreate,
    GcpCostSettings,
)
from application.integrations.model import IntegrationDTO
from application.integrations.schema import AWSIntegrationConfig
from core.models.encrypted_secret import EncryptedSecretStr
from application.finops.sync.window import add_months, month_chunks, sync_window

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load_fixture(name: str):
    with open(os.path.join(FIXTURES, name)) as fixture:
        return json.load(fixture)


@pytest.fixture
def mapper() -> CategoryMapper:
    return CategoryMapper(load_mappings(DEFAULT_MAPPINGS_PATH))


def aws_integration(scope_account: str = "123456789012", partition: str | None = None) -> IntegrationDTO:
    return IntegrationDTO(
        id=uuid4(),
        created_by=uuid4(),
        name="aws-prod",
        integration_type="cloud",
        integration_provider="aws",
        configuration=AWSIntegrationConfig(
            aws_account=scope_account,
            aws_access_key_id="key",
            aws_secret_access_key=EncryptedSecretStr("secret"),
            aws_partition=partition,
            integration_provider="aws",
        ),
    )


class TestCategoryMapper:
    def test_exact_match(self, mapper: CategoryMapper):
        assert mapper.category_for("aws", "Amazon Elastic Compute Cloud - Compute") == "Compute"

    def test_provider_key_translation(self, mapper: CategoryMapper):
        assert mapper.category_for("azurerm", "Virtual Machines") == "Compute"

    def test_regex_match(self):
        mapper = CategoryMapper({"Storage": {"aws": ["^Amazon S3.*"]}})
        assert mapper.category_for("aws", "Amazon S3 Glacier") == "Storage"

    def test_unknown_service(self, mapper: CategoryMapper):
        assert mapper.category_for("aws", "Some Brand New Service") == "Uncategorized"
        assert mapper.category_for("unknown_provider", "anything") == "Uncategorized"

    def test_invalid_pattern_is_ignored(self):
        mapper = CategoryMapper({"Compute": {"aws": ["(unclosed"]}})
        assert mapper.category_for("aws", "(unclosed") == "Compute"
        assert mapper.category_for("aws", "other") == "Uncategorized"


class TestSyncWindow:
    def test_add_months(self):
        assert add_months(date(2026, 1, 31), -1) == date(2025, 12, 1)
        assert add_months(date(2026, 12, 15), 1) == date(2027, 1, 1)
        assert add_months(date(2026, 3, 1), -12) == date(2025, 3, 1)

    def test_incremental_window(self):
        assert sync_window(date(2026, 11, 2), 12, full=False) == (date(2026, 10, 1), date(2026, 11, 3))

    def test_full_window(self):
        assert sync_window(date(2026, 11, 2), 12, full=True) == (date(2025, 11, 1), date(2026, 11, 3))

    def test_month_chunks(self):
        assert month_chunks(date(2026, 10, 1), date(2026, 11, 3)) == [
            (date(2026, 10, 1), date(2026, 11, 1)),
            (date(2026, 11, 1), date(2026, 11, 3)),
        ]
        assert month_chunks(date(2026, 10, 1), date(2026, 10, 1)) == []


class TestAwsClient:
    def test_convert_service_name(self):
        assert convert_service_name("Amazon Simple Storage Service") == "S3 (Simple Storage Service)"
        assert convert_service_name("AWS Lambda") == "Lambda"
        assert convert_service_name("Tax") == "Tax"

    def test_transform(self):
        rows = transform_cost_and_usage(load_fixture("aws_cost_and_usage.json"))
        assert len(rows) == 5
        first = rows[0]
        assert first.account_id == "123456789012"
        assert first.account_name == "production"
        assert first.service == "EC2 - Instances"
        assert first.raw_service == "Amazon Elastic Compute Cloud - Compute"
        assert first.usage_date == date(2026, 10, 1)
        assert first.cost == Decimal("12.3456789")
        # account names come from every page
        assert rows[3].account_name == "staging"

    def test_collect_filters_and_categorizes(self, mapper: CategoryMapper):
        client = AwsCostClient(
            integration=aws_integration(),
            settings=AwsCostSettings(),
            environment_variables={},
            logger=logging.getLogger("test"),
            account_exclude=["^staging$"],
            category_mapper=mapper,
        )
        rows = client.postprocess(transform_cost_and_usage(load_fixture("aws_cost_and_usage.json")))
        # zero cost and the excluded account are dropped
        assert [(row.service, row.category) for row in rows] == [
            ("EC2 - Instances", "Compute"),
            ("Lambda", "Compute"),
            ("Some Brand New Service", "Uncategorized"),
        ]

    def test_account_include(self, mapper: CategoryMapper):
        client = AwsCostClient(
            integration=aws_integration(),
            settings=AwsCostSettings(scope="organization"),
            environment_variables={},
            logger=logging.getLogger("test"),
            account_include=["210987654321"],
            category_mapper=mapper,
        )
        rows = client.postprocess(transform_cost_and_usage(load_fixture("aws_cost_and_usage.json")))
        assert {row.account_id for row in rows} == {"210987654321"}

    def test_cost_filter(self):
        account_scope = AwsCostClient(aws_integration(), AwsCostSettings(), {}, logging.getLogger("test"))
        # everything but credits and refunds: tax, support, Savings Plan and reservation fees count
        excluded = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
        assert account_scope.cost_filter() == {
            "And": [excluded, {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": ["123456789012"]}}]
        }
        organization = AwsCostClient(
            aws_integration(), AwsCostSettings(scope="organization"), {}, logging.getLogger("test")
        )
        assert organization.cost_filter() == excluded
        everything = AwsCostClient(
            aws_integration(),
            AwsCostSettings(scope="organization", exclude_record_types=[]),
            {},
            logging.getLogger("test"),
        )
        assert everything.cost_filter() is None

    def test_region_by_partition(self):
        assert AwsCostClient(aws_integration(), None, {}, logging.getLogger("test")).region() == "us-east-1"
        china = AwsCostClient(aws_integration(partition="aws-cn"), None, {}, logging.getLogger("test"))
        assert china.region() == "cn-northwest-1"
        gov = AwsCostClient(aws_integration(partition="aws-us-gov"), None, {}, logging.getLogger("test"))
        assert gov.region() == "us-gov-west-1"

    async def test_fetch_rows_follows_pages(self, monkeypatch: pytest.MonkeyPatch):
        pages = load_fixture("aws_cost_and_usage.json")
        ce = MagicMock()
        ce.get_cost_and_usage = AsyncMock(side_effect=pages)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=ce)
        context.__aexit__ = AsyncMock(return_value=False)
        aws_client = MagicMock()
        aws_client.client = context
        monkeypatch.setattr("application.finops.clients.aws.AwsClient", MagicMock(return_value=aws_client))

        client = AwsCostClient(aws_integration(), AwsCostSettings(), {}, logging.getLogger("test"))
        rows = await client.fetch_rows(date(2026, 10, 1), date(2026, 11, 1))

        assert len(rows) == 5
        assert ce.get_cost_and_usage.await_count == 2
        second_request = ce.get_cost_and_usage.await_args_list[1].kwargs
        assert second_request["NextPageToken"] == "page-2"
        assert second_request["TimePeriod"] == {"Start": "2026-10-01", "End": "2026-11-01"}


class TestSettings:
    def test_parse_settings_defaults(self):
        assert parse_settings("aws", None) == AwsCostSettings()

    def test_unsupported_provider(self):
        with pytest.raises(ValueError):
            _ = parse_settings("github", {})

    def test_bigquery_identifiers_are_validated(self):
        assert GcpCostSettings(dataset_id="billing_export").dataset_id == "billing_export"
        with pytest.raises(ValueError):
            _ = GcpCostSettings(table_id="x`; DROP TABLE y")

    def test_azure_subscription_ids_are_validated(self):
        subscription = "00000000-0000-0000-0000-000000000001"
        assert AzureCostSettings(subscription_ids=[f" {subscription} ", ""]).subscription_ids == [subscription]
        with pytest.raises(ValueError):
            _ = AzureCostSettings(subscription_ids=["../../providers/Microsoft.Billing"])

    def test_account_patterns_are_validated(self):
        with pytest.raises(ValueError):
            _ = CostSourceCreate(integration_id=uuid4(), account_include=["(unclosed"])
        body = CostSourceCreate(integration_id=uuid4(), account_exclude=[" ^dev ", ""])
        assert body.account_exclude == ["^dev"]


class TestModels:
    def test_cost_tables_compile(self):
        for model in (FinopsCostItemDaily, FinopsCostItemMonthly):
            ddl = str(CreateTable(model.__table__).compile(dialect=postgresql.dialect()))  # pyright: ignore[reportArgumentType]
            assert "BIGSERIAL" in ddl
            assert "NUMERIC(18, 6)" in ddl

    def test_cost_row_defaults(self):
        row = CostRow("aws", "1", "one", "S3", date(2026, 1, 1), Decimal("1"))
        assert row.currency == "USD"
        assert row.category == ""


class TestCostItemCRUD:
    async def test_replace_window_statements(self):
        from application.finops.cost_items.crud import CostItemCRUD

        session = MagicMock()
        session.execute = AsyncMock()
        source_id = uuid4()
        rows = [
            CostRow("aws", "1", "one", "S3", date(2026, 10, 5), Decimal("1.5"), category="Storage"),
            # outside the window, skipped
            CostRow("aws", "1", "one", "S3", date(2026, 11, 5), Decimal("2"), category="Storage"),
        ]

        stored = await CostItemCRUD(session).replace_window(source_id, date(2026, 10, 1), date(2026, 11, 1), rows)

        assert stored == 1
        statements = [call.args[0] for call in session.execute.await_args_list]
        compiled = [str(s.compile(dialect=postgresql.dialect())) for s in statements]
        assert "FOR UPDATE" in compiled[0]
        assert compiled[1].startswith("DELETE FROM finops_cost_items_daily")
        assert compiled[2].startswith("INSERT INTO finops_cost_items_daily")
        assert session.execute.await_args_list[2].args[1][0]["cost"] == Decimal("1.5")
        assert compiled[3].startswith("DELETE FROM finops_cost_items_monthly")
        assert "INSERT INTO finops_cost_items_monthly" in compiled[4]
        assert "date_trunc" in compiled[4]
        assert "GROUP BY" in compiled[4]


def test_category_falls_back_to_display_name(mapper: CategoryMapper):
    assert mapper.category_for_any("mongodb_atlas", "ATLAS_AWS_DATA_TRANSFER", "AWS Data Transfer") == "Networking"
    assert mapper.category_for_any("aws", "", "nothing known") == "Uncategorized"
