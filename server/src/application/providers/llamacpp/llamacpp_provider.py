import asyncio
import json
import logging
import posixpath
from collections.abc import AsyncIterator
from typing import Any, override

import httpx

from application.integrations.schema import LlamaCppIntegrationConfig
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

from .llamacpp_client import LlamaCppClient
from .llamacpp_mapping import (
    PROVIDER_NAME,
    DeltaAccumulator,
    normalize_finish_reason,
    to_chat_messages,
    to_chat_tool,
    to_usage,
)

log = logging.getLogger("llamacpp_provider")

# attempts for a request that failed before anything was streamed (server briefly unreachable or busy),
# after 2 and 4 seconds; a server still loading its model after that reports "not ready"
_ATTEMPTS = 3
_RETRY_DELAY_SECONDS = 2.0
# the server URL is user input: error messages are cut to this length, never a whole response body
_MAX_ERROR_CHARS = 200


def _error_details(response: httpx.Response) -> tuple[str, str | None]:
    """The message and type of an OpenAI-style error body, else the HTTP status."""
    fallback = f"HTTP {response.status_code} {response.reason_phrase}".strip()
    try:
        body = response.json()
    except ValueError:
        return fallback, None
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        message, error_type = error.get("message"), error.get("type")
    else:
        message, error_type = error, None
    if not isinstance(message, str) or not message:
        return fallback, None
    return message[:_MAX_ERROR_CHARS], error_type if isinstance(error_type, str) else None


def _error_message(response: httpx.Response) -> str:
    return _error_details(response)[0]


def to_provider_error(error: Exception) -> AIProviderError:
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        message, error_type = _error_details(error.response)
        if error_type == "exceed_context_size_error" or "context size" in message.lower():
            return AIProviderError(CONTEXT_LENGTH_MESSAGE, "context_length")
        if code == 401:
            return AIProviderError(f"The llama.cpp server rejected the API key: {message}", "auth")
        if code == 403:
            return AIProviderError(f"The llama.cpp server refused the request: {message}", "permission")
        if code == 404:
            return AIProviderError(f"Model or endpoint not found on the llama.cpp server: {message}", "not_found")
        if code == 503:
            return AIProviderError(f"The llama.cpp server is not ready: {message}", "overloaded", True)
        if code >= 500:
            return AIProviderError(f"llama.cpp server error: {message}", "server", True)
        return AIProviderError(f"The llama.cpp server rejected the request: {message}", "invalid_request")
    if isinstance(error, httpx.HTTPError):
        return AIProviderError(f"Could not reach the llama.cpp server: {error!r}", "connection", True)
    return AIProviderError(str(error))


def _display_name(model_id: str) -> str | None:
    # without --alias the id is the model file's path
    if model_id.endswith(".gguf") or "/" in model_id:
        name = posixpath.basename(model_id).removesuffix(".gguf")
        return name if name and name != model_id else None
    return None


class LlamaCppAuthentication:
    """Connection settings of a llama.cpp integration and the client they open.

    The optional API key only opens the client: it is never put in ``environment_variables``, as no
    OpenTofu run uses an AI integration.
    """

    environment_variables: dict[str, str]
    workspace_root: str | None = None
    logger: logging.Logger | EntityLogger = log

    def __init__(self, logger: EntityLogger | None = None, **kwargs: Any) -> None:
        self.logger = logger if logger else log

        config = kwargs.get("configuration")
        if not config:
            raise ValueError("Configuration is required for LlamaCppAuthentication")
        self.configuration: LlamaCppIntegrationConfig = LlamaCppIntegrationConfig.model_validate(config)
        self.environment_variables = kwargs.get("environment_variables", {})
        self._client: LlamaCppClient | None = None

    async def authenticate_llamacpp(self) -> None:
        api_key = self.configuration.llamacpp_api_key
        self._client = LlamaCppClient(
            base_url=self.configuration.llamacpp_base_url,
            api_key=api_key.get_decrypted_value() if api_key else None,
            verify_tls=self.configuration.llamacpp_verify_tls,
        )

    @property
    def client(self) -> LlamaCppClient:
        if self._client is None:
            raise RuntimeError("LlamaCppProvider is not authenticated")
        return self._client


