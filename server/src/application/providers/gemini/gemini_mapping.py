"""Pure conversions between the neutral AI assist types and the Gemini API (generateContent).

Stored Gemini output (``provider_content``) is a list of ``Part`` dicts dumped in JSON mode, so
``thought_signature`` bytes are base64 strings. They are replayed unchanged: Gemini rejects a
function call from the current turn whose signature is missing.
"""

import base64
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

PROVIDER_NAME = "gemini"

# ids made up for function calls Gemini returned without one; they are never sent back
GENERATED_CALL_ID_PREFIX = "gemini_call_"

# signature for function calls Gemini did not produce (history from another provider). Documented by
# Google for injected calls: it skips the signature check instead of failing the request.
SKIP_SIGNATURE = base64.b64encode(b"skip_thought_signature_validator").decode()

REFUSAL_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "LANGUAGE",
    "BLOCKLIST",
    "PROHIBITED_CONTENT",
    "SPII",
    "IMAGE_SAFETY",
    "IMAGE_PROHIBITED_CONTENT",
    "IMAGE_RECITATION",
    "MODEL_ARMOR",
}
# the model produced a broken function call or response; the request is sent again (bounded)
RETRY_FINISH_REASONS = {"MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL", "MALFORMED_RESPONSE"}


def new_call_id() -> str:
    return f"{GENERATED_CALL_ID_PREFIX}{uuid.uuid4().hex}"


def _function_response(block: AIToolResultBlock) -> dict[str, Any]:
    key = "error" if block.is_error else "result"
    response: dict[str, Any] = {"name": block.tool_name, "response": {key: block.content or EMPTY_TOOL_RESULT}}
    if block.tool_call_id and not block.tool_call_id.startswith(GENERATED_CALL_ID_PREFIX):
        response["id"] = block.tool_call_id
    return {"function_response": response}


def _user_part(block: AIContentBlock) -> dict[str, Any] | None:
    if isinstance(block, (AITextBlock, AIContextBlock)):
        return {"text": block.text} if block.text else None
    if isinstance(block, AIToolResultBlock):
        return _function_response(block)
    return None


def _rebuilt_model_parts(message: AIMessage) -> list[dict[str, Any]]:
    """Model turn produced by another provider: text and function calls only, no reasoning."""
    parts: list[dict[str, Any]] = []
    for block in message.content:
        if isinstance(block, AITextBlock) and block.text:
            parts.append({"text": block.text})
        elif isinstance(block, AIToolCallBlock):
            call: dict[str, Any] = {"name": block.name, "args": block.input}
            if not block.id.startswith(GENERATED_CALL_ID_PREFIX):
                call["id"] = block.id
            parts.append({"function_call": call, "thought_signature": SKIP_SIGNATURE})
    return parts


def to_gemini_contents(messages: list[AIMessage]) -> list[dict[str, Any]]:
    """Neutral history to Gemini `contents` (role `user` or `model`).

    Model turns this provider produced are replayed from `provider_content` as they are. Tool messages
    become user turns of `function_response` parts. Consecutive turns with the same role are merged.
    """
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "assistant":
            role = "model"
            if message.provider == PROVIDER_NAME and message.provider_content is not None:
                parts = [dict(part) for part in message.provider_content]
            else:
                parts = _rebuilt_model_parts(message)
        else:
            role = "user"
            parts = [converted for block in message.content if (converted := _user_part(block)) is not None]

        if not parts:
            continue
        if result and result[-1]["role"] == role:
            result[-1]["parts"].extend(parts)
        else:
            result.append({"role": role, "parts": list(parts)})
    return result


def to_gemini_function(spec: AIToolSpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "description": spec.description,
        # raw JSON schema, so MCP schemas ($defs, anyOf, ...) need no conversion
        "parameters_json_schema": spec.input_schema,
    }


class PartAccumulator:
    """Builds the parts of one model turn from streamed chunks.

    Chunks carry new parts only. Consecutive text (or thought) parts are joined until a part brings a
    signature, which closes the run, so every signature stays on the part that ended with it.
    Function calls arrive whole and get an id when Gemini sent none.
    """

    def __init__(self) -> None:
        self.parts: list[dict[str, Any]] = []
        self.call_ids: list[str] = []
        # index of the part a text run is being added to
        self._open: int | None = None

    def add(self, part: dict[str, Any]) -> tuple[str, int, str] | None:
        """Add a part. Returns ``(kind, part_index, text)`` for display, kind being text, thinking or tool_call."""
        if part.get("function_call"):
            self._open = None
            self.parts.append(part)
            call = part["function_call"]
            self.call_ids.append(str(call.get("id") or new_call_id()))
            return ("tool_call", len(self.parts) - 1, json.dumps(call.get("args") or {}))

        if "text" in part:
            text = part.get("text") or ""
            thought = bool(part.get("thought"))
            signature = part.get("thought_signature")
            if self._open is not None:
                index = self._open
                current = self.parts[index]
                if bool(current.get("thought")) == thought or not text:
                    current["text"] = (current.get("text") or "") + text
                    if signature:
                        current["thought_signature"] = signature
                        self._open = None
                    return ("thinking" if current.get("thought") else "text", index, text)
            if not text and signature and self.parts and "thought_signature" not in self.parts[-1]:
                # a signature sent on its own after the part it belongs to
                self.parts[-1]["thought_signature"] = signature
                return None
            self.parts.append(dict(part))
            index = len(self.parts) - 1
            self._open = None if signature else index
            return ("thinking" if thought else "text", index, text)

        # anything else (e.g. code execution) is kept for replay but not shown
        self._open = None
        if part:
            self.parts.append(part)
        return None


def from_gemini_parts(parts: list[dict[str, Any]], call_ids: list[str]) -> list[AIContentBlock]:
    """Neutral blocks of a finished model turn. ``call_ids`` are the ids of the function calls, in order."""
    content: list[AIContentBlock] = []
    ids = iter(call_ids)
    for part in parts:
        call = part.get("function_call")
        if call:
            args = call.get("args")
            content.append(
                AIToolCallBlock(
                    id=next(ids, None) or new_call_id(),
                    name=str(call.get("name", "")),
                    input=args if isinstance(args, dict) else {},
                )
            )
            continue
        text = part.get("text") or ""
        if not text:
            continue
        if part.get("thought"):
            content.append(AIThinkingBlock(text=text))
        else:
            content.append(AITextBlock(text=text))
    return content


def normalize_finish_reason(finish_reason: str | None, has_calls: bool) -> AIStopReason:
    if finish_reason in (None, "STOP", "FINISH_REASON_UNSPECIFIED"):
        return "tool_use" if has_calls else "end_turn"
    if finish_reason == "MAX_TOKENS":
        return "max_tokens"
    if finish_reason in REFUSAL_FINISH_REASONS:
        return "refusal"
    return "tool_use" if has_calls else "other"


def to_usage(usage: Any) -> AIUsage:
    if usage is None:
        return AIUsage()
    prompt = getattr(usage, "prompt_token_count", 0) or 0
    tool_prompt = getattr(usage, "tool_use_prompt_token_count", 0) or 0
    cached = getattr(usage, "cached_content_token_count", 0) or 0
    return AIUsage(
        # Gemini counts cached tokens inside the prompt; here they are separate, as for Anthropic
        input_tokens=max(prompt + tool_prompt - cached, 0),
        output_tokens=(getattr(usage, "candidates_token_count", 0) or 0)
        + (getattr(usage, "thoughts_token_count", 0) or 0),
        cache_read_input_tokens=cached,
    )
