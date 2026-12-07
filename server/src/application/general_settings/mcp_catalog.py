"""Every operation an AI agent can perform through MCP, each one switchable by an admin.

An option is either a whole MCP tool (keyed by the tool name) or one lifecycle action of a
`patch_action_<entity>` tool (keyed `<entity>:<action>`). The MCP server only lets a call through
when its option is enabled, so a tool or action missing from this catalog is never callable.

Kept free of `mcp_server` imports: `graphql_api.schema` imports this module, and `mcp_server`
imports `graphql_api.schema`.
"""

from dataclasses import dataclass
from typing import Literal

from core.constants.model import ModelActions

McpOptionKind = Literal["tool", "action"]

# never offered to an LLM until an admin turns them on
DESTRUCTIVE_ACTIONS: frozenset[ModelActions] = frozenset(
    {ModelActions.DESTROY, ModelActions.DELETE, ModelActions.CASCADE_DESTROY}
)

READ_TOOLS: dict[str, str] = {
    "list_schema_types": "List schema types",
    "get_schema": "Get schema",
    "graphql_query": "GraphQL query",
    "resource_tree": "Resource tree",
}

DOCS_TOOLS: dict[str, str] = {
    "list_docs": "List docs",
    "read_doc": "Read doc",
}


@dataclass(frozen=True)
class McpEntity:
    """An entity with `create_<entity>` / `patch_<entity>` tools, and the `patch_action_<entity>` actions.

    The MCP server builds its tools from this: the GraphQL `<entity>Action` mutation runs the
    actions, except delete and cascade destroy, which go to `delete<Entity>` and
    `cascadeDestroy<Entity>`.
    """

    label: str
    actions: tuple[ModelActions, ...] = ()


# keyed by the entity name used in the tool names
MCP_ENTITIES: dict[str, McpEntity] = {
    "resource": McpEntity(
        "Resource",
        (
            ModelActions.APPROVE,
            ModelActions.REJECT,
            ModelActions.EXECUTE,
            ModelActions.DRYRUN,
            ModelActions.DRYRUN_WITH_TEMP_STATE,
            ModelActions.CHECK_DRIFT,
            ModelActions.RETRY,
            ModelActions.RECREATE,
            ModelActions.DESTROY,
            ModelActions.CASCADE_DESTROY,
            ModelActions.DELETE,
        ),
    ),
    "template": McpEntity("Template", (ModelActions.DISABLE, ModelActions.ENABLE, ModelActions.DELETE)),
    "source_code": McpEntity(
        "Source code", (ModelActions.SYNC, ModelActions.DISABLE, ModelActions.ENABLE, ModelActions.DELETE)
    ),
    "source_code_version": McpEntity(
        "Source code version", (ModelActions.SYNC, ModelActions.DISABLE, ModelActions.ENABLE, ModelActions.DELETE)
    ),
    "storage": McpEntity(
        "Storage",
        (
            ModelActions.EXECUTE,
            ModelActions.RETRY,
            ModelActions.RECREATE,
            ModelActions.DESTROY,
            ModelActions.DELETE,
        ),
    ),
    "integration": McpEntity("Integration", (ModelActions.DISABLE, ModelActions.ENABLE, ModelActions.DELETE)),
    "executor": McpEntity(
        "Executor",
        (
            ModelActions.EXECUTE,
            ModelActions.DRYRUN,
            ModelActions.RETRY,
            ModelActions.RECREATE,
            ModelActions.DESTROY,
            ModelActions.DELETE,
        ),
    ),
}

ACTION_LABELS: dict[ModelActions, str] = {
    ModelActions.DRYRUN: "Dry run",
    ModelActions.DRYRUN_WITH_TEMP_STATE: "Dry run pending changes",
    ModelActions.CHECK_DRIFT: "Check drift",
    ModelActions.CASCADE_DESTROY: "Cascade destroy",
}

PATCH_ACTION_TOOL_PREFIX = "patch_action_"


@dataclass(frozen=True)
class McpOption:
    key: str
    group: str
    label: str
    kind: McpOptionKind
    destructive: bool = False

    @property
    def default_enabled(self) -> bool:
        return not self.destructive


def action_key(entity: str, action: str) -> str:
    return f"{entity}:{action}"


def normalize_action(action: object) -> str:
    """The lifecycle action a `patch_action_<entity>` call asks for, as the catalog keys it."""
    return action.strip().lower() if isinstance(action, str) else ""


def patch_action_entity(tool_name: str) -> str | None:
    """The entity of a `patch_action_<entity>` tool, or None for any other tool."""
    if not tool_name.startswith(PATCH_ACTION_TOOL_PREFIX):
        return None
    name = tool_name.removeprefix(PATCH_ACTION_TOOL_PREFIX)
    entity = MCP_ENTITIES.get(name)
    return name if entity and entity.actions else None


def _build_options() -> list[McpOption]:
    options = [McpOption(key, "Read & discovery", label, "tool") for key, label in READ_TOOLS.items()]
    options += [McpOption(key, "Documentation", label, "tool") for key, label in DOCS_TOOLS.items()]
    for name, entity in MCP_ENTITIES.items():
        options.append(McpOption(f"create_{name}", entity.label, "Create", "tool"))
        options.append(McpOption(f"patch_{name}", entity.label, "Update", "tool"))
        for action in entity.actions:
            options.append(
                McpOption(
                    action_key(name, action.value),
                    entity.label,
                    ACTION_LABELS.get(action, action.value.capitalize()),
                    "action",
                    destructive=action in DESTRUCTIVE_ACTIONS,
                )
            )
    return options


MCP_OPTIONS: list[McpOption] = _build_options()
MCP_OPTIONS_BY_KEY: dict[str, McpOption] = {option.key: option for option in MCP_OPTIONS}
