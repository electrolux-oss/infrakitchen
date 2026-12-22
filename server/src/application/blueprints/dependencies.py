from fastapi import Depends

from application.integrations.dependencies import get_integration_service
from application.resources.crud import ResourceCRUD
from application.workflows.dependencies import get_workflow_service
from core.audit_logs.handler import AuditLogHandler
from core.dependencies import get_db_session
from core.revisions.handler import RevisionHandler
from core.utils.event_sender import EventSender

from .crud import BlueprintCRUD
from .service import BlueprintService

from sqlalchemy.ext.asyncio import AsyncSession


def get_blueprint_service(
    session: AsyncSession = Depends(get_db_session),
) -> BlueprintService:
    revision_handler = RevisionHandler(session=session, entity_name="blueprint")
    event_sender = EventSender(entity_name="blueprint")
    audit_log_handler = AuditLogHandler(session=session, entity_name="blueprint")
    return BlueprintService(
        crud=BlueprintCRUD(session=session),
        workflow_service=get_workflow_service(session=session),
        integration_service=get_integration_service(session=session),
        resource_crud=ResourceCRUD(session=session),
        revision_handler=revision_handler,
        event_sender=event_sender,
        audit_log_handler=audit_log_handler,
    )
