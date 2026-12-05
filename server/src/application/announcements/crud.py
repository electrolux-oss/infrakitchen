from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .model import Announcement


class AnnouncementCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def get_by_id(self, announcement_id: UUID | str) -> Announcement | None:
        return await self.session.get(Announcement, announcement_id)

    async def get_all(self, enabled: bool | None = None) -> list[Announcement]:
        """Announcements, newest first; only enabled or disabled ones when given."""
        statement = select(Announcement).order_by(Announcement.created_at.desc())
        if enabled is not None:
            statement = statement.where(Announcement.enabled == enabled)
        return list(await self.session.scalars(statement))

    async def create(self, body: dict[str, Any]) -> Announcement:
        announcement = Announcement(**body)
        self.session.add(announcement)
        await self.session.flush()
        await self.session.refresh(announcement)
        return announcement

    async def update(self, announcement: Announcement, body: dict[str, Any]) -> Announcement:
        for key, value in body.items():
            setattr(announcement, key, value)
        await self.session.flush()
        await self.session.refresh(announcement)
        return announcement

    async def delete(self, announcement: Announcement) -> None:
        await self.session.delete(announcement)
        await self.session.flush()
