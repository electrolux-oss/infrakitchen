import logging
import tempfile
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession

from application.integrations.model import IntegrationDTO
from application.tools.cloud_api_manager import CloudApiManager
from core.constants.model import ModelActions
from core.custom_entity_log_controller import EntityLogger
from core.errors import CannotProceed, CloudExecutionError, CloudWrongCredentials
from core.users.model import UserDTO
from core.utils.event_sender import EventSender

from ..clients import CostClient, get_cost_client_class, parse_settings
from ..constants import ENTITY_NAME, SyncStatus
from ..cost_items.crud import CostItemCRUD
from ..cost_items.schema import CostRow
from ..cost_sources.crud import CostSourceCRUD
from ..cost_sources.model import FinopsCostSource
from ..cost_sources.schema import CostSourceResponse
from .window import month_chunks, months_window, sync_window

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 2000
# errors the worker reports with their message; anything else a client raises is wrapped in one
PROVIDER_ERRORS = (CannotProceed, CloudExecutionError, CloudWrongCredentials)


class FinopsSyncTask:
    """Fetches the costs of a cost source from its provider and stores them.

    ``execute`` refetches the previous and the current month, ``recreate`` the whole backfill period.
    The first sync of a source is always a full one. Every month is stored in its own transaction,
    so a failure keeps the months already synced.
    """

    def __init__(
        self,
        session: AsyncSession,
        crud: CostSourceCRUD,
        finops_cost_source_instance: FinopsCostSource,
        logger: EntityLogger,
        user: UserDTO,
        event_sender: EventSender,
        action: ModelActions,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> None:
        self.session: AsyncSession = session
        self.crud: CostSourceCRUD = crud
        # named <entity>_instance for the worker's notifications
        self.finops_cost_source_instance: FinopsCostSource = finops_cost_source_instance
        self.logger: EntityLogger = logger
        self.user: UserDTO = user
        self.event_sender: EventSender = event_sender
        self.action: ModelActions = action
        # the months to sync instead of the default window
        self.date_from: date | None = date_from
        self.date_to: date | None = date_to

    async def start_pipeline(self) -> None:
        if self.action not in (ModelActions.EXECUTE, ModelActions.RECREATE):
            raise CannotProceed(f"Unknown action: {self.action}")

        source = self.finops_cost_source_instance
        if not source.enabled:
            # disabled after the sync was queued: nothing failed, keep the result of the last sync
            self.logger.info("Cost source is disabled, sync skipped")
            await self.change_status(self.last_result_status())
            return

        client_class = get_cost_client_class(source.provider)
        if client_class is None:
            raise CannotProceed(f"Cost sync for {source.provider} is not supported")

        full = self.action == ModelActions.RECREATE or source.last_success_at is None
        if self.date_from and self.date_to:
            kind = "custom months"
        else:
            kind = "backfill period" if full else "recent months"
        self.logger.add_log_header(f"User: {self.user.identifier} Sync: {kind}")
        await self.change_status(SyncStatus.IN_PROGRESS)

        integration = IntegrationDTO.model_validate(source.integration)
        backfill_months = source.backfill_months or client_class.default_backfill_months
        today = datetime.now(UTC).date()
        if self.date_from and self.date_to:
            start, end = months_window(self.date_from, self.date_to, today)
            self.logger.info(f"Cost sync of the months {self.date_from:%Y-%m} to {self.date_to:%Y-%m}")
        else:
            start, end = sync_window(today, backfill_months, full)
            self.logger.info(f"{'Full' if full else 'Incremental'} cost sync from {start} to {end}")

        cost_items = CostItemCRUD(self.session)
        environment_variables: dict[str, str] = {}
        with tempfile.TemporaryDirectory(prefix="finops-") as workspace_root:
            # the GCP adapter writes its credentials file into the workspace
            cloud_api_manager = CloudApiManager(
                model_instance=source, logger=self.logger, workspace_root=workspace_root
            )
            await cloud_api_manager.get_cloud_credentials(integration, environment_variables)

            client = client_class(
                integration=integration,
                settings=parse_settings(source.provider, source.settings),
                environment_variables=environment_variables,
                logger=self.logger,
                account_include=source.account_include,
                account_exclude=source.account_exclude,
            )
            total = 0
            await self.prepare(client, start, end)
            for chunk_start, chunk_end in month_chunks(start, end):
                rows = await self.collect(client, chunk_start, chunk_end)
                if not rows and await cost_items.has_rows(source.id, chunk_start, chunk_end):
                    # the provider may no longer return a month it returned before, keep what is stored
                    self.logger.warning(
                        f"The provider returned no costs for {chunk_start:%Y-%m}, the stored costs are kept"
                    )
                    continue
                stored = await cost_items.replace_window(source.id, chunk_start, chunk_end, rows)
                await self.session.commit()
                total += stored
                self.logger.info(f"Stored {stored} cost rows for {chunk_start:%Y-%m}")

        data_from, data_to = await cost_items.date_range(source.id)
        source.data_from = data_from
        source.data_to = data_to
        source.last_success_at = datetime.now(UTC)
        source.last_error = None
        self.logger.info(f"Cost sync finished, {total} rows stored")
        await self.change_status(SyncStatus.OK)

    async def prepare(self, client: CostClient[Any], start: date, end: date) -> None:
        try:
            await client.prepare(start, end)
        except PROVIDER_ERRORS:
            raise
        except Exception as e:
            raise CloudExecutionError(f"{type(e).__name__}: {e}") from e

    async def collect(self, client: CostClient[Any], start: date, end: date) -> list[CostRow]:
        """The client's rows, its failures raised as task errors so their message is the sync's ``last_error``."""
        try:
            return await client.collect(start, end)
        except PROVIDER_ERRORS:
            raise
        except Exception as e:
            raise CloudExecutionError(f"{type(e).__name__}: {e}") from e

    def last_result_status(self) -> SyncStatus:
        source = self.finops_cost_source_instance
        if source.last_error:
            return SyncStatus.ERROR
        return SyncStatus.OK if source.last_success_at else SyncStatus.NEVER

    async def change_status(self, status: SyncStatus, error: str | None = None) -> None:
        source = self.finops_cost_source_instance
        source.sync_status = status
        if status in (SyncStatus.OK, SyncStatus.ERROR):
            source.last_synced_at = datetime.now(UTC)
        if error is not None:
            source.last_error = error[:MAX_ERROR_LENGTH]
        await self.logger.save_log()
        await self.session.commit()
        await self.crud.refresh(source)
        await self.event_sender.send_event(CostSourceResponse.model_validate(source), ModelActions.UPDATE)
        try:
            await self.event_sender.flush()
        except Exception as e:
            # the status is committed already, a lost UI event must not fail the task
            logger.warning(f"Failed to publish status event for cost source {source.id}: {e}")

    async def make_failed(self) -> None:
        # drop the unfinished month, the transaction may be broken by the failure
        await self.session.rollback()
        try:
            await self.crud.refresh(self.finops_cost_source_instance)
        except InvalidRequestError:
            # the cost source was deleted while it synced
            logger.info(f"Cost source {self.logger.entity_id} no longer exists, its failed sync is not recorded")
            return
        await self.change_status(SyncStatus.ERROR, error=self.logger_last_error())

    def logger_last_error(self) -> str:
        for line in reversed(self.logger.bulk_logs_operations):
            if getattr(line, "level", "") == "error":
                return str(getattr(line, "data", ""))
        return "Cost sync failed, see the logs"


async def get_finops_sync_task(
    session: AsyncSession,
    obj_id: UUID,
    user: UserDTO,
    action: ModelActions,
    trace_id: str | None = None,
    audit_log_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> FinopsSyncTask:
    crud = CostSourceCRUD(session=session)
    cost_source = await crud.get_by_id(obj_id)
    if cost_source is None:
        raise CannotProceed(f"Cost source {obj_id} not found")

    return FinopsSyncTask(
        session=session,
        crud=crud,
        finops_cost_source_instance=cost_source,
        logger=EntityLogger(
            entity_name=ENTITY_NAME,
            entity_id=cost_source.id,
            trace_id=trace_id,
            audit_log_id=audit_log_id,
        ),
        user=user,
        event_sender=EventSender(entity_name=ENTITY_NAME),
        action=action,
        date_from=date_from,
        date_to=date_to,
    )
