from typing import Any

from pydantic import BaseModel

from .aws import AwsCostClient
from .azure import AzureCostClient
from .base import CostClient
from .datadog import DatadogCostClient
from .gcp import GcpCostClient
from .mongo_atlas import MongoAtlasCostClient

# integration provider -> cost client, the registry of the providers that can be a cost source
COST_CLIENTS: dict[str, type[CostClient[Any]]] = {
    client.provider: client
    for client in (AwsCostClient, AzureCostClient, GcpCostClient, DatadogCostClient, MongoAtlasCostClient)
}

# Cloud integration providers that can be used as a cost source
SUPPORTED_PROVIDERS: tuple[str, ...] = tuple(COST_CLIENTS)


def get_cost_client_class(provider: str) -> type[CostClient[Any]] | None:
    return COST_CLIENTS.get(provider)


def parse_settings(provider: str, settings: dict[str, Any] | None) -> BaseModel:
    """The provider specific settings of a cost source, validated."""
    client_class = get_cost_client_class(provider)
    if client_class is None:
        raise ValueError(f"Provider {provider} is not supported as a cost source")
    return client_class.settings_model.model_validate(settings or {})


__all__ = ["COST_CLIENTS", "SUPPORTED_PROVIDERS", "CostClient", "get_cost_client_class", "parse_settings"]
