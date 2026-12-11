import logging
from collections.abc import AsyncIterator
from typing import Any, override

import httpx
from google import genai
from google.genai import errors, types

from application.integrations.schema import GeminiIntegrationConfig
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
from core.config import Settings
from core.custom_entity_log_controller import EntityLogger
from core.errors import CloudWrongCredentials

from .gemini_mapping import (
    PROVIDER_NAME,
    RETRY_FINISH_REASONS,
    PartAccumulator,
    from_gemini_parts,
    normalize_finish_reason,
    to_gemini_contents,
    to_gemini_function,
    to_usage,
)

log = logging.getLogger("gemini_provider")


def _network_errors() -> tuple[type[Exception], ...]:
    """Errors of a request that did not reach Gemini. genai uses aiohttp when it is installed, else httpx."""
    try:
        import aiohttp
    except ImportError:
        return (httpx.HTTPError, TimeoutError)
    return (httpx.HTTPError, aiohttp.ClientError, TimeoutError)


_NETWORK_ERRORS = _network_errors()

# checks from the integration form (key, model list); a model call is bounded by the AI chat response timeout
_CHECK_TIMEOUT = types.HttpOptions(timeout=30_000)

# added to every quota and permission error: some models (e.g. gemini-4-neon) have no free tier, and a
# free-tier key gets these errors for them; the API does not say whether that is the cause
_TIER_HINT = " (the model may not be available on the free tier of this key's project)"


def _is_invalid_key(error: errors.APIError) -> bool:
    # the Gemini API answers a bad key with 400 INVALID_ARGUMENT, reason API_KEY_INVALID
    text = f"{error.message or ''} {error.details or ''}"
    return "API_KEY_INVALID" in text or "API key not valid" in text or "API key expired" in text


def _is_context_overflow(error: errors.APIError) -> bool:
    # 400 INVALID_ARGUMENT "The input token count (N) exceeds the maximum number of tokens allowed (M)."
    text = (error.message or "").lower()
    return "input token count" in text and "exceeds" in text


def to_provider_error(error: Exception) -> AIProviderError:
    if isinstance(error, errors.APIError):
        code = error.code or 0
        message = error.message or str(error)
        if code in (401,) or (code == 400 and _is_invalid_key(error)):
            return AIProviderError(f"Gemini rejected the API key: {message}", "auth")
        if code == 400 and _is_context_overflow(error):
            return AIProviderError(CONTEXT_LENGTH_MESSAGE, "context_length")
        if code == 403:
            return AIProviderError(f"The API key lacks permission: {message}{_TIER_HINT}", "permission")
        if code == 404:
            return AIProviderError(f"Model or endpoint not found: {message}", "not_found")
        if code == 429:
            return AIProviderError(f"Gemini rate limit or quota reached: {message}{_TIER_HINT}", "rate_limit", True)
        if code == 503:
            return AIProviderError(f"Gemini is overloaded: {message}", "overloaded", True)
        if code >= 500:
            return AIProviderError(f"Gemini server error: {message}", "server", True)
        if 400 <= code < 500:
            return AIProviderError(f"Gemini rejected the request: {message}", "invalid_request")
        return AIProviderError(f"Gemini API error {code}: {message}")
    if isinstance(error, _NETWORK_ERRORS):
        return AIProviderError(f"Could not reach Gemini: {error or error.__class__.__name__}", "connection", True)
    return AIProviderError(str(error))


def _validation_failed(error: Exception) -> CloudWrongCredentials:
    """Quota, overload, server and network errors of the connection check, reported like the other integrations'."""
    return CloudWrongCredentials(
        "Failed to validate the Gemini connection.", metadata=[{"cloud_message": str(to_provider_error(error))}]
    )


def _enum_value(value: Any) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value))


