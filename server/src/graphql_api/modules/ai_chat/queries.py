import uuid

import strawberry
from strawberry.types import Info

from application.ai_chat.dependencies import get_ai_chat_service
from core.adapters.functions import list_ai_models
from graphql_api.helpers import IsAuthenticated

from .types import (
    AiChatMessageType,
    AiConversationType,
    AiModelType,
    require_ai_chat,
    to_conversation_type,
    to_conversation_types,
)

MAX_PAGE_SIZE = 200


@strawberry.type
class AiChatQuery:
    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_conversations(self, info: Info, offset: int = 0, limit: int = 50) -> list[AiConversationType]:
        """The signed-in user's conversations, most recently active first."""
        await require_ai_chat(info)
        service = get_ai_chat_service(info.context["session"])
        conversations = await service.list_conversations(
            info.context["user"], offset=max(0, offset), limit=min(max(1, limit), MAX_PAGE_SIZE)
        )
        # responses whose server went away are listed as interrupted instead of running forever
        _ = await service.expire_stale_turns(conversation_ids=[conversation.id for conversation in conversations])
        return await to_conversation_types(service, conversations)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_conversation(self, info: Info, id: uuid.UUID) -> AiConversationType:
        await require_ai_chat(info)
        service = get_ai_chat_service(info.context["session"])
        conversation = await service.get_conversation(id, info.context["user"])
        # a response whose server went away is shown as interrupted instead of running forever
        _ = await service.expire_stale_turns(conversation_ids=[conversation.id])
        return await to_conversation_type(service, conversation)

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_chat_messages(
        self,
        info: Info,
        conversation_id: uuid.UUID,
        after_seq: int | None = None,
        before_seq: int | None = None,
        limit: int = MAX_PAGE_SIZE,
    ) -> list[AiChatMessageType]:
        """Messages in order. Without `after_seq`, the newest `limit` (before `before_seq`, if given)."""
        await require_ai_chat(info)
        service = get_ai_chat_service(info.context["session"])
        messages = await service.list_messages(
            conversation_id,
            info.context["user"],
            after_seq=after_seq,
            before_seq=before_seq,
            limit=min(max(1, limit), MAX_PAGE_SIZE),
        )
        return [AiChatMessageType.from_model(message) for message in messages]

    @strawberry.field(permission_classes=[IsAuthenticated])
    async def ai_models(self, info: Info, integration_id: uuid.UUID) -> list[AiModelType]:
        """Models the AI integration's credentials can use."""
        await require_ai_chat(info)
        service = get_ai_chat_service(info.context["session"])
        integration = await service.resolve_ai_integration(integration_id, info.context["user"])
        models = await list_ai_models(integration.integration_provider, integration.configuration, integration.id)
        return [AiModelType(id=model.id, display_name=model.display_name) for model in models]
