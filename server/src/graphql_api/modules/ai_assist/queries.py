import uuid

import strawberry
from strawberry.types import Info

from application.ai_assist.dependencies import get_ai_assist_service
from graphql_api.helpers import IsAuthenticated

from .types import (
    AiAssistMessageType,
    AiConversationType,
    require_ai_assist,
    to_conversation_type,
    to_conversation_types,
)

MAX_PAGE_SIZE = 200


@strawberry.type
class AiAssistQuery:
    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_conversations(self, info: Info, offset: int = 0, limit: int = 50) -> list[AiConversationType]:
        """The signed-in user's conversations, most recently active first."""
        await require_ai_assist(info)
        service = get_ai_assist_service(info.context["session"])
        conversations = await service.list_conversations(
            info.context["user"], offset=max(0, offset), limit=min(max(1, limit), MAX_PAGE_SIZE)
        )
        # responses whose server went away are listed as interrupted instead of running forever
        _ = await service.expire_stale_turns(conversation_ids=[conversation.id for conversation in conversations])
        return await to_conversation_types(service, conversations)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_conversation(self, info: Info, id: uuid.UUID) -> AiConversationType:
        await require_ai_assist(info)
        service = get_ai_assist_service(info.context["session"])
        conversation = await service.get_conversation(id, info.context["user"])
        _ = await service.expire_stale_turns(conversation_ids=[conversation.id])
        return await to_conversation_type(service, conversation)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_assist_messages(
        self,
        info: Info,
        conversation_id: uuid.UUID,
        after_seq: int | None = None,
        limit: int = MAX_PAGE_SIZE,
    ) -> list[AiAssistMessageType]:
        """Messages in order, at most `limit` after `after_seq`."""
        await require_ai_assist(info)
        service = get_ai_assist_service(info.context["session"])
        messages = await service.list_messages(
            conversation_id,
            info.context["user"],
            after_seq=after_seq,
            limit=min(max(1, limit), MAX_PAGE_SIZE),
        )
        return [AiAssistMessageType.from_model(message) for message in messages]
