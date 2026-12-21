from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.audit_logs.handler import AuditLogHandler
from core.constants.model import ModelActions
from core.errors import EntityNotFound
from core.users.model import UserDTO

from ..constants import ANNOTATION_ENTITY_NAME
from .model import FinopsAnnotation
from .schema import AnnotationCreate, AnnotationResponse, AnnotationUpdate


def to_response(annotation: FinopsAnnotation) -> AnnotationResponse:
    response = AnnotationResponse.model_validate(annotation)
    if annotation.creator is not None:
        response.created_by_identifier = annotation.creator.identifier
    return response


class AnnotationService:
    def __init__(self, session: AsyncSession, audit_log_handler: AuditLogHandler):
        self.session: AsyncSession = session
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def list(self, date_from: date | None = None, date_to: date | None = None) -> list[AnnotationResponse]:
        statement = select(FinopsAnnotation).order_by(
            FinopsAnnotation.annotation_date.desc(), FinopsAnnotation.created_at.desc()
        )
        if date_from is not None:
            statement = statement.where(FinopsAnnotation.annotation_date >= date_from)
        if date_to is not None:
            statement = statement.where(FinopsAnnotation.annotation_date <= date_to)
        result = await self.session.execute(statement)
        return [to_response(item) for item in result.scalars().all()]

    async def _get(self, annotation_id: UUID) -> FinopsAnnotation:
        annotation = await self.session.get(FinopsAnnotation, annotation_id)
        if annotation is None:
            raise EntityNotFound("Annotation not found")
        return annotation

    async def create(self, body: AnnotationCreate, requester: UserDTO) -> AnnotationResponse:
        annotation = FinopsAnnotation(**body.model_dump(), created_by=requester.id)
        self.session.add(annotation)
        await self.session.flush()
        await self.audit_log_handler.create_log(annotation.id, requester.id, ModelActions.CREATE)
        await self.session.refresh(annotation)
        await self.session.refresh(annotation, ["creator"])
        return to_response(annotation)

    async def update(self, annotation_id: UUID, body: AnnotationUpdate, requester: UserDTO) -> AnnotationResponse:
        annotation = await self._get(annotation_id)
        for key, value in body.model_dump().items():
            setattr(annotation, key, value)
        await self.session.flush()
        await self.audit_log_handler.create_log(annotation.id, requester.id, ModelActions.UPDATE)
        await self.session.refresh(annotation)
        await self.session.refresh(annotation, ["creator"])
        return to_response(annotation)

    async def delete(self, annotation_id: UUID, requester: UserDTO) -> None:
        annotation = await self._get(annotation_id)
        await self.audit_log_handler.create_log(annotation.id, requester.id, ModelActions.DELETE)
        await self.session.delete(annotation)
        await self.session.flush()


def get_annotation_service(session: AsyncSession) -> AnnotationService:
    return AnnotationService(
        session=session, audit_log_handler=AuditLogHandler(session=session, entity_name=ANNOTATION_ENTITY_NAME)
    )
