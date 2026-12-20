import logging
from collections.abc import AsyncIterator, Callable
from typing import Any, override

import anthropic

from application.integrations.schema import AnthropicIntegrationConfig
from core.adapters.ai_types import (
    CONTEXT_LENGTH_MESSAGE,
    RETRY_UNREADABLE_TOOL_CALL,
    AIBlockStartEvent,
    AIDeltaEvent,
    AIMessage,
    AIModelInfo,
    AIProviderError,
    AIStreamEvent,
    AIStreamResetEvent,
    AITurnCompleteEvent,
    AITurnRequest,
)
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider
from core.custom_entity_log_controller import EntityLogger
from core.errors import CloudWrongCredentials

from .anthropic_mapping import (
    PROVIDER_NAME,
    from_anthropic_content,
    normalize_stop_reason,
    to_anthropic_messages,
    to_anthropic_tool,
    to_usage,
)

log = logging.getLogger("anthropic_provider")

THINKING_BINDING_BETA = "thinking-binding-controls-2026-08-01"


def _supported(capability: Any) -> bool | None:
    """The ``supported`` flag of a capability (typed object or raw dict); None when not reported."""
    if capability is None:
        return None
    value = capability.get("supported") if isinstance(capability, dict) else getattr(capability, "supported", None)
    return value if isinstance(value, bool) else None


def supports_chat_request(model: Any, effort: str) -> bool:
    """Whether a model takes the request this adapter sends: adaptive thinking at the configured effort.

    Read from the capabilities the Models API reports; a model without them is kept.
    """
    capabilities = getattr(model, "capabilities", None)
    if capabilities is None:
        return True
    thinking = getattr(capabilities, "thinking", None)
    adaptive = getattr(getattr(thinking, "types", None), "adaptive", None)
    effort_capability = getattr(capabilities, "effort", None)
    # levels newer than the SDK (e.g. xhigh) arrive as raw dicts
    level = getattr(effort_capability, effort, None)
    return all(flag is not False for flag in (_supported(adaptive), _supported(effort_capability), _supported(level)))


def _is_context_overflow(error: anthropic.BadRequestError) -> bool:
    message = (getattr(error, "message", None) or str(error)).lower()
    return any(marker in message for marker in ("prompt is too long", "exceed context limit", "context window"))


def _error_type(error: Exception) -> str | None:
    """The `error.type` of the API's error body, e.g. `overloaded_error`."""
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        inner = body.get("error")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(inner, dict):
            kind = inner.get("type")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            return kind if isinstance(kind, str) else None
    return None


def to_provider_error(error: Exception, service: str = "Anthropic") -> AIProviderError:
    """Map SDK exceptions, most specific first."""
    request_id = getattr(error, "request_id", None)
    message = getattr(error, "message", None) or str(error)
    # an error in the middle of a stream arrives with the HTTP status of the stream (200); only its type tells
    error_type = _error_type(error) if isinstance(error, anthropic.APIStatusError) else None
    if error_type == "overloaded_error":
        return AIProviderError(f"{service} is overloaded: {message}", "overloaded", True, request_id)
    if error_type == "rate_limit_error":
        return AIProviderError(f"{service} rate limit reached: {message}", "rate_limit", True, request_id)
    if error_type == "api_error":
        return AIProviderError(f"{service} server error: {message}", "server", True, request_id)
    if isinstance(error, anthropic.AuthenticationError):
        return AIProviderError(f"{service} rejected the API key: {message}", "auth", False, request_id)
    if isinstance(error, anthropic.PermissionDeniedError):
        return AIProviderError(f"{service} denied access: {message}", "permission", False, request_id)
    if isinstance(error, anthropic.NotFoundError):
        return AIProviderError(f"Model or endpoint not found: {message}", "not_found", False, request_id)
    if isinstance(error, anthropic.RateLimitError):
        return AIProviderError(f"{service} rate limit reached: {message}", "rate_limit", True, request_id)
    if isinstance(error, anthropic.BadRequestError):
        if _is_context_overflow(error):
            return AIProviderError(CONTEXT_LENGTH_MESSAGE, "context_length", False, request_id)
        return AIProviderError(f"{service} rejected the request: {message}", "invalid_request", False, request_id)
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code == 529 or isinstance(error, anthropic.OverloadedError):
            return AIProviderError(f"{service} is overloaded: {message}", "overloaded", True, request_id)
        if error.status_code >= 500:
            return AIProviderError(f"{service} server error: {message}", "server", True, request_id)
        return AIProviderError(f"{service} API error {error.status_code}: {message}", "unknown", False, request_id)
    if isinstance(error, anthropic.APIConnectionError):
        return AIProviderError(f"Could not reach {service}: {message}", "connection", True, request_id)
    return AIProviderError(str(error), "unknown", False, request_id)


