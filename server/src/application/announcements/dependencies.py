from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.audit_logs.handler import AuditLogHandler
from core.dependencies import get_db_session

from .crud import AnnouncementCRUD
from .service import AnnouncementService


def get_announcement_service(session: AsyncSession = Depends(get_db_session)) -> AnnouncementService:
    return AnnouncementService(
        crud=AnnouncementCRUD(session=session),
        audit_log_handler=AuditLogHandler(session=session, entity_name="announcement"),
    )