class LlamaCppProvider(IntegrationProvider, AIProviderAdapter, LlamaCppAuthentication):
    """Models served by a self-hosted llama.cpp server (llama-server), for AI chat."""

    __integration_provider_name__: str = PROVIDER_NAME
    __integration_provider_type__: str = "ai"
    logger: logging.Logger | EntityLogger = log

    @property
    @override
    def default_model(self) -> str:
        # blank: the server's own model (a server in single-model mode ignores the name anyway)
        return self.configuration.llamacpp_model

    @override
    async def authenticate(self, **kwargs: Any) -> None:
        await self.authenticate_llamacpp()

    @override
    async def get_api_client(self) -> LlamaCppClient:
        return self.client

    @override
    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.aclose()

    @override
    async def is_valid(self) -> bool:
        """Checks that the server is up and accepts the key, without running the model."""
        try:
            health = await self.client.health()
            if health.status_code == 503:
                raise CloudWrongCredentials(
                    "The llama.cpp server is still loading the model. Try again when it is ready.",
                    metadata=[{"cloud_message": _error_message(health)}],
                )
            _ = health.raise_for_status()
            # /health is public; tokenizing checks the API key without inference
            tokenize = await self.client.tokenize("ping", model=self.default_model or None)
            if tokenize.status_code in (401, 403):
                raise CloudWrongCredentials(
                    "The llama.cpp server rejected the API key.",
                    metadata=[{"cloud_message": _error_message(tokenize)}],
                )
        except httpx.HTTPError as e:
            raise CloudWrongCredentials(
                f"Could not reach the llama.cpp server at {self.configuration.llamacpp_base_url}.",
                metadata=[{"cloud_message": str(to_provider_error(e))}],
            ) from e
        return True

    @override
    async def list_models(self) -> list[AIModelInfo]:
        try:
            data = await self.client.list_models()
        except (httpx.HTTPError, ValueError) as e:
            raise to_provider_error(e) from e
        models: list[AIModelInfo] = []
        for entry in data:
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            outputs = (entry.get("architecture") or {}).get("output_modalities")
            # speech-only and decision models cannot chat
            if isinstance(outputs, list) and "text" not in outputs:
                continue
            model_id = str(entry["id"])
            models.append(AIModelInfo(id=model_id, display_name=_display_name(model_id)))
        return models

    def build_body(self, request: AITurnRequest) -> dict[str, Any]:
        body: dict[str, Any] = {
            "messages": to_chat_messages(request.system, request.messages),
            "stream": True,
            "stream_options": {"include_usage": True},
            # reuse the KV cache of the shared prompt prefix (on by default; explicit for older servers)
            "cache_prompt": True,
        }
        model = request.model or self.default_model
        if model:
            body["model"] = model
        if self.configuration.llamacpp_max_tokens:
            body["max_tokens"] = min(self.configuration.llamacpp_max_tokens, request.max_tokens)
        reasoning = self.configuration.llamacpp_reasoning
        if reasoning == "off":
            body["reasoning_effort"] = "none"
            body["chat_template_kwargs"] = {"enable_thinking": False}
        elif reasoning != "default":
            body["reasoning_effort"] = reasoning
        if request.tools:
            body["tools"] = [to_chat_tool(spec) for spec in request.tools]
            body["tool_choice"] = "auto"
            body["parallel_tool_calls"] = True
        return body

    async def _chunks(self, body: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        """Server-sent chunks of one request. Retries a request that failed before streaming began."""
        for attempt in range(1, _ATTEMPTS + 1):
            streamed = False
            try:
                async with self.client.stream_chat_completion(body) as response:
                    if response.status_code >= 400:
                        _ = await response.aread()
                        _ = response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("error:"):
                            detail = line[6:].strip()[:_MAX_ERROR_CHARS]
                            raise AIProviderError(f"llama.cpp server error: {detail}", "server")
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data:
                            continue
                        if data == "[DONE]":
                            return
                        chunk = json.loads(data)
                        if isinstance(chunk, dict) and chunk.get("error"):
                            error = chunk["error"]
                            message = error.get("message") if isinstance(error, dict) else error
                            raise AIProviderError(
                                f"llama.cpp server error: {str(message)[:_MAX_ERROR_CHARS]}", "server"
                            )
                        streamed = True
                        yield chunk
                return
            except (httpx.HTTPError, json.JSONDecodeError) as e:
                error = to_provider_error(e) if isinstance(e, httpx.HTTPError) else AIProviderError(str(e))
                if streamed or not error.retryable or attempt == _ATTEMPTS:
                    raise error from e
                self.logger.warning(f"llama.cpp request failed ({error}), retrying ({attempt})")
                await asyncio.sleep(_RETRY_DELAY_SECONDS * attempt)

    @override
    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:
        body = self.build_body(request)
        max_retries = Settings().AI_CHAT_MAX_JSON_RETRIES
        attempt = 0
        while True:
            accumulator = DeltaAccumulator()
            finish_reason: str | None = None
            usage: dict[str, Any] | None = None
            timings: dict[str, Any] | None = None
            model = str(body.get("model") or "")
            async for chunk in self._chunks(body):
                if chunk.get("model"):
                    model = str(chunk["model"])
                if isinstance(chunk.get("usage"), dict):
                    usage = chunk["usage"]
                if isinstance(chunk.get("timings"), dict):
                    timings = chunk["timings"]
                for choice in chunk.get("choices") or []:
                    if not isinstance(choice, dict) or choice.get("index", 0) != 0:
                        continue
                    for event in self._convert_delta(accumulator, choice.get("delta") or {}):
                        yield event
                    if choice.get("finish_reason"):
                        finish_reason = str(choice["finish_reason"])

            if finish_reason is None:
                # the last chunk of a finished response names why it ended; without it the stream was cut off
                raise AIProviderError("The llama.cpp server ended the response before it finished.", "connection")

            invalid = accumulator.invalid_call() if finish_reason != "length" else None
            if invalid is not None:
                attempt += 1
                if attempt > max_retries:
                    raise AIProviderError(f"The model produced an invalid tool call ({invalid}).")
                self.logger.warning(f"llama.cpp tool call {invalid} has invalid arguments, retrying ({attempt})")
                yield AIStreamResetEvent(reason=RETRY_UNREADABLE_TOOL_CALL)
                continue

            has_calls = bool(accumulator.calls)
            stop_reason = normalize_finish_reason(finish_reason, has_calls)
            yield AITurnCompleteEvent(
                message=AIMessage(
                    role="assistant",
                    content=accumulator.content(),
                    provider=PROVIDER_NAME,
                    model=model,
                    provider_content=[accumulator.message()],
                ),
                stop_reason=stop_reason,
                stop_detail=finish_reason if stop_reason == "other" else None,
                usage=to_usage(usage, timings),
            )
            return

    @staticmethod
    def _convert_delta(accumulator: DeltaAccumulator, delta: dict[str, Any]) -> list[AIStreamEvent]:
        events: list[AIStreamEvent] = []
        for event, index, text, call in accumulator.add(delta):
            if event == "start_thinking":
                events.append(AIBlockStartEvent(index=index, kind="thinking"))
            elif event == "start_text":
                events.append(AIBlockStartEvent(index=index, kind="text"))
            elif event == "start_tool_call" and call is not None:
                events.append(
                    AIBlockStartEvent(index=index, kind="tool_call", tool_call_id=call["id"], tool_name=call["name"])
                )
            elif event == "thinking":
                events.append(AIDeltaEvent(index=index, kind="thinking", text=text))
            elif event == "text":
                events.append(AIDeltaEvent(index=index, kind="text", text=text))
            elif event == "tool_input":
                events.append(AIDeltaEvent(index=index, kind="tool_input", text=text))
        return events
