from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from application.finops.constants import SyncStatus
from application.finops.cost_sources.schema import CostSourceCreate, CostSourceUpdate
from application.finops.cost_sources.service import CostSourceService
from application.finops.cost_items.model import FinopsCostItemMonthly
from application.finops.reports.schema import CostFilter, CostGranularity, CostGroupBy, CostServiceRef
from application.finops.reports.service import (
    OTHERS_KEY,
    CostReportService,
    GroupedCost,
    build_series,
    periods_between,
    previous_period,
)
from application.finops.sync import scheduler as finops_scheduler
from application.finops.sync.task import FinopsSyncTask
from core.constants.model import ModelActions
from core.errors import CloudExecutionError, EntityExistsError, EntityValueError, EntityWrongState


def grouped(key: str, day: int, amount: str, provider: str | None = "aws") -> GroupedCost:
    return GroupedCost(
        key=key, label=key.upper(), provider=provider, period=date(2026, 10, day), amount=Decimal(amount)
    )


class TestBuildSeries:
    def test_periods_between(self):
        assert periods_between(date(2026, 10, 30), date(2026, 11, 1), CostGranularity.DAILY) == [
            date(2026, 10, 30),
            date(2026, 10, 31),
            date(2026, 11, 1),
        ]
        assert periods_between(date(2026, 11, 15), date(2027, 1, 3), CostGranularity.MONTHLY) == [
            date(2026, 11, 1),
            date(2026, 12, 1),
            date(2027, 1, 1),
        ]

    def test_sorted_by_total_with_zero_filled_periods(self):
        periods = [date(2026, 10, 1), date(2026, 10, 2)]
        series = build_series([grouped("a", 1, "1"), grouped("b", 2, "5"), grouped("a", 2, "2")], periods, 10)

        assert [s.key for s in series] == ["b", "a"]
        assert [p.amount for p in series[0].points] == [0.0, 5.0]
        assert series[1].total == 3.0
        assert series[1].label == "A"

    def test_others(self):
        periods = [date(2026, 10, 1)]
        rows = [grouped("a", 1, "10"), grouped("b", 1, "5"), grouped("c", 1, "2"), grouped("d", 1, "1")]
        series = build_series(rows, periods, top_n=2)

        assert [s.key for s in series] == ["a", "b", OTHERS_KEY]
        assert series[2].total == 3.0
        assert series[2].label == "Others (2)"
        assert series[2].provider is None

    def test_no_others_when_all_fit(self):
        series = build_series([grouped("a", 1, "1"), grouped("b", 1, "1")], [date(2026, 10, 1)], top_n=2)
        assert [s.key for s in series] == ["a", "b"]


class TestPreviousPeriod:
    def test_month_to_date_is_compared_with_as_many_days(self):
        # 19 days of November against the 19 days before, whatever the granularity
        report = CostFilter(date_from=date(2026, 11, 1), date_to=date(2026, 11, 19))
        assert previous_period(report, CostGranularity.MONTHLY) == (date(2026, 10, 13), date(2026, 10, 31))
        assert previous_period(report, CostGranularity.DAILY) == (date(2026, 10, 13), date(2026, 10, 31))

    def test_monthly_report_starts_on_the_first_of_the_month(self):
        report = CostFilter(date_from=date(2026, 9, 15), date_to=date(2026, 11, 19))
        # the monthly report covers September 1 - November 19, 80 days
        assert previous_period(report, CostGranularity.MONTHLY) == (date(2026, 6, 13), date(2026, 8, 31))
        # the daily report covers September 15 - November 19, 66 days
        assert previous_period(report, CostGranularity.DAILY) == (date(2026, 7, 11), date(2026, 9, 14))


class TestCostFilter:
    def test_date_order(self):
        with pytest.raises(ValueError):
            _ = CostFilter(date_from=date(2026, 10, 2), date_to=date(2026, 10, 1))

    def test_max_length(self):
        with pytest.raises(ValueError):
            _ = CostFilter(date_from=date(2020, 1, 1), date_to=date(2026, 1, 1))

    def test_services_are_scoped_to_their_provider(self):
        table = FinopsCostItemMonthly
        body = CostFilter(
            date_from=date(2026, 1, 1),
            date_to=date(2026, 2, 1),
            services=[CostServiceRef(provider="aws", service="Compute")],
        )
        statement = CostReportService.apply_filter(select(table.service), table, table.usage_month, body)
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "(finops_cost_items_monthly.provider, finops_cost_items_monthly.service) IN" in str(compiled)
        assert ("aws", "Compute") in next(v for v in compiled.params.values() if isinstance(v, list))


