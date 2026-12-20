import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from core.adapters.ai_types import AIModelInfo, AIProviderError
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider, SecretProviderAdapter
from core.errors import BusinessLogicError, CannotProceed

logger = logging.getLogger(__name__)


async def get_integration_adapter(
    provider: str, config: Any, integration_id: Any = None, **kwargs: Any
) -> IntegrationProvider:
    # TODO: pass integration dto to the adapter instead of just the id
    provider_adapter_cls = IntegrationProvider.adapters.get(provider)
    if provider_adapter_cls:
        return provider_adapter_cls(configuration=config, integration_id=integration_id, **kwargs)

    raise CannotProceed(f"Provider {provider} is not supported")


async def get_ai_adapter(provider: str, config: Any, integration_id: Any = None, **kwargs: Any) -> AIProviderAdapter:
    """The AI assist adapter of an integration, not connected yet (``authenticate`` opens its client)."""
    adapter = await get_integration_adapter(provider, config, integration_id=integration_id, **kwargs)
    if not isinstance(adapter, AIProviderAdapter):
        raise BusinessLogicError(f"{provider} is not an AI provider.", error_code="AI_PROVIDER_UNSUPPORTED")
    return adapter


@asynccontextmanager
async def connected_ai_adapter(
    provider: str, config: Any, integration_id: Any = None, **kwargs: Any
) -> AsyncIterator[AIProviderAdapter]:
    """The AI assist adapter of an integration, authenticated. Its client is closed on exit."""
    adapter = await get_ai_adapter(provider, config, integration_id=integration_id, **kwargs)
    try:
        await adapter.authenticate()
        yield adapter
    finally:
        try:
            await adapter.aclose()
        except Exception as e:
            logger.warning("Could not close the %s client: %s", provider, e)


async def list_ai_models(provider: str, config: Any, integration_id: Any = None, **kwargs: Any) -> list[AIModelInfo]:
    """Models an AI integration's credentials can use."""
    async with connected_ai_adapter(provider, config, integration_id=integration_id, **kwargs) as adapter:
        try:
            return await adapter.list_models()
        except AIProviderError as e:
            raise CannotProceed(f"Could not list models: {e}") from e


async def get_secret_adapter(
    provider: str, config: Any, environment_variables: dict[str, str] | None = None
) -> SecretProviderAdapter:
    secret_provider_adapter_cls = SecretProviderAdapter.adapters.get(provider)
    if secret_provider_adapter_cls:
        return secret_provider_adapter_cls(configuration=config, environment_variables=environment_variables or {})

    raise CannotProceed(f"Provider {provider} is not supported")
