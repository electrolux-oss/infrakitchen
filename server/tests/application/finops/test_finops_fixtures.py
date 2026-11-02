from datetime import date
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from uuid import uuid4

from application.finops.constants import UNCATEGORIZED, SyncStatus
from application.integrations.model import Integration
from fixtures import finops as finops_fixtures
from fixtures.finops import (
    SERVICES,
    FixtureAccount,
    fixture_accounts,
    generate_cost_rows,
    insert_cost_sources,
)
from fixtures.integrations import get_env_integration_fixtures, integration_fixtures

TODAY = date(2026, 11, 2)


def make_integration(fixture) -> Integration:
    return Integration(
        id=uuid4(),
        name=fixture["name"],
        integration_type=fixture["integration_type"],
        integration_provider=fixture["integration_provider"],
        configuration=fixture["configuration"],
    )


def cloud_fixture_integrations() -> list[Integration]:
    fixtures = [*integration_fixtures, *get_env_integration_fixtures("prod"), *get_env_integration_fixtures("dev")]
    return [make_integration(f) for f in fixtures if f["integration_provider"] in SERVICES]


class TestGenerateCostRows:
    def test_every_fixture_cloud_integration_has_accounts(self):
        integrations = cloud_fixture_integrations()
        assert {i.integration_provider for i in integrations} == set(SERVICES)
        for integration in integrations:
            assert fixture_accounts(integration), integration.name

    def test_deterministic(self):
        account = [FixtureAccount("1", "one", 1.0)]
        first = generate_cost_rows("aws", account, date(2026, 10, 1), date(2026, 10, 8), "seed", TODAY)
        second = generate_cost_rows("aws", account, date(2026, 10, 1), date(2026, 10, 8), "seed", TODAY)
        other = generate_cost_rows("aws", account, date(2026, 10, 1), date(2026, 10, 8), "other", TODAY)
        assert first == second
        assert first != other

    def test_rows_cover_every_day_and_service(self):
        account = [FixtureAccount("1", "one", 1.0)]
        rows = generate_cost_rows("gcp", account, date(2026, 10, 1), date(2026, 11, 1), "seed", TODAY)
        assert len(rows) == 31 * len(SERVICES["gcp"])
        assert all(row.cost > 0 for row in rows)

    def test_services_are_categorized(self):
        account = [FixtureAccount("1", "one", 1.0)]
        for provider in SERVICES:
            rows = generate_cost_rows(provider, account, date(2026, 10, 1), date(2026, 10, 2), "seed", TODAY)
            uncategorized = {row.service for row in rows if row.category == UNCATEGORIZED}
            # a few services may stay uncategorized, most must not
            assert len(uncategorized) <= 1, (provider, uncategorized)

    def test_dev_costs_less_than_prod(self):
        prod, dev = (
            make_integration(f)
            for f in (get_env_integration_fixtures("prod")[0], get_env_integration_fixtures("dev")[0])
        )
        assert fixture_accounts(dev)[0].scale < fixture_accounts(prod)[0].scale

    def test_aws_service_names_are_shortened(self):
        rows = generate_cost_rows(
            "aws", [FixtureAccount("1", "one", 1.0)], date(2026, 10, 1), date(2026, 10, 2), "seed", TODAY
        )
        assert "S3 (Simple Storage Service)" in {row.service for row in rows}


async def test_insert_cost_sources():
    integrations = cloud_fixture_integrations()
    session = MagicMock()
    scalars = Mock()
    scalars.unique.return_value.all.return_value = integrations
    flag_result = Mock()
    flag_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(side_effect=[Mock(scalars=Mock(return_value=scalars)), flag_result])
    session.commit = AsyncMock()

    source_crud = Mock()
    source_crud.get_by_integration_id = AsyncMock(return_value=None)
    source_crud.create = AsyncMock(side_effect=lambda body: Mock(id=uuid4(), **body))
    cost_items = Mock(replace_window=AsyncMock(return_value=0))

    with (
        patch.object(finops_fixtures, "CostSourceCRUD", return_value=source_crud),
        patch.object(finops_fixtures, "CostItemCRUD", return_value=cost_items),
    ):
        sources = await insert_cost_sources(session, Mock(id=uuid4()), today=TODAY)

    assert len(sources) == len(integrations)
    body = source_crud.create.await_args_list[0].args[0]
    assert body["sync_status"] == SyncStatus.OK
    assert body["data_from"] == date(2025, 11, 1)
    # 12 full months plus the current one, per source
    assert cost_items.replace_window.await_count == 13 * len(integrations)
    gcp_body = next(call.args[0] for call in source_crud.create.await_args_list if call.args[0]["provider"] == "gcp")
    assert gcp_body["settings"]["dataset_id"] == "billing_export"
    flag = session.add.call_args.args[0]
    assert flag.name == "FinOps" and flag.enabled is True
    session.commit.assert_awaited_once()
