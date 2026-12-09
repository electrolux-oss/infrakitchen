"""Provider-neutral types for AI assist.

The chat service, the API and the UI only deal with these; the database also keeps each provider's
own blocks for replay (``AIMessage.provider_content``). Each ``AIProviderAdapter`` translates them to
and from its own API.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


type AIRole = Literal["user", "assistant", "tool"]
type AIStopReason = Literal["end_turn", "tool_use", "max_tokens", "pause_turn", "refusal", "other"]
type AIProviderErrorKind = Literal[
    "auth",
    "permission",
    "rate_limit",
    "overloaded",
    "invalid_request",
    "context_length",
    "not_found",
    "connection",
    "server",
    "unknown",
]

# sent for a tool result without content; providers reject empty results
EMPTY_TOOL_RESULT = "(empty result)"
# reason of the reset event when a model call is sent again after an unreadable tool call
RETRY_UNREADABLE_TOOL_CALL = "Retrying after an unreadable tool call"

# what the user sees when the conversation no longer fits the model's context window
CONTEXT_LENGTH_MESSAGE = (
    "The conversation is too long for this model's context window. Start a new conversation, "
    "or switch to an AI integration whose model has a larger context window."
)


class AITextBlock(BaseModel):
    type: Literal["text"] = "text"
    text: str


class AIContextBlock(BaseModel):
    """Text the model sees but the UI hides, e.g. the current date."""

    type: Literal["context"] = "context"
    text: str


class AIThinkingBlock(BaseModel):
    """Reasoning summary, for display only. Providers replay their own reasoning from ``provider_content``."""

    type: Literal["thinking"] = "thinking"
    text: str = ""
    redacted: bool = False


class AIToolCallBlock(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)
    read_only: bool | None = None


class AIEntityRef(BaseModel):
    entity: str
    id: str
    name: str | None = None


class AIToolResultBlock(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    tool_call_id: str
    tool_name: str = ""
    content: str = ""
    is_error: bool = False
    truncated: bool = False
    entities: list[AIEntityRef] = Field(default_factory=list)


class AINoticeBlock(BaseModel):
    """Something the user should know about the response, e.g. why it stopped."""

    type: Literal["notice"] = "notice"
    level: Literal["info", "warning", "error"] = "info"
    text: str


type AIContentBlock = Annotated[
    AITextBlock | AIContextBlock | AIThinkingBlock | AIToolCallBlock | AIToolResultBlock | AINoticeBlock,
    Field(discriminator="type"),
]


class AIMessage(BaseModel):
    role: AIRole
    content: list[AIContentBlock] = Field(default_factory=list)
    # adapter that produced provider_content
    provider: str | None = None
    model: str | None = None
    # assistant messages only: what the provider returned, in its own format, sent back on later requests
    # so signed reasoning comes back unchanged (the provider's mapping drops or fixes what its API rejects)
    provider_content: list[dict[str, Any]] | None = None

    def tool_calls(self) -> list[AIToolCallBlock]:
        return [block for block in self.content if isinstance(block, AIToolCallBlock)]


class AIToolSpec(BaseModel):
    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object", "properties": {}})
    read_only: bool = True


class AIUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def __add__(self, other: "AIUsage") -> "AIUsage":
        return AIUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens + other.cache_read_input_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens + other.cache_creation_input_tokens,
        )


class AIModelInfo(BaseModel):
    id: str
    display_name: str | None = None


class AITurnRequest(BaseModel):
    system: str
    messages: list[AIMessage]
    # sorted by name by the caller, so every request of a conversation has the same prefix (prompt cache)
    tools: list[AIToolSpec] = Field(default_factory=list)
    # None uses the integration's default model
    model: str | None = None
    max_tokens: int = 64000
    # retries when the model writes a tool call that cannot be read
    max_json_retries: int = 2


# --- stream events ---


class AIBlockStartEvent(BaseModel):
    type: Literal["block_start"] = "block_start"
    index: int
    kind: Literal["text", "thinking", "tool_call"]
    tool_call_id: str | None = None
    tool_name: str | None = None


class AIDeltaEvent(BaseModel):
    type: Literal["delta"] = "delta"
    index: int
    kind: Literal["text", "thinking", "tool_input"]
    text: str


class AINoticeEvent(BaseModel):
    type: Literal["notice"] = "notice"
    level: Literal["info", "warning", "error"] = "info"
    text: str


class AIStreamResetEvent(BaseModel):
    """The adapter re-sent the request; everything streamed for this call so far is void."""

    type: Literal["reset"] = "reset"
    reason: str = ""


class AITurnCompleteEvent(BaseModel):
    type: Literal["complete"] = "complete"
    message: AIMessage
    stop_reason: AIStopReason
    stop_detail: str | None = None
    usage: AIUsage = Field(default_factory=AIUsage)


type AIStreamEvent = AIBlockStartEvent | AIDeltaEvent | AINoticeEvent | AIStreamResetEvent | AITurnCompleteEvent


class AIProviderError(Exception):
    def __init__(
        self,
        message: str,
        kind: AIProviderErrorKind = "unknown",
        retryable: bool = False,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.kind: AIProviderErrorKind = kind
        self.retryable: bool = retryable
        self.request_id: str | None = request_id
