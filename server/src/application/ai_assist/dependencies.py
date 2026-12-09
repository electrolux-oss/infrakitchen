from sqlalchemy.ext.asyncio import AsyncSession

from application.general_settings.dependencies import get_ai_assist_settings_service
from application.integrations.crud import IntegrationCRUD

from .crud import AiAssistCRUD
from .service import AiAssistService


def get_ai_assist_service(session: AsyncSession) -> AiAssistService:
    return AiAssistService(
        crud=AiAssistCRUD(session=session),
        integration_crud=IntegrationCRUD(session=session),
        session=session,
        settings_service=get_ai_assist_settings_service(session),
    )
