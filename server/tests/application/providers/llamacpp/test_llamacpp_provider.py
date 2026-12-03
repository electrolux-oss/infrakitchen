import json
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from application.integrations.schema import LlamaCppIntegrationConfig
from application.providers.llamacpp.llamacpp_provider import LlamaCppProvider, to_provider_error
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

Handler = Callable[[httpx.Request], httpx.Response]


def _provider(handler: Handler, **config: Any) -> LlamaCppProvider:
    provider = LlamaCppProvider(configuration={"llamacpp_base_url": "http://llama:8080", **config})
    provider._client = httpx.AsyncClient(base_url="http://llama:8080", transport=httpx.MockTransport(handler))
    return provider


def _sse(*chunks: dict[str, Any]) -> bytes:
    lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in chunks]
    return ("".join(lines) + "data: [DONE]\n\n").encode()


def _delta(delta: dict[str, Any], finish_reason: str | None = None, **extra: Any) -> dict[str, Any]:
    return {"model": "qwen", "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}], **extra}


def _request(**kwargs: Any) -> AITurnRequest:
    return AITurnRequest(
        system="system prompt", messages=[AIMessage(role="user", content=[AITextBlock(text="hi")])], **kwargs
    )


async def _collect(provider: LlamaCppProvider, request: AITurnRequest) -> list[Any]:
    return [event async for event in provider.stream_turn(request)]


def test_registered_and_config_normalized():
    assert IntegrationProvider.adapters["llamacpp"] is LlamaCppProvider
    assert AIProviderAdapter.ai_adapters["llamacpp"] is LlamaCppProvider
    config = LlamaCppIntegrationConfig.model_validate(
        {"llamacpp_base_url": " http://llama:8080/v1/ ", "llamacpp_api_key": "", "llamacpp_model": " m "}
    )
    assert config.llamacpp_base_url == "http://llama:8080"
    assert config.llamacpp_api_key is None
    assert config.get_secrets() == []
    assert config.llamacpp_model == "m"
    with pytest.raises(ValueError, match="http"):
        _ = LlamaCppIntegrationConfig.model_validate({"llamacpp_base_url": "llama:8080"})


@pytest.mark.asyncio
async def test_authenticate_sends_the_key_as_bearer():
    provider = LlamaCppProvider(configuration={"llamacpp_base_url": "http://llama:8080", "llamacpp_api_key": "sk-1"})
    await provider.authenticate()
    assert provider.client.headers["Authorization"] == "Bearer sk-1"
    no_key = LlamaCppProvider(configuration={"llamacpp_base_url": "http://llama:8080"})
    await no_key.authenticate()
    assert "Authorization" not in no_key.client.headers


def test_build_body():
    provider = _provider(lambda _: httpx.Response(200), llamacpp_reasoning="off", llamacpp_max_tokens=2048)
    body = provider.build_body(
        _request(tools=[AIToolSpec(name="a"), AIToolSpec(name="b", input_schema={"type": "object"})])
    )
    assert body["messages"][0] == {"role": "system", "content": "system prompt"}
    assert body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}
    assert "model" not in body
    assert body["max_tokens"] == 2048
    assert body["reasoning_effort"] == "none"
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert [tool["function"]["name"] for tool in body["tools"]] == ["a", "b"]

    defaults = _provider(lambda _: httpx.Response(200), llamacpp_model="qwen").build_body(_request())
    assert defaults["model"] == "qwen"
    assert "max_tokens" not in defaults
    assert "reasoning_effort" not in defaults
    assert "tools" not in defaults


@pytest.mark.asyncio
async def test_stream_text_reasoning_and_usage():
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            content=_sse(
                _delta({"role": "assistant", "content": None}),
                _delta({"reasoning_content": "Let me think"}),
                _delta({"content": "Hello"}),
                _delta({"content": " there"}, finish_reason="stop"),
                {
                    "model": "qwen",
                    "choices": [],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 3},
                    "timings": {"prompt_n": 10, "cache_n": 20, "predicted_n": 3},
                },
            ),
        )

    events = await _collect(_provider(handler), _request())
    starts = [(e.index, e.kind) for e in events if isinstance(e, AIBlockStartEvent)]
    assert starts == [(0, "thinking"), (1, "text")]
    deltas = [(e.index, e.kind, e.text) for e in events if isinstance(e, AIDeltaEvent)]
    assert deltas == [(0, "thinking", "Let me think"), (1, "text", "Hello"), (1, "text", " there")]
    complete = events[-1]
    assert isinstance(complete, AITurnCompleteEvent)
    assert complete.stop_reason == "end_turn"
    assert complete.message.model == "qwen"
    assert complete.message.provider == "llamacpp"
    assert complete.message.content == [AIThinkingBlock(text="Let me think"), AITextBlock(text="Hello there")]
    assert complete.message.provider_content == [
        {"role": "assistant", "content": "Hello there", "reasoning_content": "Let me think"}
    ]
    assert (complete.usage.input_tokens, complete.usage.cache_read_input_tokens) == (10, 20)
    assert sent[0]["messages"][-1] == {"role": "user", "content": "hi"}


