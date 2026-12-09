from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from application.ai_assist.prompts import DEFAULT_INSTRUCTIONS
from application.general_settings.crud import GeneralSettingsCRUD
from application.general_settings.model import (
    AI_ASSIST_SETTING,
    AI_ASSIST_SETTINGS_ID,
    AiAssistSettingsDTO,
    GeneralSettings,
)
from application.general_settings.service import AiAssistSettingsService, GeneralSettingsService
from core.users.model import UserDTO


def make_service(stored: Any = None) -> tuple[AiAssistSettingsService, Mock, Mock]:
    crud = Mock(spec=GeneralSettingsCRUD)
    row = None if stored is None else GeneralSettings(key=AI_ASSIST_SETTING.key, value=stored)
    crud.get_by_key = AsyncMock(return_value=row)
    crud.upsert = AsyncMock()
    settings = GeneralSettingsService(crud=crud, audit_log_handler=Mock(create_log=AsyncMock()))
    audit_log = Mock(create_log=AsyncMock())
    return AiAssistSettingsService(settings=settings, audit_log_handler=audit_log), crud, audit_log


def as_user(requester: SimpleNamespace) -> UserDTO:
    return cast(UserDTO, cast(object, requester))


def values(**overrides: Any) -> dict[str, Any]:
    return AiAssistSettingsDTO().model_dump() | overrides


async def test_until_saved_the_defaults_apply():
    service, crud, _ = make_service()

    settings = await service.get()

    crud.get_by_key.assert_awaited_once_with("ai_assist")
    assert settings == AiAssistSettingsDTO()
    assert settings.instructions is None
    assert settings.max_tool_iterations == 25
    assert settings.turn_lease_seconds == 90


async def test_values_saved_before_a_field_existed_get_its_default():
    service, _, _ = make_service({"max_tokens": 4096})

    settings = await service.get()

    assert settings.max_tokens == 4096
    assert settings.max_tool_iterations == 25


async def test_update_saves_the_values_and_logs_what_changed():
    service, crud, audit_log = make_service()
    requester = SimpleNamespace(id=uuid4())

    saved = await service.update(values(max_tokens=8000, instructions="  Be brief.  "), as_user(requester))

    assert saved.max_tokens == 8000
    assert saved.instructions == "Be brief."
    stored, updated_by = crud.upsert.call_args.args
    assert updated_by == requester.id
    assert stored["ai_assist"]["max_tokens"] == 8000
    assert stored["ai_assist"]["instructions"] == "Be brief."
    log = audit_log.create_log.call_args
    assert log.args[:3] == (AI_ASSIST_SETTINGS_ID, requester.id, "update")
    assert log.kwargs["action_metadata"] == {"max_tokens": 8000, "instructions": "Be brief."}


@pytest.mark.parametrize("instructions", [None, "", "   ", DEFAULT_INSTRUCTIONS, f"\n{DEFAULT_INSTRUCTIONS}\n"])
async def test_the_built_in_instructions_are_stored_as_none(instructions):
    """So installs that never customized them get a better default in a later release."""
    service, crud, audit_log = make_service({"instructions": "Old custom text."})

    saved = await service.update(values(instructions=instructions), as_user(SimpleNamespace(id=uuid4())))

    assert saved.instructions is None
    assert crud.upsert.call_args.args[0]["ai_assist"]["instructions"] is None
    assert audit_log.create_log.call_args.kwargs["action_metadata"] == {"instructions": None}


async def test_an_unchanged_update_writes_no_audit_log():
    service, crud, audit_log = make_service()

    _ = await service.update(values(), as_user(SimpleNamespace(id=uuid4())))

    crud.upsert.assert_awaited_once()
    audit_log.create_log.assert_not_awaited()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"max_tool_iterations": 0}, "max_tool_iterations: Input should be greater than or equal to 1"),
        ({"max_tokens": 500000}, "max_tokens: Input should be less than or equal to 128000"),
        ({"instructions": "x" * 20001}, "instructions: String should have at most 20000 characters"),
        ({"turn_timeout_seconds": 60, "tool_timeout_seconds": 120}, "tool timeout cannot be longer"),
        ({"turn_lease_seconds": 50, "heartbeat_seconds": 20}, "at least 3 times the heartbeat"),
    ],
)
async def test_invalid_values_are_rejected_and_nothing_is_saved(overrides, message):
    service, crud, audit_log = make_service()

    with pytest.raises(ValueError, match=message):
        _ = await service.update(values(**overrides), as_user(SimpleNamespace(id=uuid4())))

    crud.upsert.assert_not_awaited()
    audit_log.create_log.assert_not_awaited()


def test_stored_values_that_no_longer_fit_fall_back_to_the_defaults():
    assert AI_ASSIST_SETTING.parse({"max_tokens": -1}) == AiAssistSettingsDTO()
    with pytest.raises(ValidationError):
        _ = AiAssistSettingsDTO(heartbeat_seconds=60, turn_lease_seconds=90)
