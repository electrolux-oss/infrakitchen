from pydantic import TypeAdapter

from application.integrations.schema import GeminiIntegrationConfig, IntegrationConfigType
from core import EncryptedSecretStr


def test_gemini_config_defaults_and_secrets():
    config = GeminiIntegrationConfig.model_validate({"gemini_api_key": "AIza-test"})
    assert config.gemini_model == "gemini-4-hydrogen"
    assert config.gemini_thinking_level == "default"
    assert isinstance(config.gemini_api_key, EncryptedSecretStr)
    assert config.gemini_api_key.get_decrypted_value() == "AIza-test"
    assert [name for name, _ in config.get_secrets()] == ["gemini_api_key"]


def test_gemini_model_is_normalized():
    assert GeminiIntegrationConfig.model_validate({"gemini_api_key": "k", "gemini_model": " "}).gemini_model == (
        "gemini-4-hydrogen"
    )
    assert (
        GeminiIntegrationConfig.model_validate(
            {"gemini_api_key": "k", "gemini_model": "models/gemini-3.8-flash"}
        ).gemini_model
        == "gemini-3.8-flash"
    )


def test_gemini_config_is_in_the_union():
    config = TypeAdapter(IntegrationConfigType).validate_python(
        {"integration_provider": "gemini", "gemini_api_key": "k", "gemini_thinking_level": "low"}
    )
    assert isinstance(config, GeminiIntegrationConfig)
    assert config.gemini_thinking_level == "low"
