from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import anthropic
import httpx
import pytest

from application.providers.anthropic.anthropic_provider import (
    SERVER_SIDE_FALLBACK_BETA,
    THINKING_BINDING_BETA,
    AnthropicProvider,
    supports_chat_request,
    to_provider_error,
)
from core.adapters.ai_types import (
    AIBlockStartEvent,
    AIDeltaEvent,
    AIMessage,
    AIProviderError,
    AIStreamResetEvent,
    AITextBlock,
    AIToolCallBlock,
    AIToolSpec,
    AITurnCompleteEvent,
    AITurnRequest,
)
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider
from core.errors import CloudWrongCredentials


def _provider(**config: Any) -> AnthropicProvider:
    provider = AnthropicProvider(configuration={"anthropic_api_key": "sk-test", **config})
    return provider


class _Block(SimpleNamespace):
    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


class FakeStream:
    def __init__(self, events: list[Any], final: Any, error: Exception | None = None):
        self.events = events
        self.final = final
        self.error = error

    async def __aenter__(self) -> "FakeStream":
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        for event in self.events:
            yield event
        if self.error:
            raise self.error

    async def get_final_message(self) -> Any:
        return self.final


def _final(content: list[_Block], stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        stop_details=None,
        model="claude-opus-5-5",
        input_transformations=None,
        usage=SimpleNamespace(
            input_tokens=10, output_tokens=5, cache_read_input_tokens=3, cache_creation_input_tokens=0
        ),
    )


def _client(*streams: FakeStream) -> MagicMock:
    client = MagicMock()
    client.beta.messages.stream = MagicMock(side_effect=list(streams))
    return client


def _request(**kwargs: Any) -> AITurnRequest:
    return AITurnRequest(
        system="sys",
        messages=[AIMessage(role="user", content=[AITextBlock(text="hi")])],
        tools=[AIToolSpec(name="zeta"), AIToolSpec(name="alpha")],
        max_tokens=1000,
        **kwargs,
    )


async def _collect(provider: AnthropicProvider, request: AITurnRequest) -> list[Any]:
    return [event async for event in provider.stream_turn(request)]


def test_registered_in_both_registries():
    assert IntegrationProvider.adapters["anthropic"] is AnthropicProvider
    assert AIProviderAdapter.ai_adapters["anthropic"] is AnthropicProvider
    assert AnthropicProvider.__integration_provider_type__ == "ai"


def test_build_request_defaults():
    params = _provider().build_request(_request())
    assert params["model"] == "claude-opus-5-5"
    assert params["system"] == "sys"
    assert params["tool_choice"] == {"type": "auto"}
    assert params["thinking"] == {
        "type": "adaptive",
        "display": "summarized",
        "block_binding": {"prefix_mismatch_behavior": "drop_block"},
    }
    assert params["output_config"] == {"effort": "medium"}
    assert params["cache_control"] == {"type": "ephemeral"}
    # the caller sorts the tools (AITurnRequest.tools); their order is kept
    assert [tool["name"] for tool in params["tools"]] == ["zeta", "alpha"]
    assert all(tool["eager_input_streaming"] for tool in params["tools"])
    assert params["fallbacks"] == "default"
    assert params["betas"] == [THINKING_BINDING_BETA, SERVER_SIDE_FALLBACK_BETA]
    for forbidden in ("temperature", "top_p", "top_k"):
        assert forbidden not in params


