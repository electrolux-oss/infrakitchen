import uuid
from datetime import UTC, datetime

import strawberry
from strawberry.types import Info

from application.ai_assist.dependencies import get_ai_assist_service
from core.config import InfrakitchenConfig
from core.errors import AccessDenied
from graphql_api.helpers import IsAuthenticated

from .types import (
    AiAssistMessageType,
    AiConversationType,
    AiUsageDayType,
    AiUsageRowType,
    AiUsageType,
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
    async def ai_assist_usage(self, info: Info, start: datetime, end: datetime) -> AiUsageType:
        """Who used how much AI Assist in the range. For those who set up AI integrations, as the bill is shared."""
        if InfrakitchenConfig().ai_assist is False:
            raise AccessDenied("AI Assist is disabled")
        service = get_ai_assist_service(info.context["session"])
        by_user, by_day = await service.usage(info.context["user"], start, end)
        return AiUsageType(
            rows=[
                AiUsageRowType(
                    user_id=row.user_id,
                    user_name=row.user_display_name or row.user_identifier,
                    integration_id=row.integration_id,
                    integration_name=row.integration_name,
                    provider=row.provider,
                    model=row.model,
                    responses=row.responses,
                    errors=row.errors,
                    input_tokens=row.input_tokens,
                    output_tokens=row.output_tokens,
                    cache_read_tokens=row.cache_read_tokens,
                    cache_write_tokens=row.cache_write_tokens,
                    tool_calls=row.tool_calls,
                    write_calls=row.write_calls,
                )
                for row in by_user
            ],
            days=[
                AiUsageDayType(
                    day=datetime(row.day.year, row.day.month, row.day.day, tzinfo=UTC),
                    responses=row.responses,
                    input_tokens=row.input_tokens,
                    output_tokens=row.output_tokens,
                )
                for row in by_day
            ],
        )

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
