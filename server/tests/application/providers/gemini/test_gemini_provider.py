from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from google.genai import errors, types

from application.providers.gemini.gemini_provider import GeminiProvider, to_provider_error
from core.adapters.ai_types import (
    AIBlockStartEvent,
    AIDeltaEvent,
    AIMessage,
    AIProviderError,
    AIStreamResetEvent,
    AITextBlock,
    AIThinkingBlock,
    AIToolSpec,
    AITurnCompleteEvent,
    AITurnRequest,
)
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider
from core.errors import CloudWrongCredentials


def _provider(**config: Any) -> GeminiProvider:
    return GeminiProvider(configuration={"gemini_api_key": "AIza-test", **config})


def _chunk(parts: list[dict[str, Any]], finish_reason: str | None = None, usage: dict[str, int] | None = None):
    return types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {
                    "content": {"role": "model", "parts": parts},
                    **({"finish_reason": finish_reason} if finish_reason else {}),
                }
            ],
            "model_version": "gemini-4-neon",
            **({"usage_metadata": usage} if usage else {}),
        }
    )


def _stream(*chunks: types.GenerateContentResponse):
    async def iterate():
        for chunk in chunks:
            yield chunk

    return iterate()


def _client(*streams: Any) -> MagicMock:
    client = MagicMock()
    client.aio.models.generate_content_stream = AsyncMock(side_effect=list(streams))
    return client


def _request(**kwargs: Any) -> AITurnRequest:
    return AITurnRequest(
        system="system prompt",
        messages=[AIMessage(role="user", content=[AITextBlock(text="hi")])],
        **kwargs,
    )


async def _collect(provider: GeminiProvider, request: AITurnRequest) -> list[Any]:
    return [event async for event in provider.stream_turn(request)]


def test_registered_as_integration_and_ai_adapter():
    assert IntegrationProvider.adapters["gemini"] is GeminiProvider
    assert AIProviderAdapter.ai_adapters["gemini"] is GeminiProvider
    assert _provider().default_model == "gemini-4-hydrogen"


def test_build_config():
    provider = _provider(gemini_thinking_level="high")
    config = provider.build_config(
        _request(
            tools=[
                AIToolSpec(name="a_tool", description="first", input_schema={"type": "object"}),
                AIToolSpec(name="b_tool", input_schema={"type": "object"}),
            ]
        )
    )
    assert config.system_instruction == "system prompt"
    assert config.max_output_tokens == 64000
    assert config.thinking_config is not None
    assert config.thinking_config.include_thoughts is True
    assert config.thinking_config.thinking_level == types.ThinkingLevel.HIGH
    assert config.automatic_function_calling is not None
    assert config.automatic_function_calling.disable is True
    assert config.tools is not None
    tool = config.tools[0]
    assert isinstance(tool, types.Tool)
    declarations = tool.function_declarations or []
    assert [d.name for d in declarations] == ["a_tool", "b_tool"]
    assert declarations[0].parameters_json_schema == {"type": "object"}
    assert config.temperature is None


def test_build_config_default_thinking_level_is_left_to_the_model():
    config = _provider().build_config(_request())
    assert config.thinking_config is not None
    assert config.thinking_config.thinking_level is None
    assert config.tools is None


@pytest.mark.asyncio
async def test_stream_text_and_thoughts():
    provider = _provider()
    provider._client = _client(
        _stream(
            _chunk([{"text": "Let me", "thought": True}]),
            _chunk([{"text": " think", "thought": True, "thought_signature": "c2ln"}]),
            _chunk([{"text": "Hello"}]),
            _chunk(
                [{"text": " there"}],
                finish_reason="STOP",
                usage={"prompt_token_count": 20, "cached_content_token_count": 5, "candidates_token_count": 3},
            ),
        )
    )
    events = await _collect(provider, _request())

    starts = [e for e in events if isinstance(e, AIBlockStartEvent)]
    assert [(e.index, e.kind) for e in starts] == [(0, "thinking"), (1, "text")]
    deltas = [(e.index, e.kind, e.text) for e in events if isinstance(e, AIDeltaEvent)]
    assert deltas == [(0, "thinking", "Let me"), (0, "thinking", " think"), (1, "text", "Hello"), (1, "text", " there")]

    complete = events[-1]
    assert isinstance(complete, AITurnCompleteEvent)
    assert complete.stop_reason == "end_turn"
    assert complete.message.provider == "gemini"
    assert complete.message.content == [AIThinkingBlock(text="Let me think"), AITextBlock(text="Hello there")]
    assert complete.message.provider_content == [
        {"text": "Let me think", "thought": True, "thought_signature": "c2ln"},
        {"text": "Hello there"},
    ]
    assert (complete.usage.input_tokens, complete.usage.cache_read_input_tokens) == (15, 5)
    assert complete.message.model == "gemini-4-neon"


@pytest.mark.asyncio
async def test_stream_function_call_and_replay_of_signature():
    provider = _provider()
    provider._client = _client(
        _stream(
            _chunk(
                [{"function_call": {"name": "graphql_query", "args": {"query": "{ a }"}}, "thought_signature": "c2ln"}],
                finish_reason="STOP",
            )
        )
    )
    events = await _collect(provider, _request())
    start = next(e for e in events if isinstance(e, AIBlockStartEvent))
    assert start.kind == "tool_call"
    assert start.tool_name == "graphql_query"
    complete = events[-1]
    assert complete.stop_reason == "tool_use"
    [call] = complete.message.tool_calls()
    assert call.id == start.tool_call_id
    assert call.input == {"query": "{ a }"}

    # the stored turn goes back with its signature as bytes
    contents_request = _request()
    contents_request.messages.append(complete.message)
    provider._client = _client(_stream(_chunk([{"text": "ok"}], finish_reason="STOP")))
    _ = await _collect(provider, contents_request)
    sent = provider._client.aio.models.generate_content_stream.call_args.kwargs["contents"]
    assert sent[1].role == "model"
    assert sent[1].parts[0].thought_signature == b"sig"
    assert sent[1].parts[0].function_call.name == "graphql_query"


