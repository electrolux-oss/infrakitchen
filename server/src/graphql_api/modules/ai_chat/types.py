import uuid
from datetime import datetime
from typing import Any, cast

import strawberry
from strawberry.scalars import JSON
from strawberry.types import Info

from application.ai_chat.model import ACTIVE_TURN_STATUSES, AiChatMessage, AiChatTurn, AiConversation
from application.ai_chat.service import AiChatService
from core.config import InfrakitchenConfig
from core.errors import AccessDenied
from graphql_api.helpers import check_api_permission


async def require_ai_chat(info: Info) -> None:
    """AI chat is on and the user may use it."""
    if InfrakitchenConfig().ai_chat is False:
        raise AccessDenied("AI chat is disabled")
    await check_api_permission(info, "ai_chat", ["read"])


@strawberry.type
class AiChatTurnType:
    id: uuid.UUID
    conversation_id: uuid.UUID
    status: str
    stop_reason: str | None
    error: str | None
    usage: JSON
    model: str
    finished_at: datetime | None

    @classmethod
    def from_model(cls, turn: AiChatTurn) -> "AiChatTurnType":
        return cls(
            id=turn.id,
            conversation_id=turn.conversation_id,
            status=turn.status,
            stop_reason=turn.stop_reason,
            error=turn.error,
            usage=cast(JSON, cast(object, turn.usage or {})),
            model=turn.model,
            finished_at=turn.finished_at,
        )


@strawberry.type
class AiChatIntegrationType:
    id: uuid.UUID
    name: str
    integration_provider: str


@strawberry.type
class AiConversationType:
    id: uuid.UUID
    title: str
    integration_id: uuid.UUID | None
    integration: AiChatIntegrationType | None
    created_at: datetime
    updated_at: datetime
    active_turn: AiChatTurnType | None
    # the most recent response, running or finished: how it ended, its usage
    latest_turn: AiChatTurnType | None


@strawberry.type
class AiChatMessageType:
    """A stored step of a conversation. `content` holds the provider-neutral blocks."""

    id: uuid.UUID
    seq: int
    conversation_id: uuid.UUID
    turn_id: uuid.UUID
    role: str
    content: JSON
    model: str | None
    stop_reason: str | None
    usage: JSON | None
    created_at: datetime

    @classmethod
    def from_model(cls, message: AiChatMessage) -> "AiChatMessageType":
        # provider_content (the provider's raw blocks) is deliberately not exposed
        return cls(
            id=message.id,
            seq=message.seq,
            conversation_id=message.conversation_id,
            turn_id=message.turn_id,
            role=message.role,
            content=cast(JSON, cast(object, message.content or [])),
            model=message.model,
            stop_reason=message.stop_reason,
            usage=cast(JSON | None, cast(object, message.usage)),
            created_at=message.created_at,
        )


@strawberry.type
class AiChatSendResult:
    conversation: AiConversationType
    turn: AiChatTurnType
    user_message: AiChatMessageType


@strawberry.type
class AiChatStreamEvent:
    """Progress of a response. `type` is one of turn_started, block_start, delta, reset, notice,
    tool_started, tool_finished, message_saved, turn_finished."""

    type: str
    seq: int
    conversation_id: str
    turn_id: str
    step: int | None = None
    block_index: int | None = None
    kind: str | None = None
    text: str | None = None
    tool_call_id: str | None = None
    tool_name: str | None = None
    is_error: bool | None = None
    # block_start of a tool call: whether the tool only reads
    read_only: bool | None = None
    status: str | None = None
    stop_reason: str | None = None
    error: str | None = None
    level: str | None = None
    entities: JSON | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "AiChatStreamEvent":
        fields = {name: payload.get(name) for name in cls.__annotations__ if name in payload}
        return cls(**fields)  # pyright: ignore[reportArgumentType]


async def to_conversation_types(
    service: AiChatService, conversations: list[AiConversation]
) -> list[AiConversationType]:
    latest_turns = await service.get_latest_turns([conversation.id for conversation in conversations])
    integrations = await service.get_integrations(
        {conversation.integration_id for conversation in conversations if conversation.integration_id is not None}
    )

    types: list[AiConversationType] = []
    for conversation in conversations:
        integration = integrations.get(conversation.integration_id) if conversation.integration_id else None
        latest = latest_turns.get(conversation.id)
        # only one response runs at a time, and it is the latest
        turn = latest if latest is not None and latest.status in ACTIVE_TURN_STATUSES else None
        types.append(
            AiConversationType(
                id=conversation.id,
                title=conversation.title,
                integration_id=conversation.integration_id,
                integration=AiChatIntegrationType(
                    id=integration.id, name=integration.name, integration_provider=integration.integration_provider
                )
                if integration
                else None,
                created_at=conversation.created_at,
                updated_at=conversation.updated_at,
                active_turn=AiChatTurnType.from_model(turn) if turn else None,
                latest_turn=AiChatTurnType.from_model(latest) if latest else None,
            )
        )
    return types


async def to_conversation_type(service: AiChatService, conversation: AiConversation) -> AiConversationType:
    return (await to_conversation_types(service, [conversation]))[0]
