import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from unittest.mock import AsyncMock

import application.ai_assist.runner as runner_module
import application.ai_assist.stream as stream_module
from application.ai_assist.crud import TurnLease
from application.ai_assist.history import dump_blocks
from application.ai_assist.runner import AiAssistTurnRunner
from application.ai_assist.service import STOPPED_TOOL_RESULT
from application.ai_assist.tools import DEFAULT_TOOL_LIMITS, ToolLimits, restrict_specs
from application.general_settings.model import AiAssistSettingsDTO, McpSettingsDTO
from core.adapters.ai_types import (
    AIDeltaEvent,
    AIMessage,
    AIProviderError,
    AIStreamEvent,
    AITextBlock,
    AIToolCallBlock,
    AIToolResultBlock,
    AIToolSpec,
    AITurnCompleteEvent,
    AITurnRequest,
    AIUsage,
)
from core.adapters.provider_adapters import AIProviderAdapter

# the `setup` fixture replaces the cancel listener; this one is tested on its own
LISTEN_FOR_CANCEL = AiAssistTurnRunner._listen_for_cancel  # pyright: ignore[reportPrivateUsage]


class FakeCrud:
    """In-memory stand-in for AiAssistCRUD, shared by every session of a test."""

    def __init__(self, turn: Any, messages: list[Any]):
        self.turn = turn
        self.messages = messages
        self.touched = 0
        self.cancel_requested_at: datetime | None = None

    async def get_turn(self, turn_id: UUID, lock: bool = False) -> Any:
        return self.turn if self.turn.id == turn_id else None

    async def lock_active_turn(self, turn_id: UUID) -> bool:
        return self.turn.status in ("pending", "running")

    async def list_messages(self, conversation_id: UUID, **_: Any) -> list[Any]:
        return list(self.messages)

    async def append_message(self, body: dict[str, Any]) -> Any:
        defaults = {"provider": None, "model": None, "provider_content": None, "stop_reason": None, "usage": None}
        row = SimpleNamespace(id=uuid4(), seq=len(self.messages) + 1, **(defaults | body))
        self.messages.append(row)
        return row

    async def touch_conversation(self, conversation_id: UUID) -> None:
        self.touched += 1

    async def heartbeat(self, turn_id: UUID) -> TurnLease:
        if self.turn.status not in ("pending", "running"):
            return TurnLease(active=False)
        return TurnLease(active=True, cancel_requested_at=self.cancel_requested_at)


class FakeSession:
    async def commit(self) -> None:
        return None


class FakeIntegrationCrud:
    def __init__(self, integration: Any):
        self.integration = integration

    async def get_by_id(self, integration_id: Any) -> Any:
        return self.integration if integration_id == self.integration.id else None


class FakeAdapter(AIProviderAdapter):
    """Plays back scripted model calls and records the requests."""

    def __init__(self, script: list[Any]):
        self.script = script
        self.requests: list[AITurnRequest] = []
        self.closed = False

    @property
    def default_model(self) -> str:
        return "fake-model"

    async def authenticate(self) -> None:
        return None

    async def aclose(self) -> None:
        self.closed = True

    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:  # pyright: ignore[reportIncompatibleMethodOverride]
        self.requests.append(request.model_copy(deep=True))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        yield AIDeltaEvent(index=0, kind="text", text="…")
        yield step


class FakeToolbox:
    def __init__(self, delay: float = 0):
        self.calls: list[tuple[str, str, str]] = []
        self.limits: list[ToolLimits] = []
        self.delay = delay

    async def specs(self, settings: McpSettingsDTO) -> list[AIToolSpec]:
        # the real filter, so a test can check what the model is offered under the MCP settings
        return restrict_specs(
            [AIToolSpec(name="create_resource", read_only=False), AIToolSpec(name="graphql_query")], settings
        )

    async def execute_all(
        self,
        calls: list[AIToolCallBlock],
        authorization: str,
        client_tag: str,
        limits: ToolLimits = DEFAULT_TOOL_LIMITS,
    ) -> list[AIToolResultBlock]:
        self.limits.append(limits)
        if self.delay:
            await asyncio.sleep(self.delay)
        results = []
        for call in calls:
            self.calls.append((call.name, authorization, client_tag))
            failed = call.name == "create_resource"
            results.append(
                AIToolResultBlock(
                    tool_call_id=call.id, tool_name=call.name, content="denied" if failed else "{}", is_error=failed
                )
            )
        return results


def _complete(content: list[Any], stop_reason: str) -> AITurnCompleteEvent:
    return AITurnCompleteEvent(
        message=AIMessage(role="assistant", content=content, provider="fake", provider_content=[{"raw": True}]),
        stop_reason=stop_reason,  # pyright: ignore[reportArgumentType]
        usage=AIUsage(input_tokens=10, output_tokens=2),
    )


