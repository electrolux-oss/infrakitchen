from enum import StrEnum

ENTITY_NAME = "finops_cost_source"
BUDGET_ENTITY_NAME = "finops_budget"
ANNOTATION_ENTITY_NAME = "finops_annotation"
# Casbin entity guarding everything cost related (api:cost)
PERMISSION_ENTITY = "cost"

DEFAULT_CURRENCY = "USD"


class SyncStatus(StrEnum):
    NEVER = "never"
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    OK = "ok"
    ERROR = "error"