class TestCostReportService:
    async def test_report_queries(self):
        session = MagicMock()
        rows = Mock()
        rows.all.return_value = []
        currencies = Mock()
        currencies.scalars.return_value.all.return_value = ["USD"]
        previous = Mock()
        previous.scalar_one.return_value = Decimal("4")
        first_data = Mock()
        first_data.scalar_one_or_none.return_value = date(2026, 9, 10)
        session.execute = AsyncMock(side_effect=[rows, currencies, previous, first_data])

        report = await CostReportService(session).report(
            CostFilter(date_from=date(2026, 10, 1), date_to=date(2026, 10, 31), providers=["aws"]),
            group_by=CostGroupBy.COST_SOURCE,
            granularity=CostGranularity.MONTHLY,
        )

        assert report.periods == [date(2026, 10, 1)]
        assert report.currencies == ["USD"]
        assert report.previous_total == 4.0
        assert report.data_from == date(2026, 9, 10)
        assert report.total == 0
        main_sql = str(session.execute.await_args_list[0].args[0].compile(dialect=postgresql.dialect()))
        assert "FROM finops_cost_items_monthly JOIN finops_cost_sources" in main_sql
        assert "JOIN integrations" in main_sql
        assert "finops_cost_items_monthly.provider IN" in main_sql
        assert "GROUP BY" in main_sql
        # as many days right before the report, read day by day
        assert (report.previous_from, report.previous_to) == (date(2026, 8, 31), date(2026, 9, 30))
        previous = session.execute.await_args_list[2].args[0].compile(dialect=postgresql.dialect())
        assert "finops_cost_items_daily" in str(previous)
        assert date(2026, 8, 31) in previous.params.values()
        assert date(2026, 9, 30) in previous.params.values()

    async def test_report_rows(self):
        session = MagicMock()
        result = Mock()
        source_id = uuid4()
        Row = type("Row", (tuple,), {"_fields": ("service", "provider", "label", "period", "amount")})
        row = Row(("S3", "aws", "S3", date(2026, 10, 1), Decimal("2.5")))
        row.provider = "aws"  # pyright: ignore[reportAttributeAccessIssue]
        row.label = "S3"  # pyright: ignore[reportAttributeAccessIssue]
        row.period = date(2026, 10, 1)  # pyright: ignore[reportAttributeAccessIssue]
        row.amount = Decimal("2.5")  # pyright: ignore[reportAttributeAccessIssue]
        result.all.return_value = [row]
        currencies = Mock()
        currencies.scalars.return_value.all.return_value = ["USD"]
        previous = Mock()
        previous.scalar_one.return_value = 0
        first_data = Mock()
        first_data.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(side_effect=[result, currencies, previous, first_data])

        report = await CostReportService(session).report(
            CostFilter(date_from=date(2026, 10, 1), date_to=date(2026, 10, 2), cost_source_ids=[source_id]),
            group_by=CostGroupBy.SERVICE,
            granularity=CostGranularity.DAILY,
        )

        assert len(report.series) == 1
        assert report.series[0].key == "S3/aws"
        assert report.series[0].provider == "aws"
        assert [p.amount for p in report.series[0].points] == [2.5, 0.0]
        assert report.total == 2.5


def make_integration(provider: str = "aws", integration_type: str = "cloud"):
    return SimpleNamespace(
        id=uuid4(), name="aws-prod", integration_type=integration_type, integration_provider=provider
    )


