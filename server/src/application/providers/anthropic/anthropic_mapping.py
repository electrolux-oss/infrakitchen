"""Pure conversions between the neutral AI assist types and the Anthropic Messages API."""

import json
from typing import Any

from core.adapters.ai_types import (
    EMPTY_TOOL_RESULT,
    AIContentBlock,
    AIContextBlock,
    AIMessage,
    AIStopReason,
    AITextBlock,
    AIThinkingBlock,
    AIToolCallBlock,
    AIToolResultBlock,
    AIToolSpec,
    AIUsage,
)

PROVIDER_NAME = "anthropic"


def _user_block(block: AIContentBlock) -> dict[str, Any] | None:
    if isinstance(block, (AITextBlock, AIContextBlock)):
        return {"type": "text", "text": block.text} if block.text else None
    if isinstance(block, AIToolResultBlock):
        return {
            "type": "tool_result",
            "tool_use_id": block.tool_call_id,
            "content": block.content or EMPTY_TOOL_RESULT,
            "is_error": block.is_error,
        }
    return None


def _rebuilt_assistant_blocks(message: AIMessage) -> list[dict[str, Any]]:
    """Assistant turn produced by another provider: text and tool calls only, no reasoning."""
    blocks: list[dict[str, Any]] = []
    for block in message.content:
        if isinstance(block, AITextBlock) and block.text:
            blocks.append({"type": "text", "text": block.text})
        elif isinstance(block, AIToolCallBlock):
            blocks.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
    return blocks


def _replayable(block: dict[str, Any]) -> dict[str, Any]:
    """A stored block as the API accepts it back.

    A streamed tool input can be invalid JSON; the API only takes an object as `input`, so it is
    wrapped the way Anthropic recommends (`{"INVALID_JSON": ...}`). The call got an error result.
    """
    if block.get("type") != "tool_use" or isinstance(block.get("input"), dict):
        return block
    raw = block.get("input")
    return {**block, "input": {"INVALID_JSON": raw if isinstance(raw, str) else json.dumps(raw)}}


def to_anthropic_messages(messages: list[AIMessage]) -> list[dict[str, Any]]:
    """Neutral history to Anthropic `messages`.

    Assistant turns this provider produced are replayed from `provider_content` (see `_replayable`
    for the blocks that are changed). Tool messages
    become user messages of `tool_result` blocks. Consecutive messages with the same role are merged,
    which keeps tool results first in the user turn that follows a tool call.
    """
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "assistant":
            role = "assistant"
            if message.provider == PROVIDER_NAME and message.provider_content is not None:
                blocks = [_replayable(block) for block in message.provider_content]
            else:
                blocks = _rebuilt_assistant_blocks(message)
        else:
            role = "user"
            blocks = [converted for block in message.content if (converted := _user_block(block)) is not None]

        if not blocks:
            continue
        if result and result[-1]["role"] == role:
            result[-1]["content"].extend(blocks)
        else:
            result.append({"role": role, "content": list(blocks)})
    return result


def to_anthropic_tool(spec: AIToolSpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "description": spec.description,
        "input_schema": spec.input_schema,
        # tool inputs stream as they are generated; the toolbox validates them before running
        "eager_input_streaming": True,
    }


def from_anthropic_content(blocks: list[dict[str, Any]]) -> list[AIContentBlock]:
    """Neutral blocks of a finished assistant turn."""
    content: list[AIContentBlock] = []
    for block in blocks:
        block_type = block.get("type")
        if block_type == "text":
            text = block.get("text") or ""
            if text:
                content.append(AITextBlock(text=text))
        elif block_type == "thinking":
            text = block.get("thinking") or ""
            if text:
                content.append(AIThinkingBlock(text=text))
        elif block_type == "redacted_thinking":
            content.append(AIThinkingBlock(redacted=True))
        elif block_type == "tool_use":
            raw_input = block.get("input")
            if isinstance(raw_input, str):
                try:
                    raw_input = json.loads(raw_input)
                except ValueError:
                    raw_input = None
            content.append(
                AIToolCallBlock(
                    id=str(block.get("id", "")),
                    name=str(block.get("name", "")),
                    input=raw_input if isinstance(raw_input, dict) else {"__invalid_input__": raw_input},
                )
            )
    return content


def normalize_stop_reason(stop_reason: str | None) -> AIStopReason:
    if stop_reason in ("end_turn", "tool_use", "max_tokens", "pause_turn", "refusal"):
        return stop_reason  # pyright: ignore[reportReturnType]
    if stop_reason == "stop_sequence":
        return "end_turn"
    if stop_reason == "model_context_window_exceeded":
        return "max_tokens"
    return "other"


def to_usage(usage: Any) -> AIUsage:
    if usage is None:
        return AIUsage()
    return AIUsage(
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cache_read_input_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
        cache_creation_input_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
    )
