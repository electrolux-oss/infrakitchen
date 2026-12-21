from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from application.ai_assist.crud import AiAssistCRUD
from application.ai_assist.history import dump_blocks
from application.ai_assist.model import AiAssistTurn, AiAssistTurnStatus
from application.ai_assist.service import INTERRUPTED_TOOL_RESULT, AiAssistService
from application.ai_assist.usage import record_turn_usage, usage_by_day, usage_by_user
from application.general_settings.model import AiAssistSettingsDTO
from core.adapters.ai_types import AIToolCallBlock
from core.constants.model import ModelStatus
from core.errors import AccessDenied, BusinessLogicError, EntityNotFound
from core.users.model import UserDTO

ACCESS = "application.ai_assist.service.user_has_access_to_entity"


def _user() -> UserDTO:
    return UserDTO(id=uuid4(), identifier="alice", provider="local")


@pytest.fixture(autouse=True)
def recorded_usage():
    with patch("application.ai_assist.service.record_turn_usage", AsyncMock()) as recorded:
        yield recorded


def _integration(**overrides):
    values = {
        "id": uuid4(),
        "integration_type": "ai",
        "integration_provider": "anthropic",
        "status": ModelStatus.ENABLED,
        "configuration": {"integration_provider": "anthropic", "anthropic_api_key": "k"},
    }
    return SimpleNamespace(**(values | overrides))


def _service(integration=None, settings: AiAssistSettingsDTO | None = None):
    crud = Mock(spec=AiAssistCRUD)
    for name in (
        "get_conversation",
        "create_conversation",
        "get_active_turn",
        "count_active_turns_of_user",
        "create_turn",
        "append_message",
        "touch_conversation",
        "get_stale_turns",
        "list_messages",
        "get_turn",
    ):
        setattr(crud, name, AsyncMock())
    crud.get_active_turn.return_value = None
    crud.count_active_turns_of_user.return_value = 0
    crud.get_stale_turns.return_value = []
    integration_crud = Mock()
    integration_crud.get_by_id = AsyncMock(return_value=integration)
    session = Mock()
    session.flush = AsyncMock()
    settings_service = Mock(get=AsyncMock(return_value=settings or AiAssistSettingsDTO()))
    service = AiAssistService(
        crud=crud, integration_crud=integration_crud, session=session, settings_service=settings_service
    )
    return service, crud


@pytest.mark.asyncio
async def test_other_users_conversation_is_not_found():
    service, crud = _service()
    crud.get_conversation.return_value = None
    with pytest.raises(EntityNotFound):
        _ = await service.get_conversation(uuid4(), _user())


@pytest.mark.asyncio
async def test_integration_must_be_readable_enabled_ai():
    user = _user()

    service, _ = _service(_integration(integration_type="cloud"))
    with pytest.raises(EntityNotFound):
        _ = await service.resolve_ai_integration(uuid4(), user)

    service, _ = _service(_integration())
    with patch(ACCESS, AsyncMock(return_value=False)), pytest.raises(AccessDenied):
        _ = await service.resolve_ai_integration(uuid4(), user)

    service, _ = _service(_integration(status=ModelStatus.DISABLED))
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError):
        _ = await service.resolve_ai_integration(uuid4(), user)

    integration = _integration()
    service, _ = _service(integration)
    with patch(ACCESS, AsyncMock(return_value=True)) as access:
        assert await service.resolve_ai_integration(integration.id, user) is integration
    access.assert_awaited_once_with(user, integration.id, "read", "integration")


@pytest.mark.asyncio
async def test_start_turn_creates_conversation_turn_and_message():
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    conversation = SimpleNamespace(id=uuid4(), integration_id=integration.id, title="")
    crud.create_conversation.return_value = conversation
    crud.create_turn.return_value = SimpleNamespace(id=uuid4())
    crud.append_message.return_value = SimpleNamespace(id=uuid4())

    with patch(ACCESS, AsyncMock(return_value=True)):
        _, _, _ = await service.start_turn(user, "  List my resources  ", integration_id=integration.id)

    assert crud.create_conversation.await_args.args[0]["title"] == "List my resources"
    assert crud.create_conversation.await_args.args[0]["user_id"] == user.id
    turn_body = crud.create_turn.await_args.args[0]
    assert turn_body["status"] == "pending"
    assert turn_body["provider"] == "anthropic"
    assert turn_body["model"] == "claude-opus-5-5"
    message_body = crud.append_message.await_args.args[0]
    assert message_body["role"] == "user"
    assert [block["type"] for block in message_body["content"]] == ["context", "text"]
    assert message_body["content"][1]["text"] == "List my resources"