def convert_event(event: Any) -> list[AIStreamEvent]:
    event_type = getattr(event, "type", None)
    if event_type == "content_block_start":
        block = event.content_block
        block_type = getattr(block, "type", None)
        if block_type == "text":
            return [AIBlockStartEvent(index=event.index, kind="text")]
        if block_type == "thinking":
            return [AIBlockStartEvent(index=event.index, kind="thinking")]
        if block_type == "tool_use":
            return [AIBlockStartEvent(index=event.index, kind="tool_call", tool_call_id=block.id, tool_name=block.name)]
        return []
    if event_type == "content_block_delta":
        delta = event.delta
        delta_type = getattr(delta, "type", None)
        if delta_type == "text_delta" and delta.text:
            return [AIDeltaEvent(index=event.index, kind="text", text=delta.text)]
        if delta_type == "thinking_delta" and delta.thinking:
            return [AIDeltaEvent(index=event.index, kind="thinking", text=delta.thinking)]
        if delta_type == "input_json_delta" and delta.partial_json:
            return [AIDeltaEvent(index=event.index, kind="tool_input", text=delta.partial_json)]
    return []


def complete_event(
    final: Any, provider_name: str, logger: logging.Logger | EntityLogger, service: str = "Anthropic"
) -> AITurnCompleteEvent:
    provider_content: list[dict[str, Any]] = [block.to_dict() for block in final.content]
    stop_reason = normalize_stop_reason(final.stop_reason)
    stop_detail: str | None = None
    stop_details = getattr(final, "stop_details", None)
    if stop_reason == "refusal" and stop_details is not None:
        category = getattr(stop_details, "category", None)
        explanation = getattr(stop_details, "explanation", None)
        stop_detail = " - ".join(str(part) for part in (category, explanation) if part) or None

    transformations = getattr(final, "input_transformations", None)
    if transformations:
        # reasoning from earlier turns that no longer matches the prompt (e.g. tools changed by a deploy)
        logger.info(f"{service} dropped replayed blocks: {transformations}")

    return AITurnCompleteEvent(
        message=AIMessage(
            role="assistant",
            content=from_anthropic_content(provider_content),
            provider=provider_name,
            model=final.model,
            provider_content=provider_content,
        ),
        stop_reason=stop_reason,
        stop_detail=stop_detail,
        usage=to_usage(final.usage),
    )


async def run_stream(
    open_stream: Callable[[], Any],
    max_json_retries: int,
    provider_name: str,
    logger: logging.Logger | EntityLogger,
    service: str = "Anthropic",
) -> AsyncIterator[AIStreamEvent]:
    """Stream one model call, ending with an ``AITurnCompleteEvent``; ``open_stream`` opens the SDK stream."""
    attempt = 0
    while True:
        try:
            async with open_stream() as stream:
                events = aiter(stream)
                unreadable: ValueError | None = None
                while True:
                    try:
                        event = await anext(events)
                    except StopAsyncIteration:
                        break
                    except ValueError as e:
                        # the SDK reads the streamed tool input; JSON it cannot parse at all has no
                        # tool_use_id to answer, so the call is sent again (bounded). API errors are
                        # APIError, not ValueError.
                        unreadable = e
                        break
                    for converted in convert_event(event):
                        yield converted
                if unreadable is not None:
                    attempt += 1
                    if attempt > max_json_retries:
                        raise AIProviderError(
                            "The model produced a tool call that could not be parsed.", "unknown", False
                        ) from unreadable
                    logger.warning(f"Unparseable tool input from {service}, retrying ({attempt})")
                    yield AIStreamResetEvent(reason=RETRY_UNREADABLE_TOOL_CALL)
                    continue
                final = await stream.get_final_message()
        except AIProviderError:
            raise
        except anthropic.APIError as e:
            raise to_provider_error(e, service) from e

        yield complete_event(final, provider_name, logger, service)
        return


