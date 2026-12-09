from pydantic import TypeAdapter

from application.integrations.schema import AnthropicIntegrationConfig, IntegrationConfigType
from core import EncryptedSecretStr


def test_anthropic_config_defaults_and_secrets():
    config = AnthropicIntegrationConfig.model_validate({"anthropic_api_key": "sk-ant-test"})
    assert config.anthropic_model == "claude-opus-5-5"
    assert config.anthropic_effort == "medium"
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