def test_build_request_without_fallback():
    params = _provider(anthropic_server_side_fallback=False, anthropic_effort="high").build_request(_request())
    assert "fallbacks" not in params
    assert params["betas"] == [THINKING_BINDING_BETA]
    assert params["output_config"] == {"effort": "high"}
    # models without server-side fallback never get it
    params = _provider().build_request(_request(model="claude-haiku-5-5"))
    assert params["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in params


@pytest.mark.asyncio
async def test_stream_turn_maps_events_and_final_message():
    tool_use = _Block(type="tool_use", id="toolu_1", name="graphql_query", input={"query": "{ a }"})
    events = [
        SimpleNamespace(type="content_block_start", index=0, content_block=_Block(type="text", text="")),
        SimpleNamespace(type="content_block_delta", index=0, delta=SimpleNamespace(type="text_delta", text="Hel")),
        SimpleNamespace(type="text", text="Hel"),  # SDK helper events are ignored
        SimpleNamespace(type="content_block_start", index=1, content_block=tool_use),
        SimpleNamespace(
            type="content_block_delta", index=1, delta=SimpleNamespace(type="input_json_delta", partial_json='{"q')
        ),
    ]
    final = _final([_Block(type="text", text="Hello"), tool_use], stop_reason="tool_use")
    provider = _provider()
    provider._client = _client(FakeStream(events, final))  # pyright: ignore[reportPrivateUsage]

    result = await _collect(provider, _request())

    assert result[0] == AIBlockStartEvent(index=0, kind="text")
    assert result[1] == AIDeltaEvent(index=0, kind="text", text="Hel")
    assert result[2] == AIBlockStartEvent(index=1, kind="tool_call", tool_call_id="toolu_1", tool_name="graphql_query")
    assert result[3] == AIDeltaEvent(index=1, kind="tool_input", text='{"q')
    complete = result[-1]
    assert isinstance(complete, AITurnCompleteEvent)
    assert complete.stop_reason == "tool_use"
    assert complete.message.provider == "anthropic"
    assert complete.message.provider_content == [
        {"type": "text", "text": "Hello"},
        {"type": "tool_use", "id": "toolu_1", "name": "graphql_query", "input": {"query": "{ a }"}},
    ]
    assert complete.message.tool_calls() == [
        AIToolCallBlock(id="toolu_1", name="graphql_query", input={"query": "{ a }"})
    ]
    assert complete.usage.cache_read_input_tokens == 3


@pytest.mark.asyncio
async def test_unparseable_tool_json_resends_request_bounded():
    provider = _provider()
    good = FakeStream([], _final([_Block(type="text", text="ok")]))
    provider._client = _client(FakeStream([], None, ValueError("bad json")), good)  # pyright: ignore[reportPrivateUsage]

    result = await _collect(provider, _request())

    assert isinstance(result[0], AIStreamResetEvent)
    assert isinstance(result[-1], AITurnCompleteEvent)

    provider._client = _client(  # pyright: ignore[reportPrivateUsage]
        *(FakeStream([], None, ValueError("bad json")) for _ in range(5))
    )
    with pytest.raises(AIProviderError):
        _ = await _collect(provider, _request())


def _status_error(cls: type[anthropic.APIStatusError], status: int, message: str = "boom") -> anthropic.APIStatusError:
    response = httpx.Response(status, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    return cls(message, response=response, body=None)  # pyright: ignore[reportArgumentType]


def test_provider_error_mapping():
    assert to_provider_error(_status_error(anthropic.AuthenticationError, 401)).kind == "auth"
    rate = to_provider_error(_status_error(anthropic.RateLimitError, 429))
    assert rate.kind == "rate_limit" and rate.retryable
    assert to_provider_error(_status_error(anthropic.BadRequestError, 400)).kind == "invalid_request"
    assert to_provider_error(_status_error(anthropic.InternalServerError, 500)).kind == "server"
    too_long = to_provider_error(
        _status_error(anthropic.BadRequestError, 400, "prompt is too long: 1200000 tokens > 1000000 maximum")
    )
    assert too_long.kind == "context_length"
    assert "Start a new conversation" in str(too_long)


def _model(model_id: str, capabilities: Any = None) -> Any:
    return SimpleNamespace(id=model_id, display_name=model_id.upper(), capabilities=capabilities)


def _capabilities(adaptive: bool, effort: dict[str, Any]) -> Any:
    def flag(value: bool) -> Any:
        return SimpleNamespace(supported=value)

    levels = {level: flag(value) if isinstance(value, bool) else value for level, value in effort.items()}
    return SimpleNamespace(
        thinking=SimpleNamespace(supported=True, types=SimpleNamespace(adaptive=flag(adaptive))),
        effort=SimpleNamespace(supported=bool(effort), **levels),
    )


def test_supports_chat_request():
    current = _capabilities(True, {"medium": True, "xhigh": {"supported": True}})
    assert supports_chat_request(_model("claude-opus-5-5", current), "medium")
    # levels the SDK does not type yet come as raw dicts
    assert supports_chat_request(_model("claude-opus-5-5", current), "xhigh")
    # no adaptive thinking (e.g. Haiku 4.5) or no such effort level
    assert not supports_chat_request(_model("claude-haiku-4-5", _capabilities(False, {})), "medium")
    assert not supports_chat_request(
        _model("claude-opus-4-6", _capabilities(True, {"medium": True, "xhigh": {"supported": False}})), "xhigh"
    )
    # no capability data: kept
    assert supports_chat_request(_model("claude-x"), "medium")


@pytest.mark.asyncio
async def test_list_models_keeps_models_that_take_the_chat_request():
    async def models():
        yield _model("claude-opus-5-5", _capabilities(True, {"medium": True}))
        yield _model("claude-haiku-4-5", _capabilities(False, {}))

    provider = _provider()
    client = MagicMock()
    client.models.list = MagicMock(return_value=models())
    provider._client = client  # pyright: ignore[reportPrivateUsage]

    assert [model.id for model in await provider.list_models()] == ["claude-opus-5-5"]


@pytest.mark.asyncio
async def test_aclose_closes_the_client():
    provider = _provider()
    await provider.aclose()  # never opened: nothing to do
    await provider.authenticate()
    client = provider.client

    await provider.aclose()

    assert client.is_closed()
    await provider.aclose()


@pytest.mark.asyncio
async def test_is_valid_checks_model_and_maps_auth_errors():
    provider = _provider()
    client = MagicMock()
    client.models.retrieve = AsyncMock(return_value=SimpleNamespace(id="claude-opus-5-5"))
    provider._client = client  # pyright: ignore[reportPrivateUsage]
    assert await provider.is_valid() is True
    client.models.retrieve.assert_awaited_once_with("claude-opus-5-5")

    client.models.retrieve = AsyncMock(side_effect=_status_error(anthropic.AuthenticationError, 401))
    with pytest.raises(CloudWrongCredentials):
        _ = await provider.is_valid()


@pytest.mark.asyncio
async def test_authenticate_requires_key():
    provider = _provider()
    await provider.authenticate()
    assert isinstance(provider.client, anthropic.AsyncAnthropic)
