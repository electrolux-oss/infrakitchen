import logging
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from application.general_settings.model import AiAssistSettingsDTO
from application.general_settings.service import AiAssistSettingsService
from application.integrations.crud import IntegrationCRUD
from application.integrations.model import Integration
from core.adapters.ai_types import AIContextBlock, AIMessage, AITextBlock
from core.adapters.functions import get_ai_adapter
from core.adapters.provider_adapters import ai_provider_names
from core.config import Settings
from core.constants.model import ModelStatus
from core.errors import AccessDenied, BusinessLogicError, EntityNotFound
from core.users.accounts import primary_user_id
from core.users.functions import user_has_access_to_api, user_has_access_to_entity
from core.users.model import UserDTO

from .crud import AiAssistCRUD
from .history import dump_blocks, error_results, to_ai_message, unanswered_tool_calls
from .model import AiAssistMessage, AiAssistTurn, AiAssistTurnStatus, AiConversation
from .prompts import turn_context
from .usage import record_turn_usage, usage_by_day, usage_by_user

logger = logging.getLogger(__name__)

TITLE_MAX_CHARS = 80
INTERRUPTED_MESSAGE = "The response was interrupted (the server stopped or restarted). Send the message again."
# results of tool calls that may have run: the call can have committed a change before the response stopped
INTERRUPTED_TOOL_RESULT = (
    "The response was interrupted around this tool call; it may or may not have run. "
    "Check the current state before calling it again."
)
STOPPED_TOOL_RESULT = (
    "The response stopped while this tool was running; it may have finished its work. "
    "Check the current state before calling it again."
)