@pytest.mark.asyncio
async def test_stream_tool_call():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=_sse(
                _delta({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "q", "arguments": ""}}]}),
                _delta({"tool_calls": [{"index": 0, "function": {"arguments": '{"query": "{ a }"}'}}]}),
                _delta({}, finish_reason="tool_calls"),
            ),
        )

    events = await _collect(_provider(handler), _request())
    start = next(e for e in events if isinstance(e, AIBlockStartEvent))
    assert (start.kind, start.tool_call_id, start.tool_name) == ("tool_call", "call_1", "q")
    complete = events[-1]
    assert complete.stop_reason == "tool_use"
    [call] = complete.message.tool_calls()
    assert (call.id, call.input) == ("call_1", {"query": "{ a }"})


@pytest.mark.asyncio
async def test_invalid_tool_arguments_are_retried_with_a_reset():
    responses = [
        _sse(_delta({"tool_calls": [{"index": 0, "id": "c", "function": {"name": "q", "arguments": "{bad"}}]})),
        _sse(_delta({"content": "done"}, finish_reason="stop")),
    ]

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=responses.pop(0))

    events = await _collect(_provider(handler), _request())
    assert any(isinstance(e, AIStreamResetEvent) for e in events)
    assert events[-1].message.content == [AITextBlock(text="done")]


@pytest.mark.asyncio
async def test_loading_server_is_retried_then_reported():
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            503, json={"error": {"code": 503, "message": "Loading model", "type": "unavailable_error"}}
        )

    with patch("application.providers.llamacpp.llamacpp_provider._RETRY_DELAY_SECONDS", 0):
        with pytest.raises(AIProviderError, match="Loading model") as info:
            _ = await _collect(_provider(handler), _request())
    assert info.value.kind == "overloaded"
    assert calls == 3


@pytest.mark.asyncio
async def test_error_inside_the_stream():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'data: {"error": {"code": 400, "message": "context exceeded"}}\n\n')

    with pytest.raises(AIProviderError, match="context exceeded"):
        _ = await _collect(_provider(handler), _request())


@pytest.mark.parametrize(
    ("status", "kind", "retryable"),
    [(401, "auth", False), (400, "invalid_request", False), (404, "not_found", False), (500, "server", True)],
)
def test_error_mapping(status: int, kind: str, retryable: bool):
    request = httpx.Request("POST", "http://llama:8080/v1/chat/completions")
    response = httpx.Response(status, json={"error": {"code": status, "message": "m"}}, request=request)
    error = to_provider_error(httpx.HTTPStatusError("x", request=request, response=response))
    assert (error.kind, error.retryable) == (kind, retryable)
    assert to_provider_error(httpx.ConnectError("down")).kind == "connection"


def _status_error(response: httpx.Response) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://llama:8080/v1/chat/completions")
    response.request = request
    return httpx.HTTPStatusError("x", request=request, response=response)


def test_context_overflow_is_its_own_kind():
    body = {
        "error": {
            "code": 400,
            "message": "the request exceeds the available context size, try increasing it",
            "type": "exceed_context_size_error",
        }
    }
    error = to_provider_error(_status_error(httpx.Response(400, json=body)))
    assert error.kind == "context_length"
    assert "Start a new conversation" in str(error)


def test_error_text_from_the_server_is_kept_short():
    # the server URL is user input: a page that is not an API error is not echoed back
    page = httpx.Response(404, text="<html>internal admin page " + "x" * 1000 + "</html>")
    assert "internal admin page" not in str(to_provider_error(_status_error(page)))
    assert "404" in str(to_provider_error(_status_error(page)))
    # nor a JSON body that is not an error, nor a long error message
    data = httpx.Response(400, json={"secret": "value"})
    assert "value" not in str(to_provider_error(_status_error(data)))
    long = httpx.Response(400, json={"error": {"message": "m" * 1000}})
    assert len(str(to_provider_error(_status_error(long)))) < 300


@pytest.mark.asyncio
async def test_aclose_closes_the_client():
    provider = LlamaCppProvider(configuration={"llamacpp_base_url": "http://llama:8080"})
    await provider.aclose()  # never opened: nothing to do
    await provider.authenticate()
    client = provider.client

    await provider.aclose()

    assert client.is_closed
    with pytest.raises(RuntimeError):
        _ = provider.client


@pytest.mark.asyncio
async def test_is_valid_checks_health_and_key():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"tokens": [1]})

    assert await _provider(handler).is_valid() is True
    assert seen == ["/health", "/tokenize"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("health", "tokenize", "match"),
    [
        (503, 200, "still loading"),
        (200, 401, "rejected the API key"),
    ],
)
async def test_is_valid_errors(health: int, tokenize: int, match: str):
    def handler(request: httpx.Request) -> httpx.Response:
        status = health if request.url.path == "/health" else tokenize
        return httpx.Response(status, json={"error": {"code": status, "message": "m"}})

    with pytest.raises(CloudWrongCredentials, match=match):
        _ = await _provider(handler).is_valid()


@pytest.mark.asyncio
async def test_is_valid_unreachable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(CloudWrongCredentials, match="Could not reach"):
        _ = await _provider(handler).is_valid()


@pytest.mark.asyncio
async def test_list_models_skips_models_that_cannot_chat():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "../models/Qwen3-8B-Q4_K_M.gguf", "architecture": {"output_modalities": ["text"]}},
                    {"id": "my-alias"},
                    {"id": "tts", "architecture": {"output_modalities": ["audio"]}},
                ],
            },
        )

    models = await _provider(handler).list_models()
    assert [(m.id, m.display_name) for m in models] == [
        ("../models/Qwen3-8B-Q4_K_M.gguf", "Qwen3-8B-Q4_K_M"),
        ("my-alias", None),
    ]