@pytest.mark.asyncio
async def test_malformed_function_call_is_retried_with_a_reset():
    provider = _provider()
    provider._client = _client(
        _stream(_chunk([], finish_reason="MALFORMED_FUNCTION_CALL")),
        _stream(_chunk([{"text": "done"}], finish_reason="STOP")),
    )
    events = await _collect(provider, _request())
    assert any(isinstance(e, AIStreamResetEvent) for e in events)
    assert events[-1].message.content == [AITextBlock(text="done")]


@pytest.mark.asyncio
async def test_malformed_function_call_gives_up_after_the_limit():
    provider = _provider()
    provider._client = _client(*[_stream(_chunk([], finish_reason="MALFORMED_FUNCTION_CALL")) for _ in range(5)])
    with pytest.raises(AIProviderError, match="invalid tool call"):
        _ = await _collect(provider, _request())


@pytest.mark.asyncio
async def test_safety_stop_is_a_refusal():
    provider = _provider()
    provider._client = _client(_stream(_chunk([{"text": "partial"}], finish_reason="SAFETY")))
    events = await _collect(provider, _request())
    assert events[-1].stop_reason == "refusal"
    assert events[-1].stop_detail == "SAFETY"


@pytest.mark.asyncio
async def test_blocked_prompt_is_a_refusal():
    provider = _provider()
    blocked = types.GenerateContentResponse.model_validate(
        {"prompt_feedback": {"block_reason": "PROHIBITED_CONTENT", "block_reason_message": "blocked"}}
    )
    provider._client = _client(_stream(blocked))
    events = await _collect(provider, _request())
    assert events[-1].stop_reason == "refusal"
    assert events[-1].stop_detail == "blocked"


def _api_error(code: int, message: str, reason: str | None = None) -> errors.APIError:
    details: dict[str, Any] = {"error": {"code": code, "message": message, "status": "X"}}
    if reason:
        details["error"]["details"] = [{"reason": reason}]
    return errors.APIError(code, details)


@pytest.mark.parametrize(
    ("error", "kind", "retryable"),
    [
        (_api_error(400, "API key not valid. Please pass a valid API key.", "API_KEY_INVALID"), "auth", False),
        (_api_error(400, "Invalid JSON payload"), "invalid_request", False),
        (
            _api_error(400, "The input token count (1200000) exceeds the maximum number of tokens allowed (1048576)."),
            "context_length",
            False,
        ),
        (_api_error(403, "denied"), "permission", False),
        (_api_error(404, "no model"), "not_found", False),
        (_api_error(429, "quota"), "rate_limit", True),
        (_api_error(503, "overloaded"), "overloaded", True),
        (_api_error(500, "oops"), "server", True),
        (httpx.ConnectError("down"), "connection", True),
    ],
)
def test_error_mapping(error: Exception, kind: str, retryable: bool):
    mapped = to_provider_error(error)
    assert mapped.kind == kind
    assert mapped.retryable is retryable


@pytest.mark.asyncio
async def test_stream_maps_api_errors():
    provider = _provider()
    client = MagicMock()
    client.aio.models.generate_content_stream = AsyncMock(side_effect=_api_error(429, "quota"))
    provider._client = client
    with pytest.raises(AIProviderError) as info:
        _ = await _collect(provider, _request())
    assert info.value.kind == "rate_limit"


@pytest.mark.asyncio
async def test_is_valid_checks_the_model():
    provider = _provider(gemini_model="gemini-3.8-flash")
    client = MagicMock()
    client.aio.models.get = AsyncMock(return_value=types.Model(name="models/gemini-3.8-flash"))
    provider._client = client
    assert await provider.is_valid() is True
    client.aio.models.get.assert_awaited_once_with(model="gemini-3.8-flash")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "match"),
    [
        (_api_error(400, "API key not valid.", "API_KEY_INVALID"), "API key is invalid"),
        (_api_error(404, "not found"), "not available"),
    ],
)
async def test_is_valid_errors(error: errors.APIError, match: str):
    provider = _provider()
    client = MagicMock()
    client.aio.models.get = AsyncMock(side_effect=error)
    provider._client = client
    with pytest.raises(CloudWrongCredentials, match=match):
        _ = await provider.is_valid()


@pytest.mark.asyncio
async def test_list_models_keeps_chat_models():
    provider = _provider()

    async def models():
        yield types.Model(
            name="models/gemini-4-neon", display_name="Gemini 4 Neon", supported_actions=["generateContent"]
        )
        yield types.Model(name="models/text-embedding", supported_actions=["embedContent"])

    client = MagicMock()
    client.aio.models.list = AsyncMock(return_value=models())
    provider._client = client
    result = await provider.list_models()
    assert [(m.id, m.display_name) for m in result] == [("gemini-4-neon", "Gemini 4 Neon")]


@pytest.mark.asyncio
async def test_authenticate_requires_a_key():
    provider = _provider()
    await provider.authenticate()
    assert provider.client is not None


@pytest.mark.asyncio
async def test_aclose_closes_the_client():
    provider = _provider()
    await provider.aclose()  # never opened: nothing to do
    await provider.authenticate()
    client = provider.client
    client.aio.aclose = AsyncMock()  # pyright: ignore[reportAttributeAccessIssue]

    await provider.aclose()

    client.aio.aclose.assert_awaited_once()  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(RuntimeError):
        _ = provider.client
