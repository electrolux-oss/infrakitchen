import logging
import uuid
from collections.abc import AsyncGenerator

import strawberry
from strawberry.types import Info

import core.pubsub as pubsub
from application.ai_assist.crud import AiAssistCRUD
from core.config import InfrakitchenConfig
from core.dependencies import get_async_session
from core.users.accounts import primary_user_id
from graphql_api.helpers import authenticate_subscription, check_api_permission

from .types import AiAssistStreamEvent

logger = logging.getLogger(__name__)


@strawberry.type
class AiAssistSubscription:
    @strawberry.subscription
    async def ai_assist_stream(
        self, info: Info, conversation_id: uuid.UUID
    ) -> AsyncGenerator[AiAssistStreamEvent, None]:
        """Progress of the AI's responses in a conversation, while they run.

        Events are display-only and can be lost: on `message_saved`, `turn_finished` or a gap in `seq`
        the client reloads the stored messages.
        """
        config = InfrakitchenConfig()
        if config.websocket is False:
            raise PermissionError("WebSocket subscriptions are disabled")
        if config.ai_assist is False:
            raise PermissionError("AI Assist is disabled")

        user = await authenticate_subscription(info)
        if user.deactivated is True:
            raise PermissionError("User account is deactivated")
        await check_api_permission(info, "ai_assist", ["read"])

        async with get_async_session() as session:
            conversation = await AiAssistCRUD(session).get_conversation(conversation_id, primary_user_id(user))
        if conversation is None:
            raise PermissionError("Conversation not found")

        topic = pubsub.ai_assist_topic(conversation_id)
        async with pubsub.hub.subscribe(topic) as events:
            async for event in events:
                yield AiAssistStreamEvent.from_payload(event)