def make_source(enabled: bool = True):
    return SimpleNamespace(
        id=uuid4(),
        integration_id=uuid4(),
        integration=None,
        provider="aws",
        enabled=enabled,
        settings={"scope": "account", "exclude_record_types": ["Credit", "Refund"]},
        account_include=[],
        account_exclude=[],
        backfill_months=None,
        sync_status=SyncStatus.NEVER,
        last_synced_at=None,
        last_success_at=None,
        last_error=None,
        data_from=None,
        data_to=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


@pytest.fixture
def cost_source_service():
    crud = Mock()
    crud.get_integration = AsyncMock()
    crud.get_by_integration_id = AsyncMock(return_value=None)
    crud.get_by_id = AsyncMock()
    crud.create = AsyncMock()
    crud.update = AsyncMock(side_effect=lambda source, body: (source.__dict__.update(body), source)[1])
    crud.delete = AsyncMock()
    crud.refresh = AsyncMock()
    crud.with_active_task = AsyncMock(return_value=set())
    crud.get_all = AsyncMock()
    event_sender = Mock()
    event_sender.send_event = AsyncMock()
    event_sender.send_task = AsyncMock()
    audit_log_handler = Mock(trace_id=None, audit_log_id=None)
    audit_log_handler.create_log = AsyncMock()
    return CostSourceService(crud=crud, event_sender=event_sender, audit_log_handler=audit_log_handler)


class TestCostSourceService:
    async def test_create_queues_full_sync(self, cost_source_service, mock_user_dto):
        integration = make_integration()
        source = make_source()
        cost_source_service.crud.get_integration.return_value = integration
        cost_source_service.crud.create.return_value = source
        cost_source_service.crud.get_by_id.return_value = source

        response = await cost_source_service.create(
            CostSourceCreate(integration_id=integration.id, settings={"scope": "organization"}), mock_user_dto
        )

        body = cost_source_service.crud.create.await_args.args[0]
        assert body["provider"] == "aws"
        assert body["settings"] == {"scope": "organization", "exclude_record_types": ["Credit", "Refund"]}
        task = cost_source_service.event_sender.send_task.await_args
        assert task.kwargs["action"] == ModelActions.RECREATE
        assert response.sync_status == SyncStatus.QUEUED

    async def test_create_rejects_git_integration(self, cost_source_service, mock_user_dto):
        cost_source_service.crud.get_integration.return_value = make_integration("github", "git")
        with pytest.raises(ValueError):
            _ = await cost_source_service.create(CostSourceCreate(integration_id=uuid4()), mock_user_dto)

    async def test_create_rejects_duplicate(self, cost_source_service, mock_user_dto):
        cost_source_service.crud.get_integration.return_value = make_integration()
        cost_source_service.crud.get_by_integration_id.return_value = make_source()
        with pytest.raises(EntityExistsError):
            _ = await cost_source_service.create(CostSourceCreate(integration_id=uuid4()), mock_user_dto)

    async def test_update_validates_settings(self, cost_source_service, mock_user_dto):
        source = make_source()
        cost_source_service.crud.get_by_id.return_value = source
        with pytest.raises(ValueError):
            _ = await cost_source_service.update(
                source.id, CostSourceUpdate(settings={"scope": "everything"}), mock_user_dto
            )

        _ = await cost_source_service.update(source.id, CostSourceUpdate(enabled=False), mock_user_dto)
        assert cost_source_service.crud.update.await_args.args[1] == {"enabled": False}

    async def test_changed_filters_resync_the_history(self, cost_source_service, mock_user_dto):
        source = make_source()
        source.last_success_at = datetime.now(UTC)
        cost_source_service.crud.get_by_id.return_value = source

        _ = await cost_source_service.update(source.id, CostSourceUpdate(account_exclude=["^dev"]), mock_user_dto)

        task = cost_source_service.event_sender.send_task.await_args
        assert task.kwargs["action"] == ModelActions.RECREATE

    async def test_unchanged_or_unrelated_fields_do_not_resync(self, cost_source_service, mock_user_dto):
        source = make_source()
        source.last_success_at = datetime.now(UTC)
        cost_source_service.crud.get_by_id.return_value = source

        _ = await cost_source_service.update(
            source.id, CostSourceUpdate(account_exclude=[], settings=source.settings), mock_user_dto
        )
        cost_source_service.crud.update.assert_not_awaited()
        _ = await cost_source_service.update(
            source.id, CostSourceUpdate(enabled=True, account_include=[]), mock_user_dto
        )
        cost_source_service.event_sender.send_task.assert_not_awaited()

    async def test_status_without_a_queued_task_is_the_last_result(self, cost_source_service):
        # e.g. the queued sync was cancelled
        cancelled, failed, running = make_source(), make_source(), make_source()
        cancelled.sync_status, cancelled.last_success_at = SyncStatus.QUEUED, datetime.now(UTC)
        failed.sync_status, failed.last_error = SyncStatus.IN_PROGRESS, "CloudExecutionError: boom"
        running.sync_status = SyncStatus.IN_PROGRESS
        cost_source_service.crud.get_all.return_value = [cancelled, failed, running]
        cost_source_service.crud.with_active_task.return_value = {running.id}

        responses = await cost_source_service.get_all()

        assert [r.sync_status for r in responses] == [SyncStatus.OK, SyncStatus.ERROR, SyncStatus.IN_PROGRESS]

    async def test_sync_disabled_source(self, cost_source_service, mock_user_dto):
        cost_source_service.crud.get_by_id.return_value = make_source(enabled=False)
        with pytest.raises(EntityWrongState):
            _ = await cost_source_service.request_sync(uuid4(), mock_user_dto)

    async def test_incremental_sync(self, cost_source_service, mock_user_dto):
        cost_source_service.crud.get_by_id.return_value = make_source()
        _ = await cost_source_service.request_sync(uuid4(), mock_user_dto, delay_seconds=0)
        task = cost_source_service.event_sender.send_task.await_args
        assert task.kwargs["action"] == ModelActions.EXECUTE
        assert task.kwargs["delay_seconds"] == 0

    async def test_sync_months_are_sent_to_the_task(self, cost_source_service, mock_user_dto):
        cost_source_service.crud.get_by_id.return_value = make_source()
        _ = await cost_source_service.request_sync(
            uuid4(), mock_user_dto, date_from=date(2026, 10, 1), date_to=date(2026, 11, 1)
        )
        task = cost_source_service.event_sender.send_task.await_args
        assert task.kwargs["extra_metadata"] == {"date_from": "2026-10-01", "date_to": "2026-11-01"}

    @pytest.mark.parametrize(
        ("date_from", "date_to"),
        [(date(2026, 10, 1), None), (date(2026, 11, 1), date(2026, 10, 1)), (date(2026, 10, 1), date(2999, 1, 1))],
    )
    async def test_invalid_sync_months(self, cost_source_service, mock_user_dto, date_from, date_to):
        cost_source_service.crud.get_by_id.return_value = make_source()
        with pytest.raises(EntityValueError):
            _ = await cost_source_service.request_sync(uuid4(), mock_user_dto, date_from=date_from, date_to=date_to)


class TestFinopsSyncTask:
    def make_task(self, source, action=ModelActions.EXECUTE, **kwargs):
        session = Mock(commit=AsyncMock(), rollback=AsyncMock())
        crud = Mock(refresh=AsyncMock())
        logger = Mock(save_log=AsyncMock(), bulk_logs_operations=[])
        event_sender = Mock(send_event=AsyncMock(), flush=AsyncMock())
        user = Mock(identifier="tester")
        return FinopsSyncTask(session, crud, source, logger, user, event_sender, action, **kwargs)

    @pytest.fixture
    def synced_source(self, mocked_integration):
        source = make_source()
        source.integration = mocked_integration
        source.last_success_at = datetime(2026, 10, 30, tzinfo=UTC)
        return source

    async def test_incremental_sync_stores_each_month(self, synced_source):
        task = self.make_task(synced_source)
        client = Mock(prepare=AsyncMock(), collect=AsyncMock(return_value=[]))
        client_class = Mock(return_value=client, default_backfill_months=12)
        cost_items = Mock(
            replace_window=AsyncMock(return_value=3),
            date_range=AsyncMock(return_value=(None, None)),
            has_rows=AsyncMock(return_value=False),
        )

        with (
            patch("application.finops.sync.task.get_cost_client_class", return_value=client_class),
            patch("application.finops.sync.task.CostItemCRUD", return_value=cost_items),
            patch("application.finops.sync.task.CloudApiManager") as manager,
            patch("application.finops.sync.task.datetime") as mocked_datetime,
        ):
            manager.return_value.get_cloud_credentials = AsyncMock()
            mocked_datetime.now.return_value = datetime(2026, 11, 2, tzinfo=UTC)
            await task.start_pipeline()

        windows = [call.args[1:3] for call in cost_items.replace_window.await_args_list]
        assert windows == [(date(2026, 10, 1), date(2026, 11, 1)), (date(2026, 11, 1), date(2026, 11, 3))]
        assert synced_source.sync_status == SyncStatus.OK
        assert synced_source.last_error is None

    async def test_sync_of_chosen_months(self, synced_source):
        task = self.make_task(synced_source, date_from=date(2026, 9, 1), date_to=date(2026, 10, 1))
        client = Mock(prepare=AsyncMock(), collect=AsyncMock(return_value=[]))
        client_class = Mock(return_value=client, default_backfill_months=12)
        cost_items = Mock(
            replace_window=AsyncMock(return_value=3),
            date_range=AsyncMock(return_value=(None, None)),
            has_rows=AsyncMock(return_value=False),
        )

        with (
            patch("application.finops.sync.task.get_cost_client_class", return_value=client_class),
            patch("application.finops.sync.task.CostItemCRUD", return_value=cost_items),
            patch("application.finops.sync.task.CloudApiManager") as manager,
            patch("application.finops.sync.task.datetime") as mocked_datetime,
        ):
            manager.return_value.get_cloud_credentials = AsyncMock()
            mocked_datetime.now.return_value = datetime(2026, 11, 2, tzinfo=UTC)
            await task.start_pipeline()

        windows = [call.args[1:3] for call in cost_items.replace_window.await_args_list]
        assert windows == [(date(2026, 9, 1), date(2026, 10, 1)), (date(2026, 10, 1), date(2026, 11, 1))]
        client.prepare.assert_awaited_once_with(date(2026, 9, 1), date(2026, 11, 1))

    async def test_first_sync_is_full(self, mocked_integration):
        source = make_source()
        source.integration = mocked_integration
        source.backfill_months = 2
        task = self.make_task(source)
        client_class = Mock(
            return_value=Mock(prepare=AsyncMock(), collect=AsyncMock(return_value=[])), default_backfill_months=12
        )
        cost_items = Mock(
            replace_window=AsyncMock(return_value=0),
            date_range=AsyncMock(return_value=(None, None)),
            has_rows=AsyncMock(return_value=False),
        )

        with (
            patch("application.finops.sync.task.get_cost_client_class", return_value=client_class),
            patch("application.finops.sync.task.CostItemCRUD", return_value=cost_items),
            patch("application.finops.sync.task.CloudApiManager") as manager,
            patch("application.finops.sync.task.datetime") as mocked_datetime,
        ):
            manager.return_value.get_cloud_credentials = AsyncMock()
            mocked_datetime.now.return_value = datetime(2026, 11, 2, tzinfo=UTC)
            await task.start_pipeline()

        assert cost_items.replace_window.await_args_list[0].args[1] == date(2026, 9, 1)
        assert cost_items.replace_window.await_count == 3

    async def test_month_without_costs_keeps_the_stored_costs(self, synced_source):
        task = self.make_task(synced_source)
        client = Mock(prepare=AsyncMock(), collect=AsyncMock(return_value=[]))
        client_class = Mock(return_value=client, default_backfill_months=12)
        cost_items = Mock(
            replace_window=AsyncMock(return_value=0),
            date_range=AsyncMock(return_value=(None, None)),
            has_rows=AsyncMock(return_value=True),
        )

        with (
            patch("application.finops.sync.task.get_cost_client_class", return_value=client_class),
            patch("application.finops.sync.task.CostItemCRUD", return_value=cost_items),
            patch("application.finops.sync.task.CloudApiManager") as manager,
            patch("application.finops.sync.task.datetime") as mocked_datetime,
        ):
            manager.return_value.get_cloud_credentials = AsyncMock()
            mocked_datetime.now.return_value = datetime(2026, 11, 2, tzinfo=UTC)
            await task.start_pipeline()

        cost_items.replace_window.assert_not_awaited()
        assert synced_source.sync_status == SyncStatus.OK

    async def test_make_failed_keeps_error(self, synced_source):
        task = self.make_task(synced_source)
        task.logger.bulk_logs_operations = [Mock(level="error", data="CloudWrongCredentials: denied")]
        await task.make_failed()

        cast(AsyncMock, task.session.rollback).assert_awaited_once()
        assert synced_source.sync_status == SyncStatus.ERROR
        assert synced_source.last_error == "CloudWrongCredentials: denied"
        assert synced_source.last_synced_at is not None

    async def test_disabled_source_is_skipped(self):
        # disabled after its sync was queued: not a failure
        source = make_source(enabled=False)
        source.sync_status, source.last_success_at = SyncStatus.QUEUED, datetime(2026, 10, 30, tzinfo=UTC)
        task = self.make_task(source)

        await task.start_pipeline()

        assert source.sync_status == SyncStatus.OK
        assert source.last_error is None

    async def test_provider_errors_keep_their_message(self, synced_source):
        task = self.make_task(synced_source)
        client = Mock(prepare=AsyncMock(), collect=AsyncMock(side_effect=KeyError("ResultsByTime")))
        client_class = Mock(return_value=client, default_backfill_months=12)

        with (
            patch("application.finops.sync.task.get_cost_client_class", return_value=client_class),
            patch("application.finops.sync.task.CloudApiManager") as manager,
        ):
            manager.return_value.get_cloud_credentials = AsyncMock()
            with pytest.raises(CloudExecutionError, match="KeyError: 'ResultsByTime'"):
                await task.start_pipeline()


class TestEnqueueDueSyncs:
    async def test_disabled_flag(self):
        with (
            patch.object(finops_scheduler, "reload_feature_flags_configs", AsyncMock()),
            patch.object(finops_scheduler, "InfrakitchenConfig", return_value=Mock(finops=False)),
            patch.object(finops_scheduler, "CostSourceCRUD") as crud,
        ):
            assert await finops_scheduler.enqueue_due_syncs() == 0
        crud.assert_not_called()

    async def test_queues_due_sources(self, mock_user_dto):
        session = Mock(commit=AsyncMock(), scalar=AsyncMock(return_value=True))

        @asynccontextmanager
        async def fake_session():
            yield session

        sources = [make_source(), make_source()]
        service = Mock(request_sync=AsyncMock())
        with (
            patch.object(finops_scheduler, "reload_feature_flags_configs", AsyncMock()),
            patch.object(finops_scheduler, "InfrakitchenConfig", return_value=Mock(finops=True)),
            patch.object(finops_scheduler, "get_async_session", fake_session),
            patch.object(finops_scheduler, "CostSourceCRUD") as crud,
            patch.object(finops_scheduler, "get_finops_system_user", AsyncMock(return_value=mock_user_dto)),
            patch.object(finops_scheduler, "get_cost_source_service", return_value=service),
        ):
            crud.return_value.get_due = AsyncMock(return_value=sources)
            assert await finops_scheduler.enqueue_due_syncs() == 2

        assert [call.args[0] for call in service.request_sync.await_args_list] == [s.id for s in sources]
        for call in service.request_sync.await_args_list:
            # after the tasks users wait for, and no audit log entry every few hours per source
            assert call.kwargs["delay_seconds"] == 0
            assert call.kwargs["priority"] == finops_scheduler.FINOPS_SYNC_PRIORITY < 0
            assert call.kwargs["audit"] is False
        session.commit.assert_awaited_once()

    async def test_another_scheduler_holds_the_lock(self):
        session = Mock(commit=AsyncMock(), scalar=AsyncMock(return_value=False))

        @asynccontextmanager
        async def fake_session():
            yield session

        with (
            patch.object(finops_scheduler, "reload_feature_flags_configs", AsyncMock()),
            patch.object(finops_scheduler, "InfrakitchenConfig", return_value=Mock(finops=True)),
            patch.object(finops_scheduler, "get_async_session", fake_session),
            patch.object(finops_scheduler, "CostSourceCRUD") as crud,
        ):
            assert await finops_scheduler.enqueue_due_syncs() == 0
        crud.assert_not_called()

    def test_due_query(self):
        from application.finops.cost_sources.crud import CostSourceCRUD

        session = Mock()
        session.execute = AsyncMock()
        now = datetime(2026, 11, 2, tzinfo=UTC)
        import asyncio

        result = Mock()
        result.unique.return_value.scalars.return_value.all.return_value = []
        session.execute.return_value = result
        _ = asyncio.run(CostSourceCRUD(session).get_due(now))
        sql = str(session.execute.await_args.args[0].compile(dialect=postgresql.dialect()))
        assert "JOIN integrations" in sql
        # skipped while a sync is in the task queue, whatever its stored status
        assert "NOT (EXISTS (SELECT" in sql
        assert "task_queue" in sql
