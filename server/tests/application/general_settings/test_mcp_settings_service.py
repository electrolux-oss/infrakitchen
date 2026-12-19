from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.general_settings.crud import GeneralSettingsCRUD
from application.general_settings.mcp_catalog import MCP_ENTITIES, MCP_OPTIONS
from application.general_settings.model import MCP_OPTIONS_SETTING, MCP_SETTINGS_ID, GeneralSettings, McpSettingsDTO
from application.general_settings.service import GeneralSettingsService, McpSettingsService
from core.users.model import UserDTO


def make_service(stored: Any = None) -> tuple[McpSettingsService, Mock, Mock]:
    crud = Mock(spec=GeneralSettingsCRUD)
    row = None if stored is None else GeneralSettings(key=MCP_OPTIONS_SETTING.key, value=stored)
    crud.get_by_key = AsyncMock(return_value=row)
    crud.upsert = AsyncMock()
    settings = GeneralSettingsService(crud=crud, audit_log_handler=Mock(create_log=AsyncMock()))
    audit_log = Mock(create_log=AsyncMock())
    return McpSettingsService(settings=settings, audit_log_handler=audit_log), crud, audit_log


def as_user(requester: SimpleNamespace) -> UserDTO:
    return cast(UserDTO, cast(object, requester))


DESTRUCTIVE = {option.key for option in MCP_OPTIONS if option.destructive}


async def test_until_saved_only_destructive_actions_are_off():
    service, crud, _ = make_service()

    settings = await service.get()

    crud.get_by_key.assert_awaited_once_with("mcp_options")
    assert settings.disabled_keys() == DESTRUCTIVE
    assert {"resource:destroy", "resource:cascade_destroy", "resource:delete"} <= settings.disabled_keys()
    assert settings.is_enabled("graphql_query")


async def test_saved_choices_override_the_defaults_and_unknown_options_are_ignored():
    service, _, _ = make_service({"enabled": {"resource:destroy": True, "removed_tool": True}})

    settings = await service.get()

    assert settings.enabled == {"resource:destroy": True}
    assert not settings.is_enabled("storage:destroy")
    assert not settings.is_enabled("resource:download")


async def test_update_changes_only_the_listed_options_and_writes_an_audit_log():
    service, crud, audit_log = make_service({"enabled": {"resource:destroy": True}})
    requester = SimpleNamespace(id=uuid4())

    saved = await service.update({"graphql_query": False, "storage:destroy": True}, as_user(requester))

    # resource:destroy keeps its saved state; the other destructive actions keep their default (off)
    assert saved.disabled_keys() == (DESTRUCTIVE - {"resource:destroy", "storage:destroy"}) | {"graphql_query"}
    values, updated_by = crud.upsert.call_args.args
    assert updated_by == requester.id
    assert values == {
        "mcp_options": {"enabled": {"graphql_query": False, "resource:destroy": True, "storage:destroy": True}}
    }
    log = audit_log.create_log.call_args
    assert log.args[:3] == (MCP_SETTINGS_ID, requester.id, "update")
    assert log.kwargs["action_metadata"] == {"enabled": ["storage:destroy"], "disabled": ["graphql_query"]}


async def test_an_empty_update_never_turns_destructive_actions_on():
    """A client that leaves an option out (e.g. a page loaded before it existed) must not enable it."""
    service, crud, _ = make_service()

    saved = await service.update({}, as_user(SimpleNamespace(id=uuid4())))

    assert saved.disabled_keys() == DESTRUCTIVE
    assert crud.upsert.call_args.args[0] == {"mcp_options": {"enabled": {}}}


async def test_turning_an_option_back_to_its_default_stops_storing_it():
    service, crud, _ = make_service({"enabled": {"graphql_query": False}})

    await service.update({"graphql_query": True}, as_user(SimpleNamespace(id=uuid4())))

    assert crud.upsert.call_args.args[0] == {"mcp_options": {"enabled": {}}}


async def test_update_rejects_unknown_options():
    service, crud, audit_log = make_service()

    with pytest.raises(ValueError, match="Unknown MCP options: resource:download"):
        await service.update({"resource:download": True}, as_user(SimpleNamespace(id=uuid4())))

    crud.upsert.assert_not_awaited()
    audit_log.create_log.assert_not_awaited()


def test_enabled_actions_lists_the_actions_that_are_on_in_catalog_order():
    settings = McpSettingsDTO(enabled={"resource:approve": False, "resource:destroy": True})

    actions = settings.enabled_actions("resource")

    assert "approve" not in actions
    assert "destroy" in actions
    # delete and cascade destroy stay at their default: off
    assert "delete" not in actions and "cascade_destroy" not in actions
    catalog_order = [action.value for action in MCP_ENTITIES["resource"].actions]
    assert actions == [action for action in catalog_order if action in actions]
    assert settings.enabled_actions("unknown") == []


def test_offers_tool_follows_the_switches():
    settings = McpSettingsDTO(
        enabled={
            "graphql_query": False,
            "template:disable": False,
            "template:enable": False,
        }
    )

    assert settings.offers_tool("get_schema")
    assert not settings.offers_tool("graphql_query")
    # a patch_action tool is offered while one of its actions is on (template delete is off by default)
    assert settings.offers_tool("patch_action_resource")
    assert not settings.offers_tool("patch_action_template")
    # anything outside the catalog never is
    assert not settings.offers_tool("unknown_tool")
