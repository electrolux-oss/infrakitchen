"""Pure conversions between the neutral AI assist types and llama-server's OpenAI-compatible Chat Completions API.

Stored llama.cpp output (``provider_content``) is one assistant message dict in Chat Completions form,
with ``reasoning_content`` when the model reasoned. It is replayed as is; the chat template decides
whether earlier reasoning is shown to the model again.
"""

import json
import uuid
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

PROVIDER_NAME = "llamacpp"


def new_call_id() -> str:
    return f"call_{uuid.uuid4().hex[:24]}"


def _text_of(blocks: list[AIContentBlock]) -> str:
    return "\n\n".join(
        block.text for block in blocks if isinstance(block, (AITextBlock, AIContextBlock)) and block.text
    )


def _rebuilt_assistant(message: AIMessage) -> dict[str, Any]:
    """Assistant turn from another provider: text and tool calls, no reasoning."""
    result: dict[str, Any] = {"role": "assistant", "content": _text_of(message.content)}
    calls = [
        {
            "id": block.id,
            "type": "function",
            "function": {"name": block.name, "arguments": json.dumps(block.input)},
        }
        for block in message.tool_calls()
    ]
    if calls:
        result["tool_calls"] = calls
    return result


def to_chat_messages(system: str, messages: list[AIMessage]) -> list[dict[str, Any]]:
    """Neutral history to Chat Completions `messages`.

    Tool results become `tool` messages right after the assistant turn that called them. Consecutive
    user texts are merged, since some chat templates require user and assistant turns to alternate.
    """
    result: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    for message in messages:
        if message.role == "assistant":
            if message.provider == PROVIDER_NAME and message.provider_content:
                assistant = dict(message.provider_content[0])
            else:
                assistant = _rebuilt_assistant(message)
            if assistant.get("content") or assistant.get("tool_calls"):
                result.append(assistant)
            continue

        for block in message.content:
            if isinstance(block, AIToolResultBlock):
                content = block.content or EMPTY_TOOL_RESULT
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": block.tool_call_id,
                        "content": f"Error: {content}" if block.is_error else content,
                    }
                )
        text = _text_of(message.content)
        if not text:
            continue
        if result and result[-1]["role"] == "user":
            result[-1]["content"] = f"{result[-1]['content']}\n\n{text}"
        else:
            result.append({"role": "user", "content": text})
    return result


def to_chat_tool(spec: AIToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {"name": spec.name, "description": spec.description, "parameters": spec.input_schema},
    }


