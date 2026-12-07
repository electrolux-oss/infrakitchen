from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .model import GeneralSettings


class GeneralSettingsCRUD:
    """The global settings: one row per setting, identified by its key."""

    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def get_by_key(self, key: str) -> GeneralSettings | None:
        return await self.session.get(GeneralSettings, key)

    async def upsert(self, values: dict[str, Any], updated_by: UUID | None) -> None:
        """Save key -> value settings, creating the rows that do not exist yet."""
        if not values:
            return
        stmt = insert(GeneralSettings).values(
            [{"key": key, "value": value, "updated_by": updated_by} for key, value in values.items()]
        )
        # ON CONFLICT keeps this safe when two admins save at the same time
        stmt = stmt.on_conflict_do_update(
            index_elements=[GeneralSettings.key],
            set_={"value": stmt.excluded.value, "updated_by": stmt.excluded.updated_by, "updated_at": func.now()},
        )
        _ = await self.session.execute(stmt)
