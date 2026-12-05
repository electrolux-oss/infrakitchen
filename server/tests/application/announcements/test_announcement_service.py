from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from application.announcements.crud import AnnouncementCRUD
from application.announcements.model import ANNOUNCEMENT_MESSAGE_MAX_LENGTH, Announcement, AnnouncementColor
from application.announcements.schema import AnnouncementInput
from application.announcements.service import AnnouncementService
from core.errors import EntityNotFound
from core.users.model import UserDTO

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def make_announcement(**fields: Any) -> Announcement:
    values: dict[str, Any] = {
        "id": uuid4(),
        "message": "Maintenance tonight",
        "color": "blue",
        "enabled": True,
        "created_at": NOW,
        "updated_at": NOW,
        **fields,
    }
    return Announcement(**values)


def make_service() -> tuple[AnnouncementService, Mock, Mock]:
    crud = Mock(spec=AnnouncementCRUD)
    crud.create = AsyncMock(side_effect=lambda body: make_announcement(**body))
    crud.update = AsyncMock(side_effect=lambda announcement, body: make_announcement(id=announcement.id, **body))
    crud.delete = AsyncMock()
    audit_log_handler = Mock(create_log=AsyncMock())
    return AnnouncementService(crud=crud, audit_log_handler=audit_log_handler), crud, audit_log_handler


def as_user(requester: SimpleNamespace) -> UserDTO:
    return cast(UserDTO, cast(object, requester))


async def test_get_active_lists_only_enabled_announcements():
    service, crud, _ = make_service()
    crud.get_all = AsyncMock(return_value=[make_announcement(message="One"), make_announcement(message="Two")])

    active = await service.get_active()

    crud.get_all.assert_awaited_once_with(enabled=True)
    assert [announcement.message for announcement in active] == ["One", "Two"]


async def test_create_saves_the_author_and_writes_an_audit_log():
    service, crud, audit_log_handler = make_service()
    requester = SimpleNamespace(id=uuid4())

    created = await service.create(
        AnnouncementInput(message="  Maintenance tonight ", color=AnnouncementColor.orange), as_user(requester)
    )

    body = crud.create.call_args.args[0]
    assert body == {
        "message": "Maintenance tonight",
        "color": "orange",
        "enabled": True,
        "created_by": requester.id,
        "updated_by": requester.id,
    }
    assert created.message == "Maintenance tonight"
    log = audit_log_handler.create_log.call_args
    assert log.args[:3] == (created.id, requester.id, "create")


async def test_update_changes_the_announcement_and_writes_an_audit_log():
    service, crud, audit_log_handler = make_service()
    existing = make_announcement()
    crud.get_by_id = AsyncMock(return_value=existing)
    requester = SimpleNamespace(id=uuid4())

    updated = await service.update(
        existing.id, AnnouncementInput(message="Done", color=AnnouncementColor.green, enabled=False), as_user(requester)
    )

    assert (updated.id, updated.message, updated.color, updated.enabled) == (existing.id, "Done", "green", False)
    assert crud.update.call_args.args[1]["updated_by"] == requester.id
    assert audit_log_handler.create_log.call_args.args[:3] == (existing.id, requester.id, "update")


async def test_update_and_delete_of_a_missing_announcement_fail():
    service, crud, audit_log_handler = make_service()
    crud.get_by_id = AsyncMock(return_value=None)
    requester = as_user(SimpleNamespace(id=uuid4()))

    with pytest.raises(EntityNotFound):
        await service.update(uuid4(), AnnouncementInput(message="x"), requester)
    with pytest.raises(EntityNotFound):
        await service.delete(uuid4(), requester)

    crud.delete.assert_not_awaited()
    audit_log_handler.create_log.assert_not_awaited()


async def test_delete_removes_the_announcement_and_writes_an_audit_log():
    service, crud, audit_log_handler = make_service()
    existing = make_announcement()
    crud.get_by_id = AsyncMock(return_value=existing)
    requester = SimpleNamespace(id=uuid4())

    await service.delete(existing.id, as_user(requester))

    crud.delete.assert_awaited_once_with(existing)
    log = audit_log_handler.create_log.call_args
    assert log.args[:3] == (existing.id, requester.id, "delete")
    assert log.kwargs["action_metadata"] == {"message": "Maintenance tonight"}


@pytest.mark.parametrize(
    "fields",
    [
        {"message": ""},
        {"message": "   "},
        {"message": "x" * (ANNOUNCEMENT_MESSAGE_MAX_LENGTH + 1)},
        {"message": "ok", "color": "pink"},
    ],
)
def test_message_and_color_are_validated(fields: dict[str, Any]):
    with pytest.raises(ValidationError):
        AnnouncementInput.model_validate(fields)