class GeminiAuthentication:
    """Credentials of a Gemini integration and the API client they open.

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
            raise ValueError("Configuration is required for GeminiAuthentication")
        self.configuration: GeminiIntegrationConfig = GeminiIntegrationConfig.model_validate(config)
        self.environment_variables = kwargs.get("environment_variables", {})
        self._client: genai.Client | None = None

    async def authenticate_gemini(self) -> None:
        api_key = self.configuration.gemini_api_key.get_decrypted_value()
        if not api_key:
            raise CloudWrongCredentials("No Gemini API key configured.")
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                # genai retries 408, 429 and 5xx answers by default
                retry_options=types.HttpRetryOptions(attempts=3)
            ),
        )

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            raise RuntimeError("GeminiProvider is not authenticated")
        return self._client


class GeminiProvider(IntegrationProvider, AIProviderAdapter, GeminiAuthentication):
    """Gemini models through the Gemini API (key from Google AI Studio), for AI chat."""

    __integration_provider_name__: str = PROVIDER_NAME
    __integration_provider_type__: str = "ai"
    logger: logging.Logger | EntityLogger = log

    @property
    @override
    def default_model(self) -> str:
        return self.configuration.gemini_model

    @override
    async def authenticate(self, **kwargs: Any) -> None:
        await self.authenticate_gemini()

    @override
    async def get_api_client(self) -> genai.Client:
        return self.client

    @override
    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.aio.aclose()

    @override
    async def is_valid(self) -> bool:
        # checks the key and the model without spending tokens
        try:
            _ = await self.client.aio.models.get(
                model=self.default_model, config=types.GetModelConfig(http_options=_CHECK_TIMEOUT)
            )
        except errors.APIError as e:
            code = e.code or 0
            if code in (401, 403) or (code == 400 and _is_invalid_key(e)):
                raise CloudWrongCredentials(
                    "Gemini API key is invalid.", metadata=[{"cloud_message": e.message or str(e)}]
                ) from e
            if code == 404:
                raise CloudWrongCredentials(
                    f"Model {self.default_model} is not available for this API key.",
                    metadata=[{"cloud_message": e.message or str(e)}],
                ) from e
            raise _validation_failed(e) from e
        except _NETWORK_ERRORS as e:
            raise _validation_failed(e) from e
        return True

    @override
    async def list_models(self) -> list[AIModelInfo]:
        try:
            models: list[AIModelInfo] = []
            async for model in await self.client.aio.models.list(
                config=types.ListModelsConfig(http_options=_CHECK_TIMEOUT)
            ):
                if "generateContent" not in (model.supported_actions or []):
                    continue
                name = (model.name or "").removeprefix("models/")
                if name:
                    models.append(AIModelInfo(id=name, display_name=model.display_name))
            return models
        except (errors.APIError, *_NETWORK_ERRORS) as e:
            raise to_provider_error(e) from e

    def build_config(self, request: AITurnRequest) -> types.GenerateContentConfig:
        thinking = types.ThinkingConfig(include_thoughts=True)
        level = self.configuration.gemini_thinking_level
        if level != "default":
            thinking.thinking_level = types.ThinkingLevel(level.upper())
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            max_output_tokens=request.max_tokens,
            thinking_config=thinking,
            # the chat service runs the tools, never the SDK
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        if request.tools:
            declarations = [
                types.FunctionDeclaration.model_validate(to_gemini_function(spec)) for spec in request.tools
            ]
            config.tools = [types.Tool(function_declarations=declarations)]
            config.tool_config = types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode=types.FunctionCallingConfigMode.AUTO)
            )
        return config

    @override
    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:
        model = request.model or self.default_model
        contents = [types.Content.model_validate(content) for content in to_gemini_contents(request.messages)]
        config = self.build_config(request)
        max_retries = Settings().AI_CHAT_MAX_JSON_RETRIES
        attempt = 0
        while True:
            accumulator = PartAccumulator()
            started: set[int] = set()
            finish_reason: str | None = None
            finish_message: str | None = None
            block_reason: str | None = None
            usage: Any = None
            model_version = model
            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=model, contents=contents, config=config
                )
                async for chunk in stream:
                    if chunk.usage_metadata is not None:
                        usage = chunk.usage_metadata
                    if chunk.model_version:
                        model_version = chunk.model_version
                    if chunk.prompt_feedback is not None and chunk.prompt_feedback.block_reason:
                        block_reason = chunk.prompt_feedback.block_reason_message or _enum_value(
                            chunk.prompt_feedback.block_reason
                        )
                    if not chunk.candidates:
                        continue
                    candidate = chunk.candidates[0]
                    for part in (candidate.content.parts if candidate.content else None) or []:
                        for event in self._convert_part(accumulator, started, part):
                            yield event
                    if candidate.finish_reason is not None:
                        finish_reason = _enum_value(candidate.finish_reason)
                        finish_message = candidate.finish_message
            except (errors.APIError, *_NETWORK_ERRORS) as e:
                raise to_provider_error(e) from e

            if finish_reason is None and block_reason is None:
                # the last chunk of a finished response names why it ended; without it the stream was cut off
                raise AIProviderError("Gemini ended the response before it finished.", "connection")

            if finish_reason in RETRY_FINISH_REASONS:
                attempt += 1
                if attempt > max_retries:
                    raise AIProviderError(f"The model produced an invalid tool call ({finish_reason}).")
                self.logger.warning(f"Gemini finished with {finish_reason}, retrying ({attempt})")
                yield AIStreamResetEvent(reason=RETRY_UNREADABLE_TOOL_CALL)
                continue

            yield self._complete_event(
                accumulator, finish_reason, finish_message, block_reason, usage, model_version or model
            )
            return

    def _convert_part(self, accumulator: PartAccumulator, started: set[int], part: types.Part) -> list[AIStreamEvent]:
        shown = accumulator.add(part.model_dump(mode="json", exclude_none=True))
        if shown is None:
            return []
        kind, index, text = shown
        events: list[AIStreamEvent] = []
        if kind == "tool_call":
            call = accumulator.parts[index]["function_call"]
            events.append(
                AIBlockStartEvent(
                    index=index, kind="tool_call", tool_call_id=accumulator.call_ids[-1], tool_name=call.get("name")
                )
            )
            events.append(AIDeltaEvent(index=index, kind="tool_input", text=text))
            return events
        if index not in started:
            started.add(index)
            events.append(AIBlockStartEvent(index=index, kind="thinking" if kind == "thinking" else "text"))
        if text:
            events.append(AIDeltaEvent(index=index, kind="thinking" if kind == "thinking" else "text", text=text))
        return events

    def _complete_event(
        self,
        accumulator: PartAccumulator,
        finish_reason: str | None,
        finish_message: str | None,
        block_reason: str | None,
        usage: Any,
        model: str,
    ) -> AITurnCompleteEvent:
        content = from_gemini_parts(accumulator.parts, accumulator.call_ids)
        has_calls = bool(accumulator.call_ids)
        stop_reason = normalize_finish_reason(finish_reason, has_calls)
        stop_detail: str | None = None
        if block_reason:
            # the prompt itself was blocked; there is no candidate
            stop_reason = "refusal"
            stop_detail = block_reason
        elif stop_reason == "refusal":
            stop_detail = finish_message or finish_reason
        elif stop_reason == "other":
            stop_detail = finish_message or finish_reason

        return AITurnCompleteEvent(
            message=AIMessage(
                role="assistant",
                content=content,
                provider=PROVIDER_NAME,
                model=model,
                provider_content=accumulator.parts,
            ),
            stop_reason=stop_reason,
            stop_detail=stop_detail,
            usage=to_usage(usage),
        )
