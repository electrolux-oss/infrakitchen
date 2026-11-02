from sqlalchemy.ext.asyncio import AsyncSession

from core.audit_logs.handler import AuditLogHandler
from core.utils.event_sender import EventSender

from ..constants import ENTITY_NAME
from .crud import CostSourceCRUD
from .service import CostSourceService


def get_cost_source_service(session: AsyncSession) -> CostSourceService:
    return CostSourceService(
        crud=CostSourceCRUD(session=session),
        event_sender=EventSender(entity_name=ENTITY_NAME),
        audit_log_handler=AuditLogHandler(session=session, entity_name=ENTITY_NAME),
    )
