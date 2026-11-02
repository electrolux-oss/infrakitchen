"""Queues cost syncs for the cost sources that are due, run by the scheduler process."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import InfrakitchenConfig, Settings
from core.dependencies import get_async_session
from core.feature_flags.feature_flag_manager import reload_feature_flags_configs
from core.users.model import UserDTO
from core.users.system import get_or_create_system_user

from ..cost_sources.crud import CostSourceCRUD
from ..cost_sources.dependencies import get_cost_source_service

logger = logging.getLogger(__name__)

FINOPS_SYSTEM_USER_IDENTIFIER = "finops_system"
# two scheduler replicas must not queue the same syncs
FINOPS_SCHEDULER_LOCK = "finops_sync_scheduler"
# scheduled syncs run after the tasks users wait for (priority 0), like drift checks
FINOPS_SYNC_PRIORITY = -1


async def get_finops_system_user(session: AsyncSession) -> UserDTO:
    """The user that owns scheduled cost syncs; it has no auth provider, so nobody can log in as it."""
    return await get_or_create_system_user(
        session,
        identifier=FINOPS_SYSTEM_USER_IDENTIFIER,
        first_name="FinOps",
        last_name="Sync",
        display_name="FinOps sync (system)",
        description="Runs the scheduled cost syncs",
    )


async def enqueue_due_syncs() -> int:
    """Queue a sync for every enabled cost source not synced within FINOPS_SYNC_INTERVAL_HOURS."""
    # the scheduler process does not get flag change events, read the flags from the DB
    await reload_feature_flags_configs()
    if not InfrakitchenConfig().finops:
        return 0

    synced_before = datetime.now(UTC) - timedelta(hours=Settings().FINOPS_SYNC_INTERVAL_HOURS)

    async with get_async_session() as session:
        # held until the commit below, after the syncs were queued
        locked = await session.scalar(select(func.pg_try_advisory_xact_lock(func.hashtext(FINOPS_SCHEDULER_LOCK))))
        if not locked:
            logger.info("Cost syncs are being queued by another scheduler")
            return 0

        due = await CostSourceCRUD(session).get_due(synced_before=synced_before)
        if not due:
            return 0

        system_user = await get_finops_system_user(session)
        service = get_cost_source_service(session)
        for source in due:
            # nobody waits to cancel a scheduled sync; the task logs are its record, not the audit log
            _ = await service.request_sync(
                source.id,
                requester=system_user,
                delay_seconds=0,
                priority=FINOPS_SYNC_PRIORITY,
                audit=False,
            )
        # also writes the queued tasks (EventFlushingSession)
        await session.commit()

    logger.info(f"Queued cost sync for {len(due)} cost source(s)")
    return len(due)
