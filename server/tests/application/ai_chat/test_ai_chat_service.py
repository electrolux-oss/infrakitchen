from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from application.ai_chat.crud import AiChatCRUD
from application.ai_chat.history import dump_blocks
from application.ai_chat.service import AiChatService
from core.adapters.ai_types import AIToolCallBlock
from core.constants.model import ModelStatus
from core.errors import AccessDenied, BusinessLogicError, EntityNotFound
from core.users.model import UserDTO

ACCESS = "application.ai_chat.service.user_has_access_to_entity"


def _user() -> UserDTO:
    return UserDTO(id=uuid4(), identifier="alice", provider="local")


def _integration(**overrides):
    values = {
        "id": uuid4(),
        "integration_type": "ai",
        "integration_provider": "anthropic",
        "status": ModelStatus.ENABLED,
        "configuration": {"integration_provider": "anthropic", "anthropic_api_key": "k"},
    }
    return SimpleNamespace(**(values | overrides))


def _service(integration=None):
    crud = Mock(spec=AiChatCRUD)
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
    session = Mock()
    session.get = AsyncMock(return_value=integration)
    session.flush = AsyncMock()
    return AiChatService(crud=crud, session=session), crud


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
    conversation = SimpleNamespace(id=uuid4(), integration_id=integration.id, model=None, title="")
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

    crud.get_conversation.return_value = SimpleNamespace(id=uuid4(), integration_id=uuid4(), model=None, title="t")
    crud.get_active_turn.return_value = SimpleNamespace(id=uuid4())
    with pytest.raises(BusinessLogicError, match="already in progress"):
        _ = await service.start_turn(user, "hi", conversation_id=uuid4())


@pytest.mark.asyncio
async def test_concurrent_start_hits_the_unique_index():
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.get_conversation.return_value = SimpleNamespace(
        id=uuid4(), integration_id=integration.id, model=None, title="t"
    )
    crud.create_turn.side_effect = IntegrityError("insert", {}, Exception("duplicate"))
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError, match="already in progress"):
        _ = await service.start_turn(user, "hi", conversation_id=uuid4())


@pytest.mark.asyncio
async def test_per_user_limit():
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.create_conversation.return_value = SimpleNamespace(
        id=uuid4(), integration_id=integration.id, model=None, title=""
    )
    crud.count_active_turns_of_user.return_value = 2
    with patch(ACCESS, AsyncMock(return_value=True)), pytest.raises(BusinessLogicError, match="too many"):
        _ = await service.start_turn(user, "hi", integration_id=integration.id)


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


@pytest.mark.asyncio
async def test_a_crashed_response_elsewhere_does_not_block_a_new_chat():
    """Responses a crash left "running" in other conversations are expired before the per-user limit."""
    user = _user()
    integration = _integration()
    service, crud = _service(integration)
    crud.create_conversation.return_value = SimpleNamespace(
        id=uuid4(), integration_id=integration.id, model=None, title=""
    )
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
async def test_switching_integration_resets_the_model():
    user = _user()
    gemini = _integration(
        integration_provider="gemini",
        configuration={"integration_provider": "gemini", "gemini_api_key": "k"},
    )
    service, crud = _service(gemini)
    conversation = SimpleNamespace(id=uuid4(), integration_id=uuid4(), model="claude-opus-5-5", title="t")
    crud.get_conversation.return_value = conversation
    crud.create_turn.return_value = SimpleNamespace(id=uuid4())
    crud.append_message.return_value = SimpleNamespace(id=uuid4())

    with patch(ACCESS, AsyncMock(return_value=True)):
        _ = await service.start_turn(user, "hi", conversation_id=conversation.id, integration_id=gemini.id)

    # the Claude model of the previous integration is not sent to Gemini
    assert conversation.integration_id == gemini.id
    assert conversation.model is None
    assert crud.create_turn.await_args.args[0]["model"] == "gemini-4-hydrogen"

    # a model picked together with the new integration is kept
    conversation.integration_id = uuid4()
    with patch(ACCESS, AsyncMock(return_value=True)):
        _ = await service.start_turn(
            user, "hi", conversation_id=conversation.id, integration_id=gemini.id, model="gemini-4-neon"
        )
    assert conversation.model == "gemini-4-neon"