class DeltaAccumulator:
    """Builds one assistant message from streamed `choices[0].delta` objects.

    While streaming, display blocks are numbered in the order they start: reasoning, text and each tool
    call get their own block, and a change of kind starts a new one. The stored message (`content`,
    `message`) has one reasoning block, one text block, then the calls, as Chat Completions keeps them.
    """

    def __init__(self) -> None:
        self.reasoning: str = ""
        self.text: str = ""
        # tool calls by their stream index: id, name and the arguments JSON as it arrives
        self.calls: dict[int, dict[str, str]] = {}
        # display blocks: (kind, key), key being the tool call's stream index
        self.blocks: list[tuple[str, int | None]] = []
        self._call_blocks: dict[int, int] = {}

    def _block(self, kind: str) -> tuple[int, bool]:
        if self.blocks and self.blocks[-1][0] == kind:
            return len(self.blocks) - 1, False
        self.blocks.append((kind, None))
        return len(self.blocks) - 1, True

    def add(self, delta: dict[str, Any]) -> list[tuple[str, int, str, dict[str, str] | None]]:
        """Add a delta. Returns ``(event, block_index, text, call)`` items to show, in order.

        ``event`` is ``start_thinking``, ``start_text``, ``start_tool_call``, ``thinking``, ``text`` or
        ``tool_input``; ``call`` is set for ``start_tool_call``.
        """
        shown: list[tuple[str, int, str, dict[str, str] | None]] = []
        reasoning = delta.get("reasoning_content")
        if isinstance(reasoning, str) and reasoning:
            index, started = self._block("thinking")
            if started:
                shown.append(("start_thinking", index, "", None))
            self.reasoning += reasoning
            shown.append(("thinking", index, reasoning, None))

        content = delta.get("content")
        if isinstance(content, str) and content:
            index, started = self._block("text")
            if started:
                shown.append(("start_text", index, "", None))
            self.text += content
            shown.append(("text", index, content, None))

        for position, chunk in enumerate(delta.get("tool_calls") or []):
            if not isinstance(chunk, dict):
                continue
            key = chunk.get("index")
            key = key if isinstance(key, int) else position
            function = chunk.get("function") or {}
            call = self.calls.setdefault(key, {"id": "", "name": "", "arguments": ""})
            if chunk.get("id"):
                call["id"] = str(chunk["id"])
            if function.get("name"):
                call["name"] += str(function["name"])
            arguments = function.get("arguments")
            if key not in self._call_blocks:
                if not call["name"]:
                    # shown once the name arrives
                    call["arguments"] += arguments if isinstance(arguments, str) else ""
                    continue
                call["id"] = call["id"] or new_call_id()
                self.blocks.append(("tool_call", key))
                self._call_blocks[key] = len(self.blocks) - 1
                shown.append(("start_tool_call", self._call_blocks[key], "", call))
                if call["arguments"]:
                    shown.append(("tool_input", self._call_blocks[key], call["arguments"], None))
            if isinstance(arguments, str) and arguments:
                call["arguments"] += arguments
                shown.append(("tool_input", self._call_blocks[key], arguments, None))
        return shown

    def ordered_calls(self) -> list[dict[str, str]]:
        calls = [self.calls[key] for key in sorted(self.calls)]
        for call in calls:
            call["id"] = call["id"] or new_call_id()
        return calls

    def invalid_call(self) -> str | None:
        """Name of the first tool call whose arguments are not a JSON object, if any."""
        for call in self.ordered_calls():
            if not call["name"]:
                return "(unnamed)"
            try:
                parsed = json.loads(call["arguments"] or "{}")
            except json.JSONDecodeError:
                return call["name"]
            if not isinstance(parsed, dict):
                return call["name"]
        return None

    def message(self) -> dict[str, Any]:
        """The assistant message, as stored and replayed."""
        result: dict[str, Any] = {"role": "assistant", "content": self.text}
        if self.reasoning:
            result["reasoning_content"] = self.reasoning
        calls = self.ordered_calls()
        if calls:
            result["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": call["arguments"] or "{}"},
                }
                for call in calls
            ]
        return result

    def content(self) -> list[AIContentBlock]:
        blocks: list[AIContentBlock] = []
        if self.reasoning:
            blocks.append(AIThinkingBlock(text=self.reasoning))
        if self.text:
            blocks.append(AITextBlock(text=self.text))
        for call in self.ordered_calls():
            try:
                parsed = json.loads(call["arguments"] or "{}")
            except json.JSONDecodeError:
                parsed = {}
            blocks.append(
                AIToolCallBlock(id=call["id"], name=call["name"], input=parsed if isinstance(parsed, dict) else {})
            )
        return blocks


def normalize_finish_reason(finish_reason: str | None, has_calls: bool) -> AIStopReason:
    if finish_reason == "length":
        return "max_tokens"
    if finish_reason in (None, "stop", "tool_calls", "tool"):
        return "tool_use" if has_calls else "end_turn"
    if finish_reason == "content_filter":
        return "refusal"
    return "tool_use" if has_calls else "other"


def to_usage(usage: dict[str, Any] | None, timings: dict[str, Any] | None) -> AIUsage:
    """Token counts. llama.cpp's `timings` split the prompt into reused (cache_n) and processed (prompt_n)."""
    if timings and "prompt_n" in timings:
        return AIUsage(
            input_tokens=int(timings.get("prompt_n") or 0),
            output_tokens=int(timings.get("predicted_n") or 0),
            cache_read_input_tokens=int(timings.get("cache_n") or 0),
        )
    if usage:
        details = usage.get("prompt_tokens_details") or {}
        cached = int(details.get("cached_tokens") or 0)
        return AIUsage(
            # cached tokens are counted inside prompt_tokens; here they are separate, as for Anthropic
            input_tokens=max(int(usage.get("prompt_tokens") or 0) - cached, 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            cache_read_input_tokens=cached,
        )
    return AIUsage()
