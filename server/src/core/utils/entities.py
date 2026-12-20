DEFAULT_ENTITIES = [
    "batch_operation",
    "blueprint",
    "workflow",
    "executor",
    "template",
    "resource",
    "resource_temp_state",
    "source_code",
    "source_code_version",
    "integration",
    "storage",
    "secret",
    "log",
    "audit_log",
    "task",
    "revision",
    "constant",
    "cloud_resource",
    "worker",
    "tool",
    "workspace",
    "scheduler_job",
    "entitie",
    "user",
    "permission",
    "variable",
    "validation_rule",
    "label",
    "tree",
    "schema",
    "favorite",
    "subscription",
    "notification_preference",
    "project",
    "service",
    "cost",
    "ai_assist",
]

ADMIN_ENTITIES = [
    "auth_provider",
    "worker_template",
]

INFRA_ENTITIES = [
    "template",
    "source_code",
    "source_code_version",
    "integration",
    "secret",
    "storage",
    "cost",
]


def get_all_entities():
    return DEFAULT_ENTITIES + ADMIN_ENTITIES
