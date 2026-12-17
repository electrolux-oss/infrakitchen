import logging
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from core.audit_logs.handler import AuditLogHandler
from core.constants.model import ModelActions
from core.errors import EntityExistsError, EntityNotFound, EntityValueError, EntityWrongState
from core.users.model import UserDTO
from core.utils.event_sender import EventSender

from ..clients import SUPPORTED_PROVIDERS, parse_settings
from ..constants import SyncStatus
from .crud import CostSourceCRUD
from .model import FinopsCostSource
from .schema import CostSourceCreate, CostSourceResponse, CostSourceUpdate

logger = logging.getLogger(__name__)

# changing one of these changes which costs are synced, so the history is fetched again
RESYNC_FIELDS = ("settings", "account_include", "account_exclude", "backfill_months")


class CostSourceService:
    """Cloud integrations whose costs are synced. The sync itself runs in the worker, see FinopsSyncTask."""

    def __init__(self, crud: CostSourceCRUD, event_sender: EventSender, audit_log_handler: AuditLogHandler):
        self.crud: CostSourceCRUD = crud
        self.event_sender: EventSender = event_sender
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def get_by_id(self, cost_source_id: str | UUID) -> CostSourceResponse | None:
        cost_source = await self.crud.get_by_id(cost_source_id)
        return (await self._responses([cost_source]))[0] if cost_source else None

    async def get_all(self, **kwargs: Any) -> list[CostSourceResponse]:
        return await self._responses(await self.crud.get_all(**kwargs))

    async def _responses(self, sources: list[FinopsCostSource]) -> list[CostSourceResponse]:
        """Responses with the sync status checked against the task queue.

        A source stays marked queued or syncing when its task is cancelled or lost with its worker;
        it is reported with the result of its last sync instead (the scheduler syncs it again).
        """
        responses = [CostSourceResponse.model_validate(source) for source in sources]
        pending = [r.id for r in responses if r.sync_status in (SyncStatus.QUEUED, SyncStatus.IN_PROGRESS)]
        if not pending:
            return responses
        active = await self.crud.with_active_task(pending)
        for response in responses:
            if response.id in pending and response.id not in active:
                if response.last_error:
                    response.sync_status = SyncStatus.ERROR
                elif response.last_success_at:
                    response.sync_status = SyncStatus.OK
                else:
                    response.sync_status = SyncStatus.NEVER
        return responses

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        return await self.crud.count(filter=filter)

    async def create(self, body: CostSourceCreate, requester: UserDTO) -> CostSourceResponse:
        integration = await self.crud.get_integration(body.integration_id)
        if integration is None:
            raise EntityNotFound("Integration not found")
        if integration.integration_type != "cloud" or integration.integration_provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Integration {integration.name} ({integration.integration_provider}) cannot be used as a cost source, "
                f"supported providers: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        if await self.crud.get_by_integration_id(integration.id) is not None:
            raise EntityExistsError(f"Integration {integration.name} is already a cost source")

        settings = parse_settings(integration.integration_provider, body.settings)
        cost_source = await self.crud.create(
            {
                "integration_id": integration.id,
                "provider": integration.integration_provider,
                "enabled": body.enabled,
                "settings": settings.model_dump(),
                "account_include": body.account_include,
                "account_exclude": body.account_exclude,
                "backfill_months": body.backfill_months,
                "sync_status": SyncStatus.NEVER,
                "created_by": requester.id,
            }
        )
        await self.audit_log_handler.create_log(cost_source.id, requester.id, ModelActions.CREATE)
        await self.crud.refresh(cost_source)
        response = CostSourceResponse.model_validate(cost_source)
        await self.event_sender.send_event(response, ModelActions.CREATE)
        if cost_source.enabled:
            # first sync right away, fetching the history
            return await self.request_sync(cost_source.id, requester, full=True)
        return response

    async def update(
        self, cost_source_id: str | UUID, body: CostSourceUpdate, requester: UserDTO
    ) -> CostSourceResponse:
        cost_source = await self._get(cost_source_id)
        changes = body.model_dump(exclude_unset=True)
        if "settings" in changes:
            changes["settings"] = parse_settings(cost_source.provider, changes["settings"]).model_dump()
        changes = {key: value for key, value in changes.items() if getattr(cost_source, key) != value}
        if not changes:
            return CostSourceResponse.model_validate(cost_source)

        cost_source = await self.crud.update(cost_source, changes)
        await self.audit_log_handler.create_log(cost_source.id, requester.id, ModelActions.UPDATE)
        await self.crud.refresh(cost_source)
        response = CostSourceResponse.model_validate(cost_source)
        await self.event_sender.send_event(response, ModelActions.UPDATE)
        if cost_source.enabled and cost_source.last_success_at is not None and changes.keys() & set(RESYNC_FIELDS):
            # the stored costs were synced with the old settings or account filters
            return await self.request_sync(cost_source.id, requester, full=True)
        return response

    async def delete(self, cost_source_id: str | UUID, requester: UserDTO) -> None:
        cost_source = await self._get(cost_source_id)
        response = CostSourceResponse.model_validate(cost_source)
        await self.audit_log_handler.create_log(cost_source.id, requester.id, ModelActions.DELETE)
        # the synced costs are removed by the foreign key cascade
        await self.crud.delete(cost_source)
        await self.event_sender.send_event(response, ModelActions.DELETE)

    async def request_sync(
        self,
        cost_source_id: str | UUID,
        requester: UserDTO,
        full: bool = False,
        date_from: date | None = None,
        date_to: date | None = None,
        delay_seconds: float | None = None,
        priority: int = 0,
        audit: bool = True,
    ) -> CostSourceResponse:
        """Queue a sync; ``full`` refetches the whole backfill period instead of the last two months.

        ``date_from`` and ``date_to`` sync the whole months between them instead.

        ``audit`` is off for the scheduled syncs, their task logs are their record.
        """
        cost_source = await self._get(cost_source_id)
        if not cost_source.enabled:
            raise EntityWrongState("Cost source is disabled")

        extra_metadata: dict[str, str] | None = None
        if date_from or date_to:
            if not (date_from and date_to):
                raise EntityValueError("Both the first and the last month to sync are required")
            if date_from > date_to:
                raise EntityValueError("The first month to sync must not be after the last one")
            if date_to.replace(day=1) > datetime.now(UTC).date().replace(day=1):
                raise EntityValueError("Costs of future months can't be synced")
            extra_metadata = {"date_from": date_from.isoformat(), "date_to": date_to.isoformat()}

        action = ModelActions.RECREATE if full else ModelActions.EXECUTE
        cost_source = await self.crud.update(cost_source, {"sync_status": SyncStatus.QUEUED})
        trace_id, audit_log_id = None, None
        if audit:
            await self.audit_log_handler.create_log(cost_source.id, requester.id, action)
            trace_id, audit_log_id = self.audit_log_handler.trace_id, self.audit_log_handler.audit_log_id
        await self.event_sender.send_task(
            cost_source.id,
            requester=requester,
            action=action,
            trace_id=trace_id,
            audit_log_id=audit_log_id,
            extra_metadata=extra_metadata,
            delay_seconds=delay_seconds,
            priority=priority,
        )
        await self.crud.refresh(cost_source)
        response = CostSourceResponse.model_validate(cost_source)
        await self.event_sender.send_event(response, ModelActions.UPDATE)
        return response

    async def _get(self, cost_source_id: str | UUID) -> FinopsCostSource:
        cost_source = await self.crud.get_by_id(cost_source_id)
        if cost_source is None:
            raise EntityNotFound("Cost source not found")
        return cost_source
