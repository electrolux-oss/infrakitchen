from unittest.mock import Mock

import pytest
from pydantic import TypeAdapter

from application.integrations.schema import AnthropicIntegrationConfig, IntegrationConfigType, IntegrationCreate
from core import EncryptedSecretStr


def test_anthropic_config_defaults_and_secrets():
    config = AnthropicIntegrationConfig.model_validate({"anthropic_api_key": "sk-ant-test"})
    assert config.anthropic_model == "claude-opus-5-5"
    assert config.anthropic_effort == "medium"
    assert config.anthropic_server_side_fallback is True
    assert isinstance(config.anthropic_api_key, EncryptedSecretStr)
    assert config.anthropic_api_key.get_decrypted_value() == "sk-ant-test"
    assert [name for name, _ in config.get_secrets()] == ["anthropic_api_key"]
    # a blank model falls back to the default
    assert AnthropicIntegrationConfig.model_validate(
        {"anthropic_api_key": "k", "anthropic_model": " "}
    ).anthropic_model == ("claude-opus-5-5")


def test_anthropic_config_is_in_the_union():
    config = TypeAdapter(IntegrationConfigType).validate_python(
        {"integration_provider": "anthropic", "anthropic_api_key": "k", "anthropic_effort": "high"}
    )
    assert isinstance(config, AnthropicIntegrationConfig)
    assert config.anthropic_effort == "high"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("integration_type", "integration_provider"),
    [("ai", "slack"), ("cloud", "anthropic")],
)
async def test_create_rejects_mismatched_ai_type_and_provider(
    mock_integration_service, mock_user_dto, integration_type, integration_provider
):
    integration_create = Mock(spec=IntegrationCreate)
    integration_create.integration_type = integration_type
    integration_create.integration_provider = integration_provider
    with pytest.raises(ValueError, match="Invalid integration provider, must be one of"):
        await mock_integration_service.create_integration(integration_create, mock_user_dto)
