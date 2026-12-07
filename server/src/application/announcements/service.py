from uuid import UUID

from core.audit_logs.handler import AuditLogHandler
from core.errors import EntityNotFound
from core.users.model import UserDTO

from .crud import AnnouncementCRUD
from .model import AnnouncementDTO
from .schema import AnnouncementInput


class AnnouncementService:
    """Announcements an admin shows to every user; the enabled ones are on every page."""

    def __init__(self, crud: AnnouncementCRUD, audit_log_handler: AuditLogHandler):
        self.crud: AnnouncementCRUD = crud
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def get_all(self) -> list[AnnouncementDTO]:
        return [AnnouncementDTO.model_validate(announcement) for announcement in await self.crud.get_all()]

    async def get_active(self) -> list[AnnouncementDTO]:
        return [AnnouncementDTO.model_validate(announcement) for announcement in await self.crud.get_all(enabled=True)]

    async def create(self, announcement: AnnouncementInput, requester: UserDTO) -> AnnouncementDTO:
        body = announcement.model_dump()
        created = await self.crud.create({**body, "created_by": requester.id, "updated_by": requester.id})
        await self.audit_log_handler.create_log(created.id, requester.id, "create", action_metadata=body)
        return AnnouncementDTO.model_validate(created)

    async def update(
        self, announcement_id: UUID | str, announcement: AnnouncementInput, requester: UserDTO
    ) -> AnnouncementDTO:
        existing = await self.crud.get_by_id(announcement_id)
        if existing is None:
            raise EntityNotFound("Announcement not found")
        body = announcement.model_dump()
        updated = await self.crud.update(existing, {**body, "updated_by": requester.id})
        await self.audit_log_handler.create_log(updated.id, requester.id, "update", action_metadata=body)
        return AnnouncementDTO.model_validate(updated)

    async def delete(self, announcement_id: UUID | str, requester: UserDTO) -> None:
        existing = await self.crud.get_by_id(announcement_id)
        if existing is None:
            raise EntityNotFound("Announcement not found")
        await self.crud.delete(existing)
        await self.audit_log_handler.create_log(
            existing.id, requester.id, "delete", action_metadata={"message": existing.message}
        )