@pytest.fixture
def setup(monkeypatch):
    def make(
        script: list[Any],
        toolbox: FakeToolbox | None = None,
        mcp_settings: McpSettingsDTO | None = None,
        ai_settings: AiAssistSettingsDTO | None = None,
    ):
        conversation_id = uuid4()
        turn = SimpleNamespace(
            id=uuid4(),
            conversation_id=conversation_id,
            integration_id=uuid4(),
            model="fake-model",
            status="pending",
            started_at=None,
            heartbeat_at=None,
            stop_reason=None,
            error=None,
            usage={},
            finished_at=None,
        )
        user_message = SimpleNamespace(
            id=uuid4(),
            seq=1,
            role="user",
            content=dump_blocks([AITextBlock(text="hello")]),
            provider=None,
            model=None,
            provider_content=None,
        )
        crud = FakeCrud(turn, [user_message])
        adapter = FakeAdapter(script)
        integration = SimpleNamespace(id=turn.integration_id, integration_provider="fake", configuration={})
        events: list[dict[str, Any]] = []

        @asynccontextmanager
        async def fake_session():
            yield FakeSession()

        async def fake_publish_many(messages):
            events.extend(data for _, data in messages)

        @asynccontextmanager
        async def fake_connected_adapter(*args, **kwargs):
            try:
                yield adapter
            finally:
                await adapter.aclose()

        async def no_cancel_listener(self, turn_id, task):
            await asyncio.Event().wait()

        class FakeMcpSettingsService:
            async def get(self) -> McpSettingsDTO:
                return mcp_settings or McpSettingsDTO()

        class FakeAiAssistSettingsService:
            async def get(self) -> AiAssistSettingsDTO:
                return ai_settings or AiAssistSettingsDTO()

        monkeypatch.setattr(runner_module, "get_async_session", fake_session)
        monkeypatch.setattr(runner_module, "record_turn_usage", AsyncMock())
        monkeypatch.setattr(runner_module, "AiAssistCRUD", lambda session: crud)
        monkeypatch.setattr(runner_module, "IntegrationCRUD", lambda session: FakeIntegrationCrud(integration))
        monkeypatch.setattr(runner_module, "connected_ai_adapter", fake_connected_adapter)
        monkeypatch.setattr(runner_module, "get_mcp_settings_service", lambda session: FakeMcpSettingsService())
        monkeypatch.setattr(
            runner_module, "get_ai_assist_settings_service", lambda session: FakeAiAssistSettingsService()
        )
        monkeypatch.setattr(runner_module, "system_prompt", lambda instructions=None: f"system: {instructions}")
        monkeypatch.setattr(stream_module.pubsub, "publish_many", fake_publish_many)
        monkeypatch.setattr(AiAssistTurnRunner, "_listen_for_cancel", no_cancel_listener)

        runner = AiAssistTurnRunner()
        runner._toolbox = toolbox or FakeToolbox()  # pyright: ignore[reportAttributeAccessIssue, reportPrivateUsage]
        return SimpleNamespace(runner=runner, crud=crud, turn=turn, adapter=adapter, events=events)

    return make


def _roles(crud: FakeCrud) -> list[str]:
    return [message.role for message in crud.messages]


@pytest.mark.asyncio
async def test_tool_round_then_answer(setup):
    calls = [
        AIToolCallBlock(id="a", name="graphql_query", input={"query": "{ x }"}),
        AIToolCallBlock(id="b", name="create_resource", input={"body": {}}),
    ]
    ctx = setup(
        [
            _complete([AITextBlock(text="checking"), *calls], "tool_use"),
            _complete([AITextBlock(text="done")], "end_turn"),
        ]
    )

    await ctx.runner._run(ctx.turn.id, "Bearer minted")  # pyright: ignore[reportPrivateUsage]

    assert _roles(ctx.crud) == ["user", "assistant", "tool", "assistant"]
    tool_message = ctx.crud.messages[2]
    # every result of the round in one message
    assert [block["tool_call_id"] for block in tool_message.content] == ["a", "b"]
    assert tool_message.content[1]["is_error"] is True
    # tool calls are stored with their read/write kind and the provider's raw blocks
    assistant = ctx.crud.messages[1]
    assert [block.get("read_only") for block in assistant.content if block["type"] == "tool_call"] == [True, False]
    assert assistant.provider_content == [{"raw": True}]
    # tools ran as the user, tagged for the audit log
    conversation_tag = f"infrakitchen-ai-assist/{ctx.turn.conversation_id}"
    assert ctx.runner._toolbox.calls == [  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess, reportAttributeAccessIssue]
        ("graphql_query", "Bearer minted", conversation_tag),
        ("create_resource", "Bearer minted", conversation_tag),
    ]
    # the second model call saw the tool results
    assert [message.role for message in ctx.adapter.requests[1].messages] == ["user", "assistant", "tool"]
    assert ctx.turn.status == "complete"
    assert ctx.turn.stop_reason == "end_turn"
    # the provider client is closed when the response ends
    assert ctx.adapter.closed
    assert ctx.turn.usage["iterations"] == 2
    assert ctx.turn.usage["tool_calls"] == 2
    assert ctx.turn.usage["write_calls"] == 1
    assert ctx.turn.usage["input_tokens"] == 20

    types = [event["type"] for event in ctx.events]
    assert types[0] == "turn_started"
    assert types[-1] == "turn_finished"
    assert "tool_started" in types and "tool_finished" in types and "message_saved" in types
    assert [event["seq"] for event in ctx.events] == list(range(1, len(ctx.events) + 1))