def _title_from(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= TITLE_MAX_CHARS else line[: TITLE_MAX_CHARS - 1].rstrip() + "…"


class AiAssistService:
    def __init__(
        self,
        crud: AiAssistCRUD,
        integration_crud: IntegrationCRUD,
        session: AsyncSession,
        settings_service: AiAssistSettingsService,
    ):
        self.crud: AiAssistCRUD = crud
        self.integration_crud: IntegrationCRUD = integration_crud
        self.session: AsyncSession = session
        self.settings_service: AiAssistSettingsService = settings_service
        self._settings: AiAssistSettingsDTO | None = None

    async def settings(self) -> AiAssistSettingsDTO:
        """The AI assist settings (Settings → AI Assist), read once per request."""
        if self._settings is None:
            self._settings = await self.settings_service.get()
        return self._settings

    # --- conversations ---

    async def get_conversation(self, conversation_id: UUID | str, requester: UserDTO) -> AiConversation:
        conversation = await self.crud.get_conversation(conversation_id, primary_user_id(requester))
        if conversation is None:
            raise EntityNotFound("Conversation not found")
        return conversation

    async def list_conversations(self, requester: UserDTO, offset: int = 0, limit: int = 50) -> list[AiConversation]:
        return await self.crud.list_conversations(primary_user_id(requester), offset=offset, limit=limit)

    async def get_latest_turns(self, conversation_ids: list[UUID]) -> dict[UUID, AiAssistTurn]:
        """The most recent response of each conversation; the one in progress, if any."""
        return await self.crud.get_latest_turns(conversation_ids)

    async def get_integrations(self, integration_ids: set[UUID]) -> dict[UUID, Integration]:
        """The integrations conversations use, for their name and provider."""
        if not integration_ids:
            return {}
        integrations = await self.integration_crud.get_all(
            restrict_ids={str(integration_id) for integration_id in integration_ids},
            fields={"id": None, "name": None, "integration_provider": None},
        )
        return {integration.id: integration for integration in integrations}

    async def delete_conversation(self, conversation_id: UUID | str, requester: UserDTO) -> UUID | None:
        """Delete a conversation. Returns the id of its response in progress, which the caller must cancel."""
        conversation = await self.get_conversation(conversation_id, requester)
        active = await self.crud.get_active_turn(conversation.id)
        active_turn_id = active.id if active is not None else None
        await self.crud.delete_conversation(conversation)
        return active_turn_id

    async def list_messages(
        self,
        conversation_id: UUID | str,
        requester: UserDTO,
        after_seq: int | None = None,
        limit: int | None = None,
    ) -> list[AiAssistMessage]:
        conversation = await self.get_conversation(conversation_id, requester)
        return await self.crud.list_messages(conversation.id, after_seq=after_seq, limit=limit)

    async def get_turn(self, turn_id: UUID | str, requester: UserDTO) -> AiAssistTurn:
        turn = await self.crud.get_turn(turn_id)
        if turn is None:
            raise EntityNotFound("Response not found")
        _ = await self.get_conversation(turn.conversation_id, requester)
        return turn

    # --- integrations ---

    async def resolve_ai_integration(self, integration_id: UUID | str, requester: UserDTO) -> Integration:
        """The AI integration to chat with, if the user may use it."""
        integration = await self.integration_crud.get_by_id(integration_id)
        if integration is None or integration.integration_type != "ai":
            raise EntityNotFound("AI integration not found")
        if not await user_has_access_to_entity(requester, integration.id, "read", "integration"):
            raise AccessDenied("You do not have access to this AI integration.")
        if integration.status != ModelStatus.ENABLED:
            raise BusinessLogicError("This AI integration is disabled.", error_code="AI_INTEGRATION_DISABLED")
        if integration.integration_provider not in ai_provider_names():
            raise BusinessLogicError(
                f"AI provider {integration.integration_provider} is not supported.",
                error_code="AI_PROVIDER_UNSUPPORTED",
            )
        return integration

    # --- turns ---

    async def start_turn(
        self,
        requester: UserDTO,
        text: str,
        conversation_id: UUID | None = None,
        integration_id: UUID | None = None,
    ) -> tuple[AiConversation, AiAssistTurn, AiAssistMessage]:
        """Store the user's message and a pending response. The caller commits, then starts the runner."""
        settings = await self.settings()
        text = text.strip()
        if not text:
            raise ValueError("The message is empty.")
        if len(text) > settings.max_input_chars:
            raise ValueError(f"The message is longer than {settings.max_input_chars} characters.")

        owner_id = primary_user_id(requester)
        # responses a crash or restart left "running" do not count, in this or other conversations
        _ = await self.expire_stale_turns(user_id=requester.id)
        if conversation_id is not None:
            conversation = await self.get_conversation(conversation_id, requester)
            if await self.crud.get_active_turn(conversation.id) is not None:
                raise BusinessLogicError(
                    "A response is already in progress in this conversation.", error_code="AI_TURN_IN_PROGRESS"
                )
            if integration_id is not None:
                conversation.integration_id = integration_id
        else:
            if integration_id is None:
                raise ValueError("Choose an AI integration to start a conversation.")
            conversation = await self.crud.create_conversation(
                {
                    "user_id": owner_id,
                    "integration_id": integration_id,
                    "title": _title_from(text),
                }
            )

        if conversation.integration_id is None:
            raise ValueError("The AI integration of this conversation was deleted. Choose another one.")
        integration = await self.resolve_ai_integration(conversation.integration_id, requester)

        if await self.crud.count_active_turns_of_user(requester.id) >= settings.max_active_turns_per_user:
            raise BusinessLogicError(
                "You have too many responses in progress. Wait for one to finish.", error_code="AI_TOO_MANY_TURNS"
            )

        # only reads the model; no client is opened
        adapter = await get_ai_adapter(integration.integration_provider, integration.configuration)

        if not conversation.title:
            conversation.title = _title_from(text)
        try:
            turn = await self.crud.create_turn(
                {
                    "conversation_id": conversation.id,
                    "user_id": requester.id,
                    "integration_id": integration.id,
                    "provider": integration.integration_provider,
                    "model": adapter.default_model,
                    "status": AiAssistTurnStatus.PENDING,
                }
            )
        except IntegrityError as e:
            raise BusinessLogicError(
                "A response is already in progress in this conversation.", error_code="AI_TURN_IN_PROGRESS"
            ) from e

        user_message = AIMessage(
            role="user",
            content=[AIContextBlock(text=turn_context(Settings().INFRAKITCHEN_URL)), AITextBlock(text=text)],
        )
        message = await self.crud.append_message(
            {
                "conversation_id": conversation.id,
                "turn_id": turn.id,
                "role": "user",
                "content": dump_blocks(user_message.content),
            }
        )
        await self.crud.touch_conversation(conversation.id)
        return conversation, turn, message

    async def usage(
        self, requester: UserDTO, start: datetime, end: datetime
    ) -> tuple[Sequence[Row[Any]], Sequence[Row[Any]]]:
        """Token usage per user and per day. Only for those who set up AI integrations, as they pay for it."""
        if not await user_has_access_to_api(requester, "integration", "write"):
            raise AccessDenied("Access denied")
        if end <= start:
            raise BusinessLogicError("The end of the range must be after its start")
        return await usage_by_user(self.session, start, end), await usage_by_day(self.session, start, end)

    async def request_cancel(self, turn_id: UUID | str, requester: UserDTO) -> AiAssistTurn:
        """Mark a response for cancelling. The caller commits, then notifies the process running it."""
        turn = await self.get_turn(turn_id, requester)
        if turn.status in (AiAssistTurnStatus.PENDING, AiAssistTurnStatus.RUNNING) and turn.cancel_requested_at is None:
            turn.cancel_requested_at = datetime.now(UTC)
            await self.session.flush()
        return turn

    async def expire_stale_turns(
        self, conversation_ids: list[UUID] | None = None, user_id: UUID | str | None = None
    ) -> list[AiAssistTurn]:
        """Responses whose runner stopped reporting (a crash or restart) are marked interrupted.

        Limited to some conversations and/or the responses one account started. Tool calls they
        left without a result get an error result, so the history can be replayed.
        """
        lease_seconds = (await self.settings()).turn_lease_seconds
        stale = await self.crud.get_stale_turns(lease_seconds, conversation_ids=conversation_ids, user_id=user_id)
        for turn in stale:
            logger.warning("AI assist response %s stopped reporting, marking it interrupted", turn.id)
            # whether a tool was running when the runner went away is unknown
            _ = await close_open_tool_calls(self.crud, turn, INTERRUPTED_TOOL_RESULT)
            turn.status = AiAssistTurnStatus.ERROR
            turn.stop_reason = "interrupted"
            turn.error = INTERRUPTED_MESSAGE
            turn.finished_at = datetime.now(UTC)
            await record_turn_usage(self.session, turn)
        if stale:
            await self.session.flush()
        return stale


async def close_open_tool_calls(
    crud: AiAssistCRUD, turn: AiAssistTurn, reason: str, running: Collection[str] = ()
) -> AiAssistMessage | None:
    """Give every tool call of the turn without a result an error result, so the history can be replayed.

    Calls in ``running`` had started when the response stopped; they get ``STOPPED_TOOL_RESULT``, so the
    model does not take a change that may have been made for one that was not. Earlier turns were closed
    when they ended, so only this turn's messages are read.
    """
    rows = await crud.list_messages(turn.conversation_id, turn_id=turn.id)
    missing = unanswered_tool_calls([to_ai_message(row) for row in rows])
    if not missing:
        return None
    results = [
        *error_results([call for call in missing if call.id in running], STOPPED_TOOL_RESULT),
        *error_results([call for call in missing if call.id not in running], reason),
    ]
    body: dict[str, Any] = {
        "conversation_id": turn.conversation_id,
        "turn_id": turn.id,
        "role": "tool",
        "content": dump_blocks(results),
    }
    return await crud.append_message(body)
