import logging
import uuid
from datetime import timedelta

import strawberry
from strawberry.types import Info

from application.ai_chat.auth import tool_authorization_for
from application.ai_chat.dependencies import get_ai_chat_service
from application.ai_chat.runner import ai_chat_runner, request_cancel_everywhere
from core.config import Settings
from graphql_api.helpers import IsAuthenticated

from .types import (
    AiChatMessageType,
    AiChatSendResult,
    AiChatTurnType,
    require_ai_chat,
    to_conversation_type,
)

logger = logging.getLogger(__name__)


@strawberry.input
class AiChatSendInput:
    text: str
    # omitted to start a new conversation, which then needs integration_id
    conversation_id: uuid.UUID | None = None
    integration_id: uuid.UUID | None = None
    model: str | None = None


@strawberry.type
class AiChatMutation:
    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def send_ai_chat_message(self, info: Info, input: AiChatSendInput) -> AiChatSendResult:
        """Send a message and start the AI's response, which streams on `aiChatStream`."""
        await require_ai_chat(info)
        session = info.context["session"]
        requester = info.context["user"]
        service = get_ai_chat_service(session)

        conversation, turn, message = await service.start_turn(
            requester,
            input.text,
            conversation_id=input.conversation_id,
            integration_id=input.integration_id,
            model=input.model,
        )
        settings = Settings()
        authorization = tool_authorization_for(
            requester,
            info.context["request"].headers.get("authorization"),
            timedelta(seconds=settings.AI_CHAT_TURN_TIMEOUT_SECONDS + 60),
        )
        result = AiChatSendResult(
            conversation=await to_conversation_type(service, conversation),
            turn=AiChatTurnType.from_model(turn),
            user_message=AiChatMessageType.from_model(message),
        )
        # the runner reads the turn in its own session
        await session.commit()
        ai_chat_runner.start(turn.id, authorization)
        return result

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def cancel_ai_chat_turn(self, info: Info, turn_id: uuid.UUID) -> AiChatTurnType:
        await require_ai_chat(info)
        session = info.context["session"]
        service = get_ai_chat_service(session)
        turn = await service.request_cancel(turn_id, info.context["user"])
        await session.commit()
        if turn.cancel_requested_at is not None and turn.finished_at is None:
            await request_cancel_everywhere(turn.id)
        return AiChatTurnType.from_model(turn)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_ai_conversation(self, info: Info, id: uuid.UUID) -> bool:
        await require_ai_chat(info)
        session = info.context["session"]
        service = get_ai_chat_service(session)
        active_turn_id = await service.delete_conversation(id, info.context["user"])
        await session.commit()
        if active_turn_id is not None:
            await request_cancel_everywhere(active_turn_id)
        return True