@pytest.mark.asyncio
async def test_start_turn_validation():
    user = _user()
    service, crud = _service(_integration())
    with pytest.raises(ValueError, match="empty"):
        _ = await service.start_turn(user, "   ", integration_id=uuid4())
    with pytest.raises(ValueError, match="AI integration"):
        _ = await service.start_turn(user, "hi")

    crud.get_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=uuid4(), title="t")
    crud.get_active_turn.return_value = SimpleNamespace(id=uuid4())
    with pytest.raises(BusinessLogicError, match="already in progress"):
        _ = await service.start_turn(user, "hi", conversation_id=uuid4())


@pytest.mark.asyncio
async def test_concurrent_start_hits_the_unique_index():
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.get_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=integration.id, title="t")
    crud.create_turn.side_effect = IntegrityError("insert", {}, Exception("duplicate"))
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError, match="already in progress"):
        _ = await service.start_turn(user, "hi", conversation_id=uuid4())


@pytest.mark.asyncio
async def test_per_user_limit():
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.create_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=integration.id, title="")
    crud.count_active_turns_of_user.return_value = 2
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError, match="too many"):
        _ = await service.start_turn(user, "hi", integration_id=integration.id)


@pytest.mark.asyncio
async def test_message_limits_come_from_the_ai_assist_settings():
    user = _user()
    integration = _integration()
    settings = AiAssistSettingsDTO(max_input_chars=1000, max_active_turns_per_user=1)
    service, crud = _service(integration, settings)
    with pytest.raises(ValueError, match="longer than 1000 characters"):
        _ = await service.start_turn(user, "x" * 1001, integration_id=integration.id)

    crud.create_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=integration.id, title="")
    crud.count_active_turns_of_user.return_value = 1
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError, match="too many"):
        _ = await service.start_turn(user, "hi", integration_id=integration.id)
    # read once per request
    service.settings_service.get.assert_awaited_once()  # pyright: ignore[reportAttributeAccessIssue]


@pytest.mark.asyncio
async def test_stale_turns_are_interrupted_and_repaired():
    service, crud = _service()
    turn = SimpleNamespace(id=uuid4(), conversation_id=uuid4(), status="running", stop_reason=None, error=None)
    crud.get_stale_turns.return_value = [turn]
    call = AIToolCallBlock(id="c1", name="graphql_query", input={})
    crud.list_messages.return_value = [
        SimpleNamespace(
            role="assistant", content=dump_blocks([call]), provider="anthropic", model=None, provider_content=[]
        )
    ]

    expired = await service.expire_stale_turns(conversation_ids=[turn.conversation_id])

    assert expired == [turn]
    assert turn.status == "error"
    assert turn.stop_reason == "interrupted"
    assert isinstance(turn.finished_at, datetime) and turn.finished_at.tzinfo == UTC
    repair = crud.append_message.await_args.args[0]
    assert repair["role"] == "tool"
    assert repair["content"][0]["tool_call_id"] == "c1"
    assert repair["content"][0]["is_error"] is True
    # the call may have run before the server went away; the model must not assume it did not
    assert repair["content"][0]["content"] == INTERRUPTED_TOOL_RESULT
    # only the interrupted turn is read; earlier turns were closed when they ended
    assert crud.list_messages.await_args.kwargs["turn_id"] == turn.id
    # the lease is passed on, so the database measures it with its own clock
    assert crud.get_stale_turns.await_args.args[0] == AiAssistSettingsDTO().turn_lease_seconds


@pytest.mark.asyncio
async def test_a_crashed_response_elsewhere_does_not_block_a_new_chat():
    """Responses a crash left "running" in other conversations are expired before the per-user limit."""
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.create_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=integration.id, title="")
    crud.create_turn.return_value = SimpleNamespace(id=uuid4())
    crud.append_message.return_value = SimpleNamespace(id=uuid4())
    crashed = [
        SimpleNamespace(id=uuid4(), conversation_id=uuid4(), status="running", stop_reason=None, error=None)
        for _ in range(2)
    ]
    crud.get_stale_turns.return_value = crashed
    crud.count_active_turns_of_user.side_effect = lambda _: sum(turn.status == "running" for turn in crashed)

    with patch(ACCESS, AsyncMock(return_value=True)):
        _ = await service.start_turn(user, "hi", integration_id=integration.id)

    assert crud.get_stale_turns.await_args.kwargs["user_id"] == user.id
    assert [turn.status for turn in crashed] == ["error", "error"]


