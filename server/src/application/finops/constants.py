from enum import StrEnum

ENTITY_NAME = "finops_cost_source"
BUDGET_ENTITY_NAME = "finops_budget"
# Casbin entity guarding everything cost related (api:cost)
PERMISSION_ENTITY = "cost"

# Provider keys used by the category mappings file (taken from InfraWallet).
# Datadog is missing: its costs all have the same category, see clients/datadog.py
CATEGORY_MAPPING_PROVIDER_KEYS: dict[str, str] = {
    "aws": "aws",
    "azurerm": "azure",
    "gcp": "gcp",
    "mongodb_atlas": "mongoatlas",
}

DEFAULT_CURRENCY = "USD"
UNCATEGORIZED = "Uncategorized"


class SyncStatus(StrEnum):
    NEVER = "never"
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    OK = "ok"
    ERROR = "error"
