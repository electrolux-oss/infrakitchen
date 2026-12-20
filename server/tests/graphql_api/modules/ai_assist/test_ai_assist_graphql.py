from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest

from application.ai_assist.service import AiAssistService
from application.general_settings.model import AiAssistSettingsDTO
from core.config import InfrakitchenConfig
from graphql_api.schema import schema

MUTATIONS = "graphql_api.modules.ai_assist.mutations"
QUERIES = "graphql_api.modules.ai_assist.queries"

SEND = """
mutation Send($input: AiAssistSendInput!) {
  sendAiAssistMessage(input: $input) {
    conversation { id title integration { name } activeTurn { id status } }
    turn { id status model }
    userMessage { id seq role content }
  }
}
"""


@pytest.fixture
def ai_assist_enabled(monkeypatch):
    monkeypatch.setattr(InfrakitchenConfig(), "ai_assist", True)


def _context(user, authorization: str = "Bearer session.jwt") -> dict[str, Any]:
    request = Mock()
    request.state = SimpleNamespace(user=user)
    request.headers = {"authorization": authorization}
    session = Mock()
    session.commit = AsyncMock()
    return {"session": session, "user": user, "request": request}


def _rows():
    now = datetime.now(UTC)
    conversation = SimpleNamespace(
        id=uuid4(), title="List my resources", integration_id=None, created_at=now, updated_at=now
    )
    turn = SimpleNamespace(
        id=uuid4(),
        conversation_id=conversation.id,
        status="pending",
        stop_reason=None,
        error=None,
        usage={},
        provider="anthropic",
        model="claude-opus-5-5",
        created_at=now,
        started_at=None,
        finished_at=None,
    )
    message = SimpleNamespace(
        id=uuid4(),
        seq=7,
        conversation_id=conversation.id,
        turn_id=turn.id,
        role="user",
        content=[{"type": "text", "text": "List my resources"}],
        model=None,
        stop_reason=None,
        usage=None,
        created_at=now,
        provider_content=[{"secret": "raw provider blocks"}],
    )
    return conversation, turn, message


@pytest.mark.asyncio
async def test_disabled_flag_rejects_requests(mock_user_dto, monkeypatch):
    monkeypatch.setattr(InfrakitchenConfig(), "ai_assist", False)
    result = await schema.execute("{ aiConversations { id } }", context_value=_context(mock_user_dto))
    assert result.errors and "AI Assist is disabled" in result.errors[0].message


@pytest.mark.asyncio
async def test_send_message_commits_then_starts_the_runner(mock_user_dto, ai_assist_enabled):
    conversation, turn, message = _rows()
    service = Mock(spec=AiAssistService)
    service.start_turn = AsyncMock(return_value=(conversation, turn, message))
    service.get_latest_turns = AsyncMock(return_value={conversation.id: turn})
    service.get_integrations = AsyncMock(return_value={})
    service.settings = AsyncMock(return_value=AiAssistSettingsDTO(turn_timeout_seconds=600))
    context = _context(mock_user_dto)
    order: list[str] = []
    context["session"].commit = AsyncMock(side_effect=lambda: order.append("commit"))
    runner = Mock()
    runner.start = Mock(side_effect=lambda *args: order.append("start"))
    integration_id = uuid4()

    with (
        patch(f"{MUTATIONS}.get_ai_assist_service", return_value=service),
        patch(f"{MUTATIONS}.ai_assist_runner", runner),
        patch(f"{MUTATIONS}.tool_authorization_for", return_value="Bearer minted") as authorization,
    ):
        result = await schema.execute(
            SEND,
            variable_values={"input": {"text": "List my resources", "integrationId": str(integration_id)}},
            context_value=context,
        )

    assert result.errors is None, result.errors
    data = result.data["sendAiAssistMessage"]  # pyright: ignore[reportOptionalSubscript]
    assert data["turn"]["status"] == "pending"
    assert data["conversation"]["activeTurn"]["id"] == str(turn.id)
    assert data["userMessage"]["content"] == [{"type": "text", "text": "List my resources"}]
    assert "raw provider blocks" not in str(result.data)
    service.start_turn.assert_awaited_once()
    assert service.start_turn.await_args.kwargs["integration_id"] == integration_id
    assert authorization.call_args.args[1] == "Bearer session.jwt"
    # the tools' token outlives the longest response
    assert authorization.call_args.args[2].total_seconds() == 660
    runner.start.assert_called_once_with(turn.id, "Bearer minted")
    assert order == ["commit", "start"]


@pytest.mark.asyncio
async def test_messages_query_hides_provider_content(mock_user_dto, ai_assist_enabled):
    _, _, message = _rows()
    service = Mock(spec=AiAssistService)
    service.list_messages = AsyncMock(return_value=[message])
    with patch(f"{QUERIES}.get_ai_assist_service", return_value=service):
        result = await schema.execute(
            "query($id: UUID!) { aiAssistMessages(conversationId: $id, afterSeq: 3) { id seq role content } }",
            variable_values={"id": str(message.conversation_id)},
            context_value=_context(mock_user_dto),
        )
    assert result.errors is None, result.errors
    assert result.data["aiAssistMessages"][0]["seq"] == 7  # pyright: ignore[reportOptionalSubscript]
    assert "raw provider blocks" not in str(result.data)
    assert service.list_messages.await_args.kwargs["after_seq"] == 3


