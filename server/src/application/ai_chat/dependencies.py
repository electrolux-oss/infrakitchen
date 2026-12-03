from sqlalchemy.ext.asyncio import AsyncSession

from .crud import AiChatCRUD
from .service import AiChatService


def get_ai_chat_service(session: AsyncSession) -> AiChatService:
    return AiChatService(crud=AiChatCRUD(session=session), session=session)
