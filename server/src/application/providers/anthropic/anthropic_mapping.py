"""Pure conversions between the neutral AI chat types and the Anthropic Messages API."""

import json
from typing import Any

from core.adapters.ai_types import (
    AIContentBlock,
    AIContextBlock,
    AIMessage,
    AINoticeBlock,
    AIStopReason,
    AITextBlock,
    AIThinkingBlock,
    AIToolCallBlock,
    AIToolResultBlock,
    AIToolSpec,
    AIUsage,
)

PROVIDER_NAME = "anthropic"

# blocks that are omitted on replay when they come before the last `fallback` block
_PRE_FALLBACK_OMITTED = {"thinking", "redacted_thinking", "tool_use"}
# block types the neutral format understands; anything else before the fallback boundary is model-internal
_KNOWN_BLOCK_TYPES = {"text", "thinking", "redacted_thinking", "tool_use", "fallback", "server_tool_use"}


def _last_fallback_index(blocks: list[dict[str, Any]]) -> int:
    for index in range(len(blocks) - 1, -1, -1):
        if blocks[index].get("type") == "fallback":
            return index
    return -1


def echo_filter(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Blocks of a stored assistant turn as they must be sent back.

    After a mid-output fallback, reasoning and tool calls of the declined model (before the last
    `fallback` block) are omitted, as are unpaired server tool calls and unknown internal blocks.
    The `fallback` block stays where it was. Everything else is replayed unchanged.
    """
    boundary = _last_fallback_index(blocks)
    if boundary < 0:
        return list(blocks)

    paired_server_tool_ids = {
        block.get("tool_use_id") for block in blocks[:boundary] if str(block.get("type", "")).endswith("_tool_result")
    }
    result: list[dict[str, Any]] = []
    for index, block in enumerate(blocks):
        block_type = block.get("type", "")
        if index < boundary:
            if block_type in _PRE_FALLBACK_OMITTED:
                continue
            if block_type == "server_tool_use" and block.get("id") not in paired_server_tool_ids:
                continue
            if block_type not in _KNOWN_BLOCK_TYPES and not block_type.endswith("_tool_result"):
                continue
        result.append(block)
    return result


def _user_block(block: AIContentBlock) -> dict[str, Any] | None:
    if isinstance(block, (AITextBlock, AIContextBlock)):
        return {"type": "text", "text": block.text} if block.text else None
    if isinstance(block, AIToolResultBlock):
        return {
            "type": "tool_result",
            "tool_use_id": block.tool_call_id,
            "content": block.content or "(empty result)",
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


def to_anthropic_messages(messages: list[AIMessage]) -> list[dict[str, Any]]:
    """Neutral history to Anthropic `messages`.

    Assistant turns this provider produced are replayed from `provider_content` exactly. Tool messages
    become user messages of `tool_result` blocks. Consecutive messages with the same role are merged,
    which keeps tool results first in the user turn that follows a tool call.
    """
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "assistant":
            role = "assistant"
            if message.provider == PROVIDER_NAME and message.provider_content is not None:
                blocks = echo_filter(message.provider_content)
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
    """Neutral blocks of a finished assistant turn.

    Only tool calls after the last `fallback` block are kept: the ones before it belong to the
    declined model and are not sent back, so they must not run either.
    """
    boundary = _last_fallback_index(blocks)
    content: list[AIContentBlock] = []
    for index, block in enumerate(blocks):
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
            if index < boundary:
                continue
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
        elif block_type == "fallback":
            content.append(AINoticeBlock(level="info", text=fallback_notice(block)))
    return content


def fallback_notice(block: dict[str, Any]) -> str:
    source = (block.get("from") or block.get("from_") or {}).get("model") or "The model"
    target = (block.get("to") or {}).get("model") or "a fallback model"
    return f"{source} declined to continue; {target} took over."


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