@pytest.mark.asyncio
async def test_cancel_notifies_the_runner_after_commit(mock_user_dto, ai_assist_enabled):
    _, turn, _ = _rows()
    turn.cancel_requested_at = datetime.now(UTC)
    service = Mock(spec=AiAssistService)
    service.request_cancel = AsyncMock(return_value=turn)
    cancel = AsyncMock()
    with (
        patch(f"{MUTATIONS}.get_ai_assist_service", return_value=service),
        patch(f"{MUTATIONS}.request_cancel_everywhere", cancel),
    ):
        result = await schema.execute(
            "mutation($id: UUID!) { cancelAiAssistTurn(turnId: $id) { id status } }",
            variable_values={"id": str(turn.id)},
            context_value=_context(mock_user_dto),
        )
    assert result.errors is None, result.errors
    cancel.assert_awaited_once_with(turn.id)


class _FakeHub:
    def __init__(self, messages: list[dict[str, Any]]):
        self.messages = messages
        self.topics: list[str] = []

    @asynccontextmanager
    async def subscribe(self, topic: str):
        self.topics.append(topic)

        async def _iterate():
            for message in self.messages:
                yield message

        yield _iterate()


def _subscription_setup(monkeypatch, user, conversation: Any):
    from graphql_api.modules.ai_assist import subscriptions as module

    crud = Mock()
    crud.get_conversation = AsyncMock(return_value=conversation)

    @asynccontextmanager
    async def fake_session():
        yield Mock()

    async def authenticate(info):
        info.context["user"] = user
        return user

    monkeypatch.setattr(module, "authenticate_subscription", authenticate)
    monkeypatch.setattr(module, "get_async_session", fake_session)
    monkeypatch.setattr(module, "AiAssistCRUD", lambda session: crud)
    return module


STREAM = "subscription($id: UUID!) { aiAssistStream(conversationId: $id) { type seq text kind entities } }"


@pytest.mark.asyncio
async def test_stream_forwards_events_of_own_conversation(monkeypatch, mock_user_dto, ai_assist_enabled):
    conversation_id = uuid4()
    module = _subscription_setup(monkeypatch, mock_user_dto, SimpleNamespace(id=conversation_id))
    hub = _FakeHub(
        [
            {"type": "delta", "seq": 1, "conversation_id": "c", "turn_id": "t", "kind": "text", "text": "Hi"},
            {"type": "tool_finished", "seq": 2, "conversation_id": "c", "turn_id": "t", "entities": [{"id": "r"}]},
        ]
    )
    monkeypatch.setattr(module.pubsub, "hub", hub)

    result = await schema.subscribe(STREAM, variable_values={"id": str(conversation_id)}, context_value={})
    events = [item async for item in result]  # pyright: ignore[reportGeneralTypeIssues]

    assert hub.topics == [f"ai_assist.{conversation_id}"]
    payloads = [(event.data or {})["aiAssistStream"] for event in events]
    assert [payload["type"] for payload in payloads] == ["delta", "tool_finished"]
    assert payloads[0]["text"] == "Hi"
    assert payloads[1]["entities"] == [{"id": "r"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("disabled_flag", ["websocket", "ai_assist"])
async def test_stream_requires_flags(monkeypatch, mock_user_dto, ai_assist_enabled, disabled_flag):
    _subscription_setup(monkeypatch, mock_user_dto, SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(InfrakitchenConfig(), disabled_flag, False)
    result = await schema.subscribe(STREAM, variable_values={"id": str(uuid4())}, context_value={})
    events = [item async for item in result]  # pyright: ignore[reportGeneralTypeIssues]
    assert events[0].errors


@pytest.mark.asyncio
async def test_stream_rejects_other_users_conversation(monkeypatch, mock_user_dto, ai_assist_enabled):
    _subscription_setup(monkeypatch, mock_user_dto, None)
    result = await schema.subscribe(STREAM, variable_values={"id": str(uuid4())}, context_value={})
    events = [item async for item in result]  # pyright: ignore[reportGeneralTypeIssues]
    assert "Conversation not found" in (events[0].errors or [])[0].message


@pytest.mark.asyncio
async def test_global_config_exposes_ai_assist(mock_user_dto, ai_assist_enabled):
    general_settings = Mock()
    general_settings.get = AsyncMock(return_value="")
    announcements = Mock()
    announcements.get_active = AsyncMock(return_value=[])
    with (
        patch("graphql_api.modules.config.queries.get_general_settings_service", return_value=general_settings),
        patch("graphql_api.modules.config.queries.get_announcement_service", return_value=announcements),
    ):
        result = await schema.execute(
            "{ globalConfig { aiAssist cloudProviderRegistry } }",
            context_value=_context(mock_user_dto),
        )
    assert result.errors is None, result.errors
    config = result.data["globalConfig"]  # pyright: ignore[reportOptionalSubscript]
    assert config["aiAssist"] is True
    assert "anthropic" not in config["cloudProviderRegistry"]
    assert "gemini" not in config["cloudProviderRegistry"]
    assert "llamacpp" not in config["cloudProviderRegistry"]
