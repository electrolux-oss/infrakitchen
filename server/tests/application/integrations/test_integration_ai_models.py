from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest

from application.integrations.model import Integration
from application.integrations.schema import GeminiIntegrationConfig
from application.providers.gemini import GeminiProvider
from core import EncryptedSecretStr
from core.adapters.ai_types import AIModelInfo, AIProviderError
from core.constants import ModelStatus
from core.errors import CannotProceed, EntityNotFound

MODELS = [AIModelInfo(id="gemini-4-hydrogen", display_name="Gemini 4 Hydrogen")]


def _adapter(models: list[AIModelInfo] | None = None, error: Exception | None = None) -> Mock:
    adapter = Mock(spec=GeminiProvider)
    adapter.authenticate = AsyncMock()
    adapter.aclose = AsyncMock()
    adapter.list_models = AsyncMock(return_value=models or MODELS, side_effect=error)
    return adapter


def _saved_gemini(mocked_user, api_key: str = "AIza-saved") -> Integration:
    return Integration(
        id=uuid4(),
        name="Gemini",
        integration_type="ai",
        integration_provider="gemini",
        description="",
        labels=[],
        revision_number=1,
        status=ModelStatus.ENABLED,
        created_by=mocked_user.id,
        creator=mocked_user,
        configuration={
            "integration_provider": "gemini",
            "gemini_api_key": EncryptedSecretStr(api_key).get_encrypted_value(),
            "gemini_model": "gemini-4-hydrogen",
        },
        updated_at=datetime.now(),
        created_at=datetime.now(),
    )


@pytest.mark.asyncio
@patch("core.adapters.functions.get_integration_adapter", new_callable=AsyncMock)
async def test_lists_models_for_an_unsaved_configuration(mock_get_adapter, mock_integration_service):
    adapter = _adapter()
    mock_get_adapter.return_value = adapter

    result = await mock_integration_service.list_ai_models("gemini", {"gemini_api_key": "AIza-new"})

    assert result == MODELS
    provider, config = mock_get_adapter.await_args.args
    assert provider == "gemini"
    assert isinstance(config, GeminiIntegrationConfig)
    assert config.gemini_api_key.get_decrypted_value() == "AIza-new"
    adapter.authenticate.assert_awaited_once()
    # the client the listing opened is closed again
    adapter.aclose.assert_awaited_once()


@pytest.mark.asyncio
@patch("core.adapters.functions.get_integration_adapter", new_callable=AsyncMock)
async def test_masked_key_uses_the_saved_one(
    mock_get_adapter, mock_integration_service, mock_integration_crud, mocked_user
):
    saved = _saved_gemini(mocked_user)
    mock_integration_crud.get_by_id.return_value = saved
    mock_get_adapter.return_value = _adapter()

    _ = await mock_integration_service.list_ai_models(
        "gemini", {"gemini_api_key": "**********", "gemini_model": "gemini-4-neon"}, saved.id
    )

    config = mock_get_adapter.await_args.args[1]
    assert config.gemini_api_key.get_decrypted_value() == "AIza-saved"
    assert config.gemini_model == "gemini-4-neon"


@pytest.mark.asyncio
@patch("core.adapters.functions.get_integration_adapter", new_callable=AsyncMock)
async def test_a_typed_key_replaces_the_saved_one(
    mock_get_adapter, mock_integration_service, mock_integration_crud, mocked_user
):
    saved = _saved_gemini(mocked_user)
    mock_integration_crud.get_by_id.return_value = saved
    mock_get_adapter.return_value = _adapter()

    _ = await mock_integration_service.list_ai_models("gemini", {"gemini_api_key": "AIza-typed"}, saved.id)

    assert mock_get_adapter.await_args.args[1].gemini_api_key.get_decrypted_value() == "AIza-typed"


def _saved_llamacpp(mocked_user) -> Integration:
    saved = _saved_gemini(mocked_user)
    saved.integration_provider = "llamacpp"
    saved.configuration = {
        "integration_provider": "llamacpp",
        "llamacpp_base_url": "http://llama.internal:8080",
        "llamacpp_api_key": EncryptedSecretStr("llama-saved").get_encrypted_value(),
    }
    return saved


@pytest.mark.asyncio
@patch("core.adapters.functions.get_integration_adapter", new_callable=AsyncMock)
async def test_masked_key_is_not_sent_to_another_server(
    mock_get_adapter, mock_integration_service, mock_integration_crud, mocked_user
):
    """The saved key goes only where the saved integration sends it, not to a URL typed in the form."""
    saved = _saved_llamacpp(mocked_user)
    mock_integration_crud.get_by_id.return_value = saved
    mock_get_adapter.return_value = _adapter()

    with pytest.raises(ValueError, match="server URL changed"):
        _ = await mock_integration_service.list_ai_models(
            "llamacpp", {"llamacpp_base_url": "http://elsewhere:8080", "llamacpp_api_key": "**********"}, saved.id
        )
    mock_get_adapter.assert_not_awaited()

    # same server: the saved key is used
    _ = await mock_integration_service.list_ai_models(
        "llamacpp", {"llamacpp_base_url": "http://llama.internal:8080/v1", "llamacpp_api_key": "**********"}, saved.id
    )
    assert mock_get_adapter.await_args.args[1].llamacpp_api_key.get_decrypted_value() == "llama-saved"


@pytest.mark.asyncio
async def test_missing_saved_integration(mock_integration_service, mock_integration_crud):
    mock_integration_crud.get_by_id.return_value = None
    with pytest.raises(EntityNotFound):
        _ = await mock_integration_service.list_ai_models("gemini", {"gemini_api_key": "***"}, uuid4())


@pytest.mark.asyncio
async def test_saved_integration_of_another_provider(
    mock_integration_service, mock_integration_crud, mocked_integration
):
    mock_integration_crud.get_by_id.return_value = mocked_integration  # aws
    with pytest.raises(ValueError, match="cannot change"):
        _ = await mock_integration_service.list_ai_models("gemini", {"gemini_api_key": "k"}, mocked_integration.id)


@pytest.mark.asyncio
async def test_rejects_non_ai_providers(mock_integration_service):
    with pytest.raises(ValueError, match="not an AI provider"):
        _ = await mock_integration_service.list_ai_models("aws", {"aws_account": "123456789012"})


@pytest.mark.asyncio
@patch("core.adapters.functions.get_integration_adapter", new_callable=AsyncMock)
async def test_provider_errors_are_reported(mock_get_adapter, mock_integration_service):
    adapter = _adapter(error=AIProviderError("bad key", "auth"))
    mock_get_adapter.return_value = adapter
    with pytest.raises(CannotProceed, match="Could not list models: bad key"):
        _ = await mock_integration_service.list_ai_models("gemini", {"gemini_api_key": "k"})
    adapter.aclose.assert_awaited_once()
