"""Conversions between stored messages and the neutral AI types."""

from typing import Any

from pydantic import TypeAdapter

from core.adapters.ai_types import AIContentBlock, AIMessage, AIToolCallBlock, AIToolResultBlock

from .model import AiAssistMessage

_blocks_adapter: TypeAdapter[list[AIContentBlock]] = TypeAdapter(list[AIContentBlock])


def parse_blocks(raw: list[dict[str, Any]] | None) -> list[AIContentBlock]:
    return _blocks_adapter.validate_python(raw or [])


def dump_blocks(blocks: list[AIContentBlock]) -> list[dict[str, Any]]:
    return _blocks_adapter.dump_python(blocks, mode="json")


def to_ai_message(row: AiAssistMessage) -> AIMessage:
    return AIMessage(
        role=row.role,  # pyright: ignore[reportArgumentType]
        content=parse_blocks(row.content),
        provider=row.provider,
        model=row.model,
        provider_content=row.provider_content,
    )


def unanswered_tool_calls(messages: list[AIMessage]) -> list[AIToolCallBlock]:
    """Tool calls without a result. Every call needs one before the next model call."""
    answered = {
        block.tool_call_id
        for message in messages
        if message.role == "tool"
        for block in message.content
        if isinstance(block, AIToolResultBlock)
    }
    return [
        call
        for message in messages
        if message.role == "assistant"
        for call in message.tool_calls()
        if call.id not in answered
    ]


def error_results(calls: list[AIToolCallBlock], reason: str) -> list[AIContentBlock]:
    return [
        AIToolResultBlock(tool_call_id=call.id, tool_name=call.name, content=reason, is_error=True) for call in calls
    ]
