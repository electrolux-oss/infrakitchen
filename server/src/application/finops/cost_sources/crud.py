from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from application.integrations.model import Integration
from core.constants.model import ModelStatus
from core.database import evaluate_sqlalchemy_filters, evaluate_sqlalchemy_pagination, evaluate_sqlalchemy_sorting
from core.task_queue.model import TaskQueueItem, TaskQueueStatus
from core.utils.model_tools import is_valid_uuid

from ..constants import ENTITY_NAME
from .model import FinopsCostSource

ACTIVE_TASK_STATUSES = (TaskQueueStatus.QUEUED, TaskQueueStatus.RUNNING)


def has_active_task():
    """A sync of the cost source is waiting in the task queue or running."""
    return exists().where(
        TaskQueueItem.entity == ENTITY_NAME,
        TaskQueueItem.entity_id == FinopsCostSource.id,
        TaskQueueItem.status.in_(ACTIVE_TASK_STATUSES),
    )


class CostSourceCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def get_by_id(self, cost_source_id: str | UUID) -> FinopsCostSource | None:
        if not is_valid_uuid(cost_source_id):
            raise ValueError(f"Invalid UUID: {cost_source_id}")
        result = await self.session.execute(select(FinopsCostSource).where(FinopsCostSource.id == cost_source_id))
        return result.unique().scalar_one_or_none()

    async def get_by_integration_id(self, integration_id: str | UUID) -> FinopsCostSource | None:
        result = await self.session.execute(
            select(FinopsCostSource).where(FinopsCostSource.integration_id == integration_id)
        )
        return result.unique().scalar_one_or_none()

    async def get_integration(self, integration_id: str | UUID) -> Integration | None:
        result = await self.session.execute(select(Integration).where(Integration.id == integration_id))
        return result.unique().scalar_one_or_none()

    async def get_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
    ) -> list[FinopsCostSource]:
        statement = select(FinopsCostSource)
        statement = evaluate_sqlalchemy_filters(FinopsCostSource, statement, filter)
        statement = evaluate_sqlalchemy_sorting(FinopsCostSource, statement, sort or ("created_at", "ASC"))
        statement = evaluate_sqlalchemy_pagination(statement, range)
        result = await self.session.execute(statement)
        return list(result.unique().scalars().all())

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        statement = select(func.count()).select_from(FinopsCostSource)
        statement = evaluate_sqlalchemy_filters(FinopsCostSource, statement, filter)
        result = await self.session.execute(statement)
        return result.scalar_one() or 0

    async def get_due(self, synced_before: datetime) -> list[FinopsCostSource]:
        """Enabled sources of enabled integrations that were not synced since ``synced_before``.

        Sources with a sync in the task queue are skipped; one marked queued or syncing without
        a task (cancelled, or lost with its worker) is due again.
        """
        statement = (
            select(FinopsCostSource)
            .join(Integration, Integration.id == FinopsCostSource.integration_id)
            .where(
                FinopsCostSource.enabled.is_(True),
                Integration.status == ModelStatus.ENABLED,
                or_(FinopsCostSource.last_synced_at.is_(None), FinopsCostSource.last_synced_at < synced_before),
                ~has_active_task(),
            )
        )
        result = await self.session.execute(statement)
        return list(result.unique().scalars().all())

    async def with_active_task(self, cost_source_ids: list[UUID]) -> set[UUID]:
        """Those of ``cost_source_ids`` that have a sync queued or running."""
        if not cost_source_ids:
            return set()
        result = await self.session.execute(
            select(TaskQueueItem.entity_id).where(
                TaskQueueItem.entity == ENTITY_NAME,
                TaskQueueItem.entity_id.in_(cost_source_ids),
                TaskQueueItem.status.in_(ACTIVE_TASK_STATUSES),
            )
        )
        return {entity_id for entity_id in result.scalars().all() if entity_id is not None}

    async def create(self, body: dict[str, Any]) -> FinopsCostSource:
        cost_source = FinopsCostSource(**body)
        self.session.add(cost_source)
        await self.session.flush()
        return cost_source

    async def update(self, cost_source: FinopsCostSource, body: dict[str, Any]) -> FinopsCostSource:
        for key, value in body.items():
            setattr(cost_source, key, value)
        await self.session.flush()
        return cost_source

    async def delete(self, cost_source: FinopsCostSource) -> None:
        await self.session.delete(cost_source)
        await self.session.flush()

    async def refresh(self, cost_source: FinopsCostSource) -> None:
        await self.session.refresh(cost_source)
