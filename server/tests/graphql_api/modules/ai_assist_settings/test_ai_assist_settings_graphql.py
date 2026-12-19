from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from application.ai_assist.prompts import DEFAULT_INSTRUCTIONS
from application.general_settings.model import AiAssistSettingsDTO
from graphql_api.schema import schema

AI_ASSIST_SETTINGS_QUERY = """
    query AiAssistSettings {
        aiAssistSettings { instructions instructionsCustomized defaultInstructions maxToolIterations maxTokens }
    }
"""

UPDATE_AI_ASSIST_SETTINGS_MUTATION = """
    mutation UpdateAiAssistSettings($input: AiAssistSettingsInput!) {
        updateAiAssistSettings(input: $input) { instructions instructionsCustomized maxTokens }
    }
"""

INPUT = {
    "instructions": "Be brief.",
    "maxToolIterations": 25,
    "turnTimeoutSeconds": 900,
    "toolTimeoutSeconds": 120,
    "maxToolResultChars": 40000,
    "maxTokens": 8000,
    "maxParallelToolCalls": 4,
    "maxActiveTurnsPerUser": 2,
    "maxInputChars": 100000,
    "turnLeaseSeconds": 90,
    "heartbeatSeconds": 20,
    "streamFlushMs": 100,
    "maxJsonRetries": 2,
}


def make_context(user):
    request = Mock()
    request.state = SimpleNamespace(user=user)
    return {"session": AsyncMock(), "user": user, "request": request}


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.ai_assist_settings.queries.get_ai_assist_settings_service")
async def test_ai_assist_settings_show_the_built_in_instructions_until_customized(
    mock_get_service, mock_is_super_admin, mocked_user
):
    mock_is_super_admin.return_value = True
    mock_get_service.return_value = Mock(get=AsyncMock(return_value=AiAssistSettingsDTO()))

    result = await schema.execute(AI_ASSIST_SETTINGS_QUERY, context_value=make_context(mocked_user))

    assert result.errors is None
    assert result.data is not None
    assert result.data["aiAssistSettings"] == {
        "instructions": DEFAULT_INSTRUCTIONS,
        "instructionsCustomized": False,
        "defaultInstructions": DEFAULT_INSTRUCTIONS,
        "maxToolIterations": 25,
        "maxTokens": 64000,
    }


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.ai_assist_settings.queries.get_ai_assist_settings_service")
async def test_ai_assist_settings_are_admin_only(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = False

    result = await schema.execute(AI_ASSIST_SETTINGS_QUERY, context_value=make_context(mocked_user))

    assert result.errors is not None
    assert "super admin" in result.errors[0].message
    mock_get_service.assert_not_called()


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.ai_assist_settings.mutations.get_ai_assist_settings_service")
async def test_update_ai_assist_settings_passes_every_value(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    service = Mock(update=AsyncMock(return_value=AiAssistSettingsDTO(instructions="Be brief.", max_tokens=8000)))
    mock_get_service.return_value = service

    result = await schema.execute(
        UPDATE_AI_ASSIST_SETTINGS_MUTATION, variable_values={"input": INPUT}, context_value=make_context(mocked_user)
    )

    assert result.errors is None
    assert result.data is not None
    assert result.data["updateAiAssistSettings"] == {
        "instructions": "Be brief.",
        "instructionsCustomized": True,
        "maxTokens": 8000,
    }
    sent = service.update.call_args.args[0]
    assert sent == AiAssistSettingsDTO(instructions="Be brief.", max_tokens=8000).model_dump()


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.ai_assist_settings.mutations.get_ai_assist_settings_service")
async def test_update_ai_assist_settings_reports_invalid_values(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    mock_get_service.return_value = Mock(
        update=AsyncMock(side_effect=ValueError("max_tokens: Input should be less than or equal to 128000"))
    )

    result = await schema.execute(
        UPDATE_AI_ASSIST_SETTINGS_MUTATION,
        variable_values={"input": INPUT | {"maxTokens": 500000}},
        context_value=make_context(mocked_user),
    )

    assert result.errors is not None
    assert "max_tokens" in result.errors[0].message
