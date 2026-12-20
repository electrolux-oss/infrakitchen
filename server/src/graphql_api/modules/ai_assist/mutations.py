import logging
import uuid
from datetime import timedelta

import strawberry
from strawberry.types import Info

from application.ai_assist.auth import tool_authorization_for
from application.ai_assist.dependencies import get_ai_assist_service
from application.ai_assist.runner import ai_assist_runner, request_cancel_everywhere
from graphql_api.helpers import IsAuthenticated

from .types import (
    AiAssistMessageType,
    AiAssistSendResult,
    AiAssistTurnType,
    require_ai_assist,
    to_conversation_type,
)

logger = logging.getLogger(__name__)


@strawberry.input
class AiAssistSendInput:
    text: str
    # omitted to start a new conversation, which then needs integration_id
    conversation_id: uuid.UUID | None = None
    integration_id: uuid.UUID | None = None


@strawberry.type
class AiAssistMutation:
    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def send_ai_assist_message(self, info: Info, input: AiAssistSendInput) -> AiAssistSendResult:
        """Send a message and start the AI's response, which streams on `aiAssistStream`."""
        await require_ai_assist(info)
        session = info.context["session"]
        requester = info.context["user"]
        service = get_ai_assist_service(session)

        conversation, turn, message = await service.start_turn(
            requester,
            input.text,
            conversation_id=input.conversation_id,
            integration_id=input.integration_id,
        )
        settings = await service.settings()
        authorization = tool_authorization_for(
            requester,
            info.context["request"].headers.get("authorization"),
            timedelta(seconds=settings.turn_timeout_seconds + 60),
        )
        result = AiAssistSendResult(
            conversation=await to_conversation_type(service, conversation),
            turn=AiAssistTurnType.from_model(turn),
            user_message=AiAssistMessageType.from_model(message),
        )
        # the runner reads the turn in its own session
        await session.commit()
        ai_assist_runner.start(turn.id, authorization)
        return result

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def cancel_ai_assist_turn(self, info: Info, turn_id: uuid.UUID) -> AiAssistTurnType:
        await require_ai_assist(info)
        session = info.context["session"]
        service = get_ai_assist_service(session)
        turn = await service.request_cancel(turn_id, info.context["user"])
        await session.commit()
        if turn.cancel_requested_at is not None and turn.finished_at is None:
            await request_cancel_everywhere(turn.id)
        return AiAssistTurnType.from_model(turn)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_ai_conversation(self, info: Info, id: uuid.UUID) -> bool:
        await require_ai_assist(info)
        session = info.context["session"]
        service = get_ai_assist_service(session)
        active_turn_id = await service.delete_conversation(id, info.context["user"])
        await session.commit()
        if active_turn_id is not None:
            await request_cancel_everywhere(active_turn_id)
        return True
