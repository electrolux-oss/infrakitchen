from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.general_settings.crud import GeneralSettingsCRUD
from application.general_settings.model import (
    GENERAL_SETTINGS_ID,
    MCP_OPTIONS_SETTING,
    PLATFORM_NAME_SUFFIX,
    PLATFORM_NAME_SUFFIX_MAX_LENGTH,
    GeneralSettings,
    McpSettingsDTO,
    platform_name,
)
from application.general_settings.service import GeneralSettingsService
from core.users.model import UserDTO


def make_service(stored: dict[str, Any]) -> tuple[GeneralSettingsService, Mock, Mock]:
    crud = Mock(spec=GeneralSettingsCRUD)
    rows = {key: GeneralSettings(key=key, value=value) for key, value in stored.items()}
    crud.get_by_key = AsyncMock(side_effect=lambda key: rows.get(key))
    crud.upsert = AsyncMock()
    audit_log_handler = Mock(create_log=AsyncMock())
    return GeneralSettingsService(crud=crud, audit_log_handler=audit_log_handler), crud, audit_log_handler


def as_user(requester: SimpleNamespace) -> UserDTO:
    return cast(UserDTO, cast(object, requester))


async def test_platform_name_suffix_is_empty_until_saved():
    service, crud, _ = make_service({})

    assert await service.get(PLATFORM_NAME_SUFFIX) == ""
    crud.get_by_key.assert_awaited_once_with("platform_name_suffix")


async def test_get_returns_the_stored_value():
    service, _, _ = make_service({"platform_name_suffix": "Acme"})

    assert await service.get(PLATFORM_NAME_SUFFIX) == "Acme"


async def test_a_stored_value_that_no_longer_fits_the_type_falls_back_to_the_default():
    service, _, _ = make_service({"platform_name_suffix": {"old": "shape"}})

    assert await service.get(PLATFORM_NAME_SUFFIX) == ""


@pytest.mark.parametrize(("suffix", "expected"), [("", "InfraKitchen"), ("Acme", "InfraKitchen Acme")])
def test_platform_name_always_starts_with_infrakitchen(suffix: str, expected: str):
    assert platform_name(suffix) == expected


async def test_save_stores_without_an_audit_log():
    service, crud, audit_log_handler = make_service({})
    requester = SimpleNamespace(id=uuid4())

    saved = await service.save({MCP_OPTIONS_SETTING: McpSettingsDTO()}, as_user(requester))

    assert saved == {"mcp_options": McpSettingsDTO()}
    crud.upsert.assert_awaited_once_with({"mcp_options": {"enabled": {}}}, requester.id)
    audit_log_handler.create_log.assert_not_awaited()


async def test_update_validates_saves_and_writes_an_audit_log():
    service, crud, audit_log_handler = make_service({})
    requester = SimpleNamespace(id=uuid4())

    saved = await service.update({PLATFORM_NAME_SUFFIX: "  Acme "}, as_user(requester))

    assert saved == {"platform_name_suffix": "Acme"}
    crud.upsert.assert_awaited_once_with({"platform_name_suffix": "Acme"}, requester.id)
    log = audit_log_handler.create_log.call_args
    assert log.args[:3] == (GENERAL_SETTINGS_ID, requester.id, "update")
    assert log.kwargs["action_metadata"] == {"platform_name_suffix": "Acme"}


@pytest.mark.parametrize("value", ["", "   "])
async def test_update_accepts_an_empty_suffix(value: str):
    service, crud, _ = make_service({"platform_name_suffix": "Acme"})
    requester = SimpleNamespace(id=uuid4())

    saved = await service.update({PLATFORM_NAME_SUFFIX: value}, as_user(requester))

    assert saved == {"platform_name_suffix": ""}
    crud.upsert.assert_awaited_once_with({"platform_name_suffix": ""}, requester.id)


async def test_update_rejects_a_too_long_suffix():
    service, crud, audit_log_handler = make_service({})

    with pytest.raises(ValueError, match="platform_name_suffix"):
        await service.update(
            {PLATFORM_NAME_SUFFIX: "x" * (PLATFORM_NAME_SUFFIX_MAX_LENGTH + 1)}, as_user(SimpleNamespace(id=uuid4()))
        )

    crud.upsert.assert_not_awaited()
    audit_log_handler.create_log.assert_not_awaited()