@pytest.mark.asyncio
async def test_model_is_offered_only_tools_the_mcp_settings_allow(setup):
    ctx = setup(
        [_complete([AITextBlock(text="done")], "end_turn")],
        mcp_settings=McpSettingsDTO(enabled={"create_resource": False}),
    )

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert [tool.name for tool in ctx.adapter.requests[0].tools] == ["graphql_query"]
    assert ctx.turn.status == "complete"


@pytest.mark.asyncio
async def test_truncated_tool_call_is_not_run(setup):
    ctx = setup([_complete([AIToolCallBlock(id="a", name="graphql_query", input={})], "max_tokens")])

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.runner._toolbox.calls == []  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess, reportAttributeAccessIssue]
    assert _roles(ctx.crud) == ["user", "assistant", "tool"]
    assert ctx.crud.messages[2].content[0]["is_error"] is True
    assert ctx.turn.stop_reason == "max_tokens"


@pytest.mark.asyncio
async def test_refusal_keeps_only_a_notice(setup):
    complete = _complete([AITextBlock(text="partial")], "refusal")
    complete.stop_detail = "cyber"
    ctx = setup([complete])

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    saved = ctx.crud.messages[1]
    assert saved.role == "assistant"
    assert saved.provider_content is None
    assert saved.content == [{"type": "notice", "level": "warning", "text": "The model declined to continue (cyber)."}]
    assert ctx.turn.stop_reason == "refusal"


@pytest.mark.asyncio
async def test_iteration_limit(setup):
    loop_step = lambda i: _complete([AIToolCallBlock(id=f"c{i}", name="graphql_query", input={})], "tool_use")  # noqa: E731
    ctx = setup([loop_step(1), loop_step(2)], ai_settings=AiAssistSettingsDTO(max_tool_iterations=2))

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.turn.status == "complete"
    assert ctx.turn.stop_reason == "max_iterations"


@pytest.mark.asyncio
async def test_the_response_uses_the_ai_assist_settings(setup):
    settings = AiAssistSettingsDTO(
        instructions="Only talk about storages.",
        max_tokens=2048,
        max_json_retries=0,
        tool_timeout_seconds=30,
        max_tool_result_chars=5000,
        max_parallel_tool_calls=2,
    )
    ctx = setup(
        [
            _complete([AIToolCallBlock(id="a", name="graphql_query", input={})], "tool_use"),
            _complete([AITextBlock(text="done")], "end_turn"),
        ],
        ai_settings=settings,
    )

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.turn.status == "complete"
    request = ctx.adapter.requests[0]
    assert request.system == "system: Only talk about storages."
    assert (request.max_tokens, request.max_json_retries) == (2048, 0)
    assert ctx.runner._toolbox.limits == [ToolLimits(max_result_chars=5000, timeout_s=30, max_parallel=2)]  # pyright: ignore[reportPrivateUsage, reportOptionalMemberAccess, reportAttributeAccessIssue]


@pytest.mark.asyncio
async def test_provider_error_marks_the_turn_failed(setup):
    ctx = setup([AIProviderError("Anthropic rejected the API key", "auth")])

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.turn.status == "error"
    assert ctx.turn.error == "Anthropic rejected the API key"
    # the kind of failure, so the UI can tell e.g. a too-long conversation apart
    assert ctx.turn.stop_reason == "auth"
    assert ctx.events[-1]["type"] == "turn_finished"
    assert ctx.events[-1]["error"] == "Anthropic rejected the API key"