@pytest.mark.asyncio
async def test_switching_integration_uses_its_model():
    user = _user()
    gemini = _integration(
        integration_provider="gemini",
        configuration={"integration_provider": "gemini", "gemini_api_key": "k"},
    )
    service, crud = _service(gemini)
    conversation = SimpleNamespace(id=uuid4(), integration_id=uuid4(), title="t")
    crud.get_conversation.return_value = conversation
    crud.create_turn.return_value = SimpleNamespace(id=uuid4())
    crud.append_message.return_value = SimpleNamespace(id=uuid4())

    with patch(ACCESS, AsyncMock(return_value=True)):
        _ = await service.start_turn(user, "hi", conversation_id=conversation.id, integration_id=gemini.id)

    assert conversation.integration_id == gemini.id
    assert crud.create_turn.await_args.args[0]["model"] == "gemini-4-hydrogen"


@pytest.mark.asyncio
async def test_stale_turns_are_measured_with_the_database_clock():
    """Heartbeats are stamped by the database, so the lease is compared with its clock, not the API's."""
    session = Mock()
    result = Mock()
    result.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(return_value=result)

    _ = await AiAssistCRUD(session).get_stale_turns(90, user_id=uuid4())

    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "now()" in sql


@pytest.mark.asyncio
async def test_usage_is_for_those_who_set_up_integrations():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2026, 2, 1, tzinfo=UTC)
    service, _crud = _service()
    by_user = AsyncMock(return_value=["user"])
    by_day = AsyncMock(return_value=["day"])

    with (
        patch("application.ai_assist.service.usage_by_user", by_user),
        patch("application.ai_assist.service.usage_by_day", by_day),
    ):
        with patch("application.ai_assist.service.user_has_access_to_api", AsyncMock(return_value=False)):
            with pytest.raises(AccessDenied):
                _ = await service.usage(_user(), start, end)
        by_user.assert_not_awaited()

        with patch("application.ai_assist.service.user_has_access_to_api", AsyncMock(return_value=True)) as access:
            assert await service.usage(_user(), start, end) == (["user"], ["day"])
        assert access.await_args and access.await_args.args[1:] == ("integration", "write")
        with patch("application.ai_assist.service.user_has_access_to_api", AsyncMock(return_value=True)):
            with pytest.raises(BusinessLogicError):
                _ = await service.usage(_user(), end, start)


@pytest.mark.asyncio
async def test_usage_queries_read_the_audit_log_and_compile_for_postgres():
    session = Mock()
    result = Mock()
    result.all.return_value = []
    session.execute = AsyncMock(return_value=result)
    start, end = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)

    _ = await usage_by_user(session, start, end)
    _ = await usage_by_day(session, start, end)

    for call in session.execute.await_args_list:
        assert "audit_logs" in str(call.args[0].compile(dialect=postgresql.dialect()))


@pytest.mark.asyncio
async def test_finished_response_is_recorded_in_the_audit_log():
    """Usage outlives the chat, so it is written to the audit log, with counts only."""
    turn = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        integration_id=uuid4(),
        provider="bedrock",
        model="m",
        status=AiAssistTurnStatus.COMPLETE,
        usage={"input_tokens": 10, "output_tokens": 5},
    )
    session = Mock()
    session.get = AsyncMock(return_value=SimpleNamespace(name="Team Bedrock"))
    session.flush = AsyncMock()

    await record_turn_usage(session, cast(AiAssistTurn, cast(object, turn)))

    log = session.add.call_args.args[0]
    assert (log.model, log.action, log.user_id, log.entity_id) == (
        "ai_assist",
        "respond",
        turn.user_id,
        turn.integration_id,
    )
    assert log.action_metadata["integration_name"] == "Team Bedrock"
    assert log.action_metadata["input_tokens"] == 10
    assert log.action_metadata["status"] == "complete"
