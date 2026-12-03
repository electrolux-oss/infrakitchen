import logging
from collections.abc import AsyncIterator
from typing import Any, override

import anthropic

from application.integrations.schema import AnthropicIntegrationConfig
from core.adapters.ai_types import (
    CONTEXT_LENGTH_MESSAGE,
    AIBlockStartEvent,
    AIDeltaEvent,
    AIMessage,
    AIModelInfo,
    AINoticeEvent,
    AIProviderError,
    AIStreamEvent,
    AIStreamResetEvent,
    AITurnCompleteEvent,
    AITurnRequest,
)
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider
from core.config import Settings
from core.custom_entity_log_controller import EntityLogger
from core.errors import CloudWrongCredentials

from .anthropic_mapping import (
    PROVIDER_NAME,
    fallback_notice,
    from_anthropic_content,
    normalize_stop_reason,
    to_anthropic_messages,
    to_anthropic_tool,
    to_usage,
)

log = logging.getLogger("anthropic_provider")

THINKING_BINDING_BETA = "thinking-binding-controls-2026-08-01"
SERVER_SIDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"
# models that accept `fallbacks: "default"`
_SERVER_FALLBACK_MODEL_PREFIXES = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5", "claude-mythos-5")


def supports_server_fallback(model: str) -> bool:
    return model.startswith(_SERVER_FALLBACK_MODEL_PREFIXES)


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


def to_provider_error(error: Exception) -> AIProviderError:
    """Map SDK exceptions, most specific first."""
    request_id = getattr(error, "request_id", None)
    message = getattr(error, "message", None) or str(error)
    if isinstance(error, anthropic.AuthenticationError):
        return AIProviderError(f"Anthropic rejected the API key: {message}", "auth", False, request_id)
    if isinstance(error, anthropic.PermissionDeniedError):
        return AIProviderError(f"The API key lacks permission: {message}", "permission", False, request_id)
    if isinstance(error, anthropic.NotFoundError):
        return AIProviderError(f"Model or endpoint not found: {message}", "not_found", False, request_id)
    if isinstance(error, anthropic.RateLimitError):
        return AIProviderError(f"Anthropic rate limit reached: {message}", "rate_limit", True, request_id)
    if isinstance(error, anthropic.BadRequestError):
        if _is_context_overflow(error):
            return AIProviderError(CONTEXT_LENGTH_MESSAGE, "context_length", False, request_id)
        return AIProviderError(f"Anthropic rejected the request: {message}", "invalid_request", False, request_id)
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code == 529 or isinstance(error, anthropic.OverloadedError):
            return AIProviderError(f"Anthropic is overloaded: {message}", "overloaded", True, request_id)
        if error.status_code >= 500:
            return AIProviderError(f"Anthropic server error: {message}", "server", True, request_id)
        return AIProviderError(f"Anthropic API error {error.status_code}: {message}", "unknown", False, request_id)
    if isinstance(error, anthropic.APIConnectionError):
        return AIProviderError(f"Could not reach Anthropic: {message}", "connection", True, request_id)
    return AIProviderError(str(error), "unknown", False, request_id)


class AnthropicProvider(IntegrationProvider, AIProviderAdapter):
    """Claude models through the Anthropic Messages API, for AI chat."""

    __integration_provider_name__: str = "anthropic"
    __integration_provider_type__: str = "ai"
    __ai_provider_adapter_name__: str = "anthropic"
    logger: logging.Logger | EntityLogger = log

    def __init__(self, logger: EntityLogger | None = None, **kwargs: Any) -> None:
        self.logger = logger if logger else log
        config = kwargs.get("configuration")
        if not config:
            raise ValueError("Configuration is required for AnthropicProvider")
        self.configuration: AnthropicIntegrationConfig = AnthropicIntegrationConfig.model_validate(config)
        self.environment_variables: dict[str, str] = kwargs.get("environment_variables", {})
        self._client: anthropic.AsyncAnthropic | None = None

    @property
    @override
    def default_model(self) -> str:
        return self.configuration.anthropic_model

    @override
    async def authenticate(self, **kwargs: Any) -> None:
        api_key = self.configuration.anthropic_api_key.get_decrypted_value()
        if not api_key:
            raise CloudWrongCredentials("No Anthropic API key configured.")
        self._client = anthropic.AsyncAnthropic(api_key=api_key, max_retries=2)

    @override
    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.close()

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            raise RuntimeError("AnthropicProvider is not authenticated")
        return self._client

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
            raise to_provider_error(e) from e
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
        model = request.model or self.default_model
        betas = [THINKING_BINDING_BETA]
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": to_anthropic_messages(request.messages),
            "tool_choice": {"type": "auto"},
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
            params["tools"] = [to_anthropic_tool(spec) for spec in request.tools]
        if self.configuration.anthropic_server_side_fallback and supports_server_fallback(model):
            betas.append(SERVER_SIDE_FALLBACK_BETA)
            params["fallbacks"] = "default"
        params["betas"] = betas
        return params

    @override
    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:  # pyright: ignore[reportIncompatibleMethodOverride]
        params = self.build_request(request)
        max_json_retries = Settings().AI_CHAT_MAX_JSON_RETRIES
        attempt = 0
        while True:
            try:
                async with self.client.beta.messages.stream(**params) as stream:
                    try:
                        async for event in stream:
                            for converted in self._convert_event(event):
                                yield converted
                    except ValueError as e:
                        # tool input JSON the SDK could not parse at all; there is no tool_use_id to
                        # answer, so the call is sent again (bounded). API errors are not ValueError.
                        attempt += 1
                        if attempt > max_json_retries:
                            raise AIProviderError(
                                "The model produced a tool call that could not be parsed.", "unknown", False
                            ) from e
                        self.logger.warning(f"Unparseable tool input from Anthropic, retrying ({attempt})")
                        yield AIStreamResetEvent(reason="Retrying after an unreadable tool call")
                        continue
                    final = await stream.get_final_message()
            except AIProviderError:
                raise
            except anthropic.APIError as e:
                raise to_provider_error(e) from e

            yield self._complete_event(final)
            return

    def _convert_event(self, event: Any) -> list[AIStreamEvent]:
        event_type = getattr(event, "type", None)
        if event_type == "content_block_start":
            block = event.content_block
            block_type = getattr(block, "type", None)
            if block_type == "text":
                return [AIBlockStartEvent(index=event.index, kind="text")]
            if block_type == "thinking":
                return [AIBlockStartEvent(index=event.index, kind="thinking")]
            if block_type == "tool_use":
                return [
                    AIBlockStartEvent(index=event.index, kind="tool_call", tool_call_id=block.id, tool_name=block.name)
                ]
            if block_type == "fallback":
                return [AINoticeEvent(level="info", text=fallback_notice(block.to_dict()))]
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

    def _complete_event(self, final: Any) -> AITurnCompleteEvent:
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
            self.logger.info(f"Anthropic dropped replayed blocks: {transformations}")

        return AITurnCompleteEvent(
            message=AIMessage(
                role="assistant",
                content=from_anthropic_content(provider_content),
                provider=PROVIDER_NAME,
                model=final.model,
                provider_content=provider_content,
            ),
            stop_reason=stop_reason,
            stop_detail=stop_detail,
            usage=to_usage(final.usage),
        )