@pytest.mark.asyncio
async def test_cancel_during_tools_repairs_history(setup):
    ctx = setup(
        [_complete([AIToolCallBlock(id="a", name="graphql_query", input={})], "tool_use")],
        toolbox=FakeToolbox(delay=10),
    )

    ctx.runner.start(ctx.turn.id, "Bearer t")
    for _ in range(100):
        await asyncio.sleep(0.01)
        if len(ctx.crud.messages) == 2:
            break
    assert ctx.runner.cancel_local(ctx.turn.id)
    for _ in range(100):
        await asyncio.sleep(0.01)
        if ctx.turn.finished_at is not None:
            break

    assert ctx.turn.status == "cancelled"
    assert ctx.turn.stop_reason == "cancelled"
    # the unanswered call got an error result, so the conversation can continue
    assert _roles(ctx.crud) == ["user", "assistant", "tool"]
    assert ctx.crud.messages[2].content[0]["tool_call_id"] == "a"
    assert ctx.crud.messages[2].content[0]["is_error"] is True
    # it was running when the response stopped, so it may have made its change
    assert ctx.crud.messages[2].content[0]["content"] == STOPPED_TOOL_RESULT


@pytest.mark.asyncio
async def test_a_cancel_stored_before_the_listener_subscribed_stops_the_turn(setup, monkeypatch):
    ctx = setup([_complete([AITextBlock(text="never")], "end_turn")])
    ctx.turn.cancel_requested_at = datetime.now()

    @asynccontextmanager
    async def silent_subscription(topic):
        async def nothing():
            await asyncio.Event().wait()
            yield {}

        yield nothing()

    monkeypatch.setattr(runner_module.pubsub.hub, "subscribe", silent_subscription)
    work = asyncio.create_task(asyncio.Event().wait())

    await asyncio.wait_for(LISTEN_FOR_CANCEL(ctx.runner, ctx.turn.id, work), 1)

    with pytest.raises(asyncio.CancelledError):
        await work


class TimingOutToolbox(FakeToolbox):
    async def execute_all(
        self,
        calls: list[AIToolCallBlock],
        authorization: str,
        client_tag: str,
        limits: ToolLimits = DEFAULT_TOOL_LIMITS,
    ) -> list[AIToolResultBlock]:
        raise TimeoutError("database timeout")


@pytest.mark.asyncio
async def test_other_timeouts_are_not_reported_as_the_response_limit(setup):
    ctx = setup(
        [_complete([AIToolCallBlock(id="a", name="graphql_query", input={})], "tool_use")],
        toolbox=TimingOutToolbox(),
    )

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.turn.status == "error"
    assert ctx.turn.stop_reason != "timeout"
    assert ctx.turn.error == "Unexpected error: database timeout"


@pytest.mark.asyncio
async def test_turn_started_elsewhere_is_left_alone(setup):
    ctx = setup([])
    ctx.turn.status = "running"

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    assert ctx.turn.status == "running"
    assert ctx.turn.finished_at is None
    assert ctx.events == []


class ExpiringToolbox(FakeToolbox):
    """Another process marks the turn interrupted while the tools run."""

    def __init__(self, turn: Any):
        super().__init__()
        self.turn = turn

    async def execute_all(
        self,
        calls: list[AIToolCallBlock],
        authorization: str,
        client_tag: str,
        limits: ToolLimits = DEFAULT_TOOL_LIMITS,
    ) -> list[AIToolResultBlock]:
        self.turn.status = "error"
        self.turn.stop_reason = "interrupted"
        return await super().execute_all(calls, authorization, client_tag, limits)


@pytest.mark.asyncio
async def test_runner_stops_when_its_turn_was_ended_elsewhere(setup):
    ctx = setup([_complete([AIToolCallBlock(id="a", name="graphql_query", input={})], "tool_use")])
    ctx.runner._toolbox = ExpiringToolbox(ctx.turn)  # pyright: ignore[reportPrivateUsage]

    await ctx.runner._run(ctx.turn.id, "Bearer t")  # pyright: ignore[reportPrivateUsage]

    # nothing is saved after the turn was ended: the other process already repaired the history
    assert _roles(ctx.crud) == ["user", "assistant"]
    assert ctx.turn.status == "error"
    assert ctx.turn.stop_reason == "interrupted"
    assert ctx.turn.finished_at is None
    assert "turn_finished" not in [event["type"] for event in ctx.events]
    assert ctx.adapter.closed


@pytest.mark.asyncio
async def test_heartbeat_stops_a_turn_that_lost_its_lease(setup):
    ctx = setup([])
    ctx.turn.status = "error"
    work = asyncio.create_task(asyncio.Event().wait())

    await asyncio.wait_for(ctx.runner._heartbeat(ctx.turn.id, work, 0), 1)  # pyright: ignore[reportPrivateUsage]

    with pytest.raises(asyncio.CancelledError):
        await work


@pytest.mark.asyncio
async def test_heartbeat_stops_a_turn_with_a_stored_cancel(setup):
    ctx = setup([])
    ctx.turn.status = "running"
    ctx.crud.cancel_requested_at = datetime.now()
    work = asyncio.create_task(asyncio.Event().wait())

    await asyncio.wait_for(ctx.runner._heartbeat(ctx.turn.id, work, 0), 1)  # pyright: ignore[reportPrivateUsage]

    with pytest.raises(asyncio.CancelledError):
        await work
