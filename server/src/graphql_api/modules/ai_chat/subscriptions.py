import logging
import uuid
from collections.abc import AsyncGenerator

import strawberry
from strawberry.types import Info

import core.pubsub as pubsub
from application.ai_chat.crud import AiChatCRUD
from core.config import InfrakitchenConfig
from core.dependencies import get_async_session
from core.users.accounts import primary_user_id
from graphql_api.helpers import authenticate_subscription, check_api_permission

from .types import AiChatStreamEvent

logger = logging.getLogger(__name__)


@strawberry.type
class AiChatSubscription:
    @strawberry.subscription
    async def ai_chat_stream(self, info: Info, conversation_id: uuid.UUID) -> AsyncGenerator[AiChatStreamEvent, None]:
        """Progress of the AI's responses in a conversation, while they run.

        Events are display-only and can be lost: on `message_saved`, `turn_finished` or a gap in `seq`
        the client reloads the stored messages.
        """
        config = InfrakitchenConfig()
        if config.websocket is False:
            raise PermissionError("WebSocket subscriptions are disabled")
        if config.ai_chat is False:
            raise PermissionError("AI chat is disabled")

        user = await authenticate_subscription(info)
        if user.deactivated is True:
            raise PermissionError("User account is deactivated")
        await check_api_permission(info, "ai_chat", ["read"])

        async with get_async_session() as session:
            conversation = await AiChatCRUD(session).get_conversation(conversation_id, primary_user_id(user))
        if conversation is None:
            raise PermissionError("Conversation not found")

        topic = pubsub.ai_chat_topic(conversation_id)
        async with pubsub.hub.subscribe(topic) as events:
            async for event in events:
                yield AiChatStreamEvent.from_payload(event)
