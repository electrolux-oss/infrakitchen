from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import UUID, BigInteger, Date, Row, cast, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from application.integrations.model import Integration
from core.audit_logs.handler import AuditLogHandler
from core.audit_logs.model import AuditLog
from core.users.model import User

from .model import AiAssistTurn, AiAssistTurnStatus

AUDIT_MODEL = "ai_assist"
AUDIT_ACTION = "respond"


async def record_turn_usage(session: AsyncSession, turn: AiAssistTurn) -> None:
    """Write what a finished response used to the audit log, which outlives the chat and tells who used how much.

    The entity is the integration the response was billed to; the turn itself goes with its chat.

    Only counts are kept, never what was asked. The integration's name is stored as well, so the
    row stays readable after the integration is deleted.
    """
    integration = await session.get(Integration, turn.integration_id) if turn.integration_id else None
    await AuditLogHandler(session, AUDIT_MODEL).create_log(
        entity_id=turn.integration_id or turn.id,
        requester_id=turn.user_id,
        action=AUDIT_ACTION,
        action_metadata={
            "integration_id": str(turn.integration_id) if turn.integration_id else None,
            "integration_name": integration.name if integration else None,
            "provider": turn.provider,
            "model": turn.model,
            "status": str(turn.status),
            **(turn.usage or {}),
        },
        set_current=False,
    )


def _meta(key: str) -> ColumnElement[str]:
    return AuditLog.action_metadata[key].as_string()


def _total(key: str) -> ColumnElement[Any]:
    """Sum of a number in the metadata of the rows; rows without it count as 0."""
    return func.coalesce(func.sum(cast(_meta(key), BigInteger)), 0)


def _in_range(start: datetime, end: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        AuditLog.model == AUDIT_MODEL,
        AuditLog.action == AUDIT_ACTION,
        AuditLog.created_at >= start,
        AuditLog.created_at < end,
    )


async def usage_by_user(session: AsyncSession, start: datetime, end: datetime) -> Sequence[Row[Any]]:
    """Responses finished in the range, totalled per user, integration and model, heaviest first."""
    integration_id = _meta("integration_id")
    integration_name = _meta("integration_name")
    provider = _meta("provider")
    model = _meta("model")
    input_tokens = _total("input_tokens").label("input_tokens")
    output_tokens = _total("output_tokens").label("output_tokens")
    statement = (
        select(
            AuditLog.user_id,
            User.identifier.label("user_identifier"),
            User.display_name.label("user_display_name"),
            Integration.id.label("integration_id"),
            integration_name.label("integration_name"),
            provider.label("provider"),
            model.label("model"),
            func.count().label("responses"),
            func.count().filter(_meta("status") == AiAssistTurnStatus.ERROR).label("errors"),
            input_tokens,
            output_tokens,
            _total("cache_read_input_tokens").label("cache_read_tokens"),
            _total("cache_creation_input_tokens").label("cache_write_tokens"),
            _total("tool_calls").label("tool_calls"),
            _total("write_calls").label("write_calls"),
        )
        .join(User, User.id == AuditLog.user_id)
        # an integration that was deleted has no row: its stored name still shows
        .outerjoin(Integration, Integration.id == cast(integration_id, UUID(as_uuid=True)))
        .where(*_in_range(start, end))
        .group_by(
            AuditLog.user_id, User.identifier, User.display_name, Integration.id, integration_name, provider, model
        )
        .order_by(desc(input_tokens + output_tokens), User.identifier)
    )
    return (await session.execute(statement)).all()


async def usage_by_day(session: AsyncSession, start: datetime, end: datetime) -> Sequence[Row[Any]]:
    """Responses finished in the range, totalled per day (UTC)."""
    day = cast(func.timezone("UTC", AuditLog.created_at), Date).label("day")
    statement = (
        select(
            day,
            func.count().label("responses"),
            _total("input_tokens").label("input_tokens"),
            _total("output_tokens").label("output_tokens"),
        )
        .where(*_in_range(start, end))
        .group_by(day)
        .order_by(day)
    )
    return (await session.execute(statement)).all()
