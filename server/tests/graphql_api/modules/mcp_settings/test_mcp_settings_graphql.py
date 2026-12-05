from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from application.general_settings.mcp_catalog import MCP_OPTIONS
from application.general_settings.model import McpSettingsDTO
from graphql_api.schema import schema

MCP_SETTINGS_QUERY = """
    query McpSettings {
        mcpSettings { key group label kind destructive enabled }
    }
"""

UPDATE_MCP_SETTINGS_MUTATION = """
    mutation UpdateMcpSettings($changes: [McpOptionChangeInput!]!) {
        updateMcpSettings(changes: $changes) { key enabled }
    }
"""


def make_context(user):
    request = Mock()
    request.state = SimpleNamespace(user=user)
    return {"session": AsyncMock(), "user": user, "request": request}


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.mcp_settings.queries.get_mcp_settings_service")
async def test_mcp_settings_lists_every_option_in_catalog_order(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    mock_get_service.return_value = Mock(get=AsyncMock(return_value=McpSettingsDTO()))

    result = await schema.execute(MCP_SETTINGS_QUERY, context_value=make_context(mocked_user))

    assert result.errors is None
    assert result.data is not None
    options = result.data["mcpSettings"]
    assert [option["key"] for option in options] == [option.key for option in MCP_OPTIONS]
    destroy = next(option for option in options if option["key"] == "resource:destroy")
    assert destroy == {
        "key": "resource:destroy",
        "group": "Resource",
        "label": "Destroy",
        "kind": "action",
        "destructive": True,
        "enabled": False,
    }


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.mcp_settings.queries.get_mcp_settings_service")
async def test_mcp_settings_is_admin_only(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = False

    result = await schema.execute(MCP_SETTINGS_QUERY, context_value=make_context(mocked_user))

    assert result.errors is not None
    assert "super admin" in result.errors[0].message
    mock_get_service.assert_not_called()


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.mcp_settings.mutations.get_mcp_settings_service")
async def test_update_mcp_settings_returns_the_new_state(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    service = Mock(update=AsyncMock(return_value=McpSettingsDTO(enabled={"graphql_query": False})))
    mock_get_service.return_value = service

    result = await schema.execute(
        UPDATE_MCP_SETTINGS_MUTATION,
        variable_values={"changes": [{"key": "graphql_query", "enabled": False}]},
        context_value=make_context(mocked_user),
    )

    assert result.errors is None
    assert result.data is not None
    enabled = {option["key"]: option["enabled"] for option in result.data["updateMcpSettings"]}
    assert enabled["graphql_query"] is False
    assert service.update.call_args.args[0] == {"graphql_query": False}


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.mcp_settings.mutations.get_mcp_settings_service")
async def test_update_mcp_settings_reports_unknown_options(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    mock_get_service.return_value = Mock(update=AsyncMock(side_effect=ValueError("Unknown MCP options: nope")))

    result = await schema.execute(
        UPDATE_MCP_SETTINGS_MUTATION,
        variable_values={"changes": [{"key": "nope", "enabled": False}]},
        context_value=make_context(mocked_user),
    )

    assert result.errors is not None
    assert "Unknown MCP options: nope" in result.errors[0].message


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.mcp_settings.mutations.get_mcp_settings_service")
async def test_update_mcp_settings_is_admin_only(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = False

    result = await schema.execute(
        UPDATE_MCP_SETTINGS_MUTATION,
        variable_values={"changes": []},
        context_value=make_context(mocked_user),
    )

    assert result.errors is not None
    mock_get_service.assert_not_called()
