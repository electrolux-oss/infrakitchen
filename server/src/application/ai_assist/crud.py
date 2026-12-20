from datetime import datetime, timedelta
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from .model import ACTIVE_TURN_STATUSES, AiAssistMessage, AiAssistTurn, AiConversation


class TurnLease(NamedTuple):
    """What a runner learns from extending the lease of its turn."""

    # False when the turn already ended, e.g. another process marked it interrupted
    active: bool
    cancel_requested_at: datetime | None = None


class AiAssistCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    # --- conversations ---

    async def get_conversation(self, conversation_id: UUID | str, user_id: UUID | str) -> AiConversation | None:
        statement = select(AiConversation).where(
            AiConversation.id == conversation_id, AiConversation.user_id == user_id
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list_conversations(self, user_id: UUID | str, offset: int = 0, limit: int = 50) -> list[AiConversation]:
        statement = (
            select(AiConversation)
            .where(AiConversation.user_id == user_id)
            .order_by(AiConversation.updated_at.desc(), AiConversation.id)
            .offset(offset)
            .limit(limit)
        )
        return list((await self.session.execute(statement)).scalars().all())

    async def create_conversation(self, body: dict[str, Any]) -> AiConversation:
        conversation = AiConversation(**body)
        self.session.add(conversation)
        await self.session.flush()
        await self.session.refresh(conversation)
        return conversation

    async def delete_conversation(self, conversation: AiConversation) -> None:
        await self.session.delete(conversation)
        await self.session.flush()

    async def touch_conversation(self, conversation_id: UUID | str) -> datetime | None:
        """Bump ``updated_at`` to the database time, and set it on the loaded conversation too.

        A plain ORM UPDATE with ``func.now()`` expires ``updated_at`` on the loaded object; reading it
        afterwards would lazy-load, which fails under asyncio (MissingGreenlet).
        """
        result = await self.session.execute(
            update(AiConversation)
            .where(AiConversation.id == conversation_id)
            .values(updated_at=func.now())
            .returning(AiConversation.updated_at),
            execution_options={"synchronize_session": False},
        )
        updated_at = result.scalar_one_or_none()
        conversation = self.session.identity_map.get(
            self.session.identity_key(AiConversation, UUID(str(conversation_id)))
        )
        if updated_at is not None and isinstance(conversation, AiConversation):
            set_committed_value(conversation, "updated_at", updated_at)
        return updated_at

    # --- turns ---

    async def get_turn(self, turn_id: UUID | str, lock: bool = False) -> AiAssistTurn | None:
        """A turn; with ``lock``, its row stays locked until the transaction ends."""
        if not lock:
            return await self.session.get(AiAssistTurn, turn_id)
        statement = select(AiAssistTurn).where(AiAssistTurn.id == turn_id).with_for_update()
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def lock_active_turn(self, turn_id: UUID | str) -> bool:
        """Lock a turn's row if it is still active, so it cannot be expired meanwhile."""
        statement = select(AiAssistTurn.status).where(AiAssistTurn.id == turn_id).with_for_update()
        status = (await self.session.execute(statement)).scalar_one_or_none()
        return status in ACTIVE_TURN_STATUSES

    async def get_active_turn(self, conversation_id: UUID | str) -> AiAssistTurn | None:
        statement = select(AiAssistTurn).where(
            AiAssistTurn.conversation_id == conversation_id, AiAssistTurn.status.in_(ACTIVE_TURN_STATUSES)
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_latest_turns(self, conversation_ids: list[UUID]) -> dict[UUID, AiAssistTurn]:
        """The most recent turn of each conversation. A turn in progress is always the most recent one."""
        if not conversation_ids:
            return {}
        statement = (
            select(AiAssistTurn)
            .where(AiAssistTurn.conversation_id.in_(conversation_ids))
            .order_by(AiAssistTurn.conversation_id, AiAssistTurn.created_at.desc())
            .distinct(AiAssistTurn.conversation_id)
        )
        return {turn.conversation_id: turn for turn in (await self.session.execute(statement)).scalars().all()}

    async def count_active_turns_of_user(self, user_id: UUID | str) -> int:
        statement = (
            select(func.count())
            .select_from(AiAssistTurn)
            .where(AiAssistTurn.user_id == user_id, AiAssistTurn.status.in_(ACTIVE_TURN_STATUSES))
        )
        return (await self.session.execute(statement)).scalar_one() or 0

    async def get_stale_turns(
        self,
        lease_seconds: int,
        conversation_ids: list[UUID] | None = None,
        user_id: UUID | str | None = None,
    ) -> list[AiAssistTurn]:
        """Active turns whose runner stopped reporting: no heartbeat (or never started) for ``lease_seconds``.

        Measured with the database clock, which also stamps the heartbeats. Narrowed to some
        conversations and/or the turns one account started. Rows another transaction holds (a runner
        saving a step) are skipped.
        """
        statement = select(AiAssistTurn).where(
            AiAssistTurn.status.in_(ACTIVE_TURN_STATUSES),
            func.coalesce(AiAssistTurn.heartbeat_at, AiAssistTurn.created_at)
            < func.now() - timedelta(seconds=lease_seconds),
        )
        if conversation_ids is not None:
            if not conversation_ids:
                return []
            statement = statement.where(AiAssistTurn.conversation_id.in_(conversation_ids))
        if user_id is not None:
            statement = statement.where(AiAssistTurn.user_id == user_id)
        return list((await self.session.execute(statement.with_for_update(skip_locked=True))).scalars().all())

    async def create_turn(self, body: dict[str, Any]) -> AiAssistTurn:
        turn = AiAssistTurn(**body)
        self.session.add(turn)
        await self.session.flush()
        await self.session.refresh(turn)
        return turn

    async def heartbeat(self, turn_id: UUID | str) -> TurnLease:
        """Extend the lease of a turn that is still active."""
        statement = (
            update(AiAssistTurn)
            .where(AiAssistTurn.id == turn_id, AiAssistTurn.status.in_(ACTIVE_TURN_STATUSES))
            .values(heartbeat_at=func.now())
            .returning(AiAssistTurn.cancel_requested_at)
        )
        # a loaded turn keeps its attributes; expiring them would lazy-load under asyncio
        result = await self.session.execute(statement, execution_options={"synchronize_session": False})
        row = result.one_or_none()
        if row is None:
            return TurnLease(active=False)
        return TurnLease(active=True, cancel_requested_at=row[0])

    # --- messages ---

    async def append_message(self, body: dict[str, Any]) -> AiAssistMessage:
        message = AiAssistMessage(**body)
        self.session.add(message)
        await self.session.flush()
        await self.session.refresh(message)
        return message

    async def list_messages(
        self,
        conversation_id: UUID | str,
        after_seq: int | None = None,
        limit: int | None = None,
        turn_id: UUID | str | None = None,
    ) -> list[AiAssistMessage]:
        """Messages in order, only one turn's with ``turn_id``."""
        statement = select(AiAssistMessage).where(AiAssistMessage.conversation_id == conversation_id)
        if turn_id is not None:
            statement = statement.where(AiAssistMessage.turn_id == turn_id)
        if after_seq is not None:
            statement = statement.where(AiAssistMessage.seq > after_seq)
        statement = statement.order_by(AiAssistMessage.seq)
        if limit is not None:
            statement = statement.limit(limit)
        return list((await self.session.execute(statement)).scalars().all())