class AnthropicAuthentication:
    """Credentials of an Anthropic integration and the API client they open.

    The key only opens the client: it is never put in ``environment_variables``, as no OpenTofu run
    uses an AI integration.
    """

    environment_variables: dict[str, str]
    workspace_root: str | None = None
    logger: logging.Logger | EntityLogger = log

    def __init__(self, logger: EntityLogger | None = None, **kwargs: Any) -> None:
        self.logger = logger if logger else log

        config = kwargs.get("configuration")
        if not config:
            raise ValueError("Configuration is required for AnthropicAuthentication")
        self.configuration: AnthropicIntegrationConfig = AnthropicIntegrationConfig.model_validate(config)
        self.environment_variables = kwargs.get("environment_variables", {})
        self._client: anthropic.AsyncAnthropic | None = None

    async def authenticate_anthropic(self) -> None:
        api_key = self.configuration.anthropic_api_key.get_decrypted_value()
        if not api_key:
            raise CloudWrongCredentials("No Anthropic API key configured.")
        self._client = anthropic.AsyncAnthropic(api_key=api_key, max_retries=2)

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            raise RuntimeError("AnthropicProvider is not authenticated")
        return self._client


class AnthropicProvider(IntegrationProvider, AIProviderAdapter, AnthropicAuthentication):
    """Claude models through the Anthropic Messages API, for AI assist."""

    __integration_provider_name__: str = PROVIDER_NAME
    __integration_provider_type__: str = "ai"
    logger: logging.Logger | EntityLogger = log

    @property
    @override
    def default_model(self) -> str:
        return self.configuration.anthropic_model

    @override
    async def authenticate(self, **kwargs: Any) -> None:
        await self.authenticate_anthropic()

    @override
    async def get_api_client(self) -> anthropic.AsyncAnthropic:
        return self.client

    @override
    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.close()

    @override
    async def is_valid(self) -> bool:
        # checks the key and the model without spending tokens
        try:
            _ = await self.client.models.retrieve(self.default_model)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise CloudWrongCredentials(
                "Anthropic API key is invalid.", metadata=[{"cloud_message": getattr(e, "message", str(e))}]
            ) from e
        except anthropic.NotFoundError as e:
            raise CloudWrongCredentials(
                f"Model {self.default_model} is not available for this API key.",
                metadata=[{"cloud_message": getattr(e, "message", str(e))}],
            ) from e
        except anthropic.APIError as e:
            # rate limits, overload, server and network errors: reported like the other integrations' checks
            raise CloudWrongCredentials(
                "Failed to validate the Anthropic connection.",
                metadata=[{"cloud_message": str(to_provider_error(e))}],
            ) from e
        return True

    @override
    async def list_models(self) -> list[AIModelInfo]:
        """Models that take this adapter's requests (older ones reject adaptive thinking or the effort level)."""
        effort = self.configuration.anthropic_effort
        try:
            return [
                AIModelInfo(id=model.id, display_name=getattr(model, "display_name", None))
                async for model in self.client.models.list()
                if supports_chat_request(model, effort)
            ]
        except anthropic.APIError as e:
            raise to_provider_error(e) from e

    def build_request(self, request: AITurnRequest) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": request.model or self.default_model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": to_anthropic_messages(request.messages),
            # the signature of a reasoning block covers the system prompt and tool list; when a deploy
            # changes a tool, drop the old reasoning instead of failing the whole conversation
            "thinking": {
                "type": "adaptive",
                "display": "summarized",
                "block_binding": {"prefix_mismatch_behavior": "drop_block"},
            },
            "output_config": {"effort": self.configuration.anthropic_effort},
            # automatic prompt caching of the stable prefix (tools, system, history)
            "cache_control": {"type": "ephemeral"},
        }
        if request.tools:
            # an administrator can turn every tool off; `tool_choice` is only accepted with tools
            params["tools"] = [to_anthropic_tool(spec) for spec in request.tools]
            params["tool_choice"] = {"type": "auto"}
        params["betas"] = [THINKING_BINDING_BETA]
        return params

    @override
    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:
        params = self.build_request(request)
        async for event in run_stream(
            lambda: self.client.beta.messages.stream(**params),
            request.max_json_retries,
            PROVIDER_NAME,
            self.logger,
        ):
            yield event
