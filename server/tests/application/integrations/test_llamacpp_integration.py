from unittest.mock import Mock

import pytest
from pydantic import TypeAdapter, ValidationError

from application.integrations.schema import IntegrationConfigType, IntegrationCreate, LlamaCppIntegrationConfig
from core import EncryptedSecretStr


def test_llamacpp_config_defaults_and_secrets():
    config = LlamaCppIntegrationConfig.model_validate({"llamacpp_base_url": "http://llama.internal:8080"})
    assert config.llamacpp_api_key is None
    assert config.llamacpp_model == ""
    assert config.llamacpp_reasoning == "default"
    assert config.llamacpp_max_tokens == 0
    assert config.llamacpp_verify_tls is True
    # the key is optional: a server without --api-key has no secret to store
    assert config.get_secrets() == []

    with_key = LlamaCppIntegrationConfig.model_validate(
        {"llamacpp_base_url": "https://llama.internal", "llamacpp_api_key": "sk-local"}
    )
    assert isinstance(with_key.llamacpp_api_key, EncryptedSecretStr)
    assert with_key.llamacpp_api_key.get_decrypted_value() == "sk-local"
    assert [name for name, _ in with_key.get_secrets()] == ["llamacpp_api_key"]


@pytest.mark.parametrize(
    "configuration",
    [
        {},
        {"llamacpp_base_url": "llama.internal:8080"},
        {"llamacpp_base_url": "http://llama.internal:8080", "llamacpp_max_tokens": -1},
    ],
)
def test_llamacpp_config_rejects_invalid_values(configuration):
    with pytest.raises(ValidationError):
        _ = LlamaCppIntegrationConfig.model_validate(configuration)


def test_llamacpp_config_is_in_the_union():
    config = TypeAdapter(IntegrationConfigType).validate_python(
        {"integration_provider": "llamacpp", "llamacpp_base_url": "http://llama:8080/v1/", "llamacpp_reasoning": "off"}
    )
    assert isinstance(config, LlamaCppIntegrationConfig)
    assert config.llamacpp_base_url == "http://llama:8080"
    assert config.llamacpp_reasoning == "off"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("integration_type", "integration_provider"),
    [("ai", "aws"), ("cloud", "llamacpp")],
)
async def test_create_rejects_mismatched_ai_type_and_provider(
    mock_integration_service, mock_user_dto, integration_type, integration_provider
):
    integration_create = Mock(spec=IntegrationCreate)
    integration_create.integration_type = integration_type
    integration_create.integration_provider = integration_provider
    with pytest.raises(ValueError, match="Invalid integration provider, must be one of") as info:
        await mock_integration_service.create_integration(integration_create, mock_user_dto)
    if integration_type == "ai":
        # the AI providers come from the adapter registry, the same list AI assist uses
        assert all(name in str(info.value) for name in ("anthropic", "gemini", "llamacpp"))
