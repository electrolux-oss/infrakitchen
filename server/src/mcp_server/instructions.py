"""Instructions the MCP server gives to agents. AI assist shares the tool part (``TOOL_INSTRUCTIONS``)."""

TOOL_INSTRUCTIONS = """
InfraKitchen manages cloud infrastructure. Use `list_schema_types` and
`get_schema` to discover the GraphQL API, then `graphql_query` to read data.
Use `list_docs` and `read_doc` for narrative documentation.

To stage infrastructure changes, use `create_resource` and `patch_resource`.
Resources are gated by the approval flow: new resources land in
`approval_pending` and wait for a human to approve before any cloud
provisioning happens.

Other write tools (`create_template`, `patch_template`, `create_source_code`,
etc.) take effect immediately — there is no approval gate for these entities.
Use caution when creating or modifying templates, source codes, and storages.

For entities that support lifecycle actions, discover allowed actions first via
their GraphQL `*Actions` query (for example `resourceActions`,
`templateActions`, `sourceCodeActions`, `sourceCodeVersionActions`,
`storageActions`, `integrationActions`, `executorActions`). The corresponding
GraphQL `*Action` mutations exist in the API, and MCP exposes matching
`patch_action_*` tools for supported entities.

Use lifecycle action tools carefully: they can trigger immediate state changes
such as approve, reject, destroy, recreate, or disable when those actions are
allowed for the current entity. `delete` permanently removes an entity record,
and `cascade_destroy` (resources only) immediately starts destroying a resource
and all its descendants, with no approval step.
""".strip()

# MCP clients cache the tool list, so every tool is listed and the admin switches apply when a tool is called
MCP_POLICY_NOTE = """
An InfraKitchen administrator decides which tools and lifecycle actions are
available through MCP. Every tool is listed, but a call to a disabled tool or
action fails with an error saying an administrator turned it off; do not retry
it. By default, destroy, cascade destroy and delete are turned off.
""".strip()

MCP_INSTRUCTIONS = f"{TOOL_INSTRUCTIONS}\n\n{MCP_POLICY_NOTE}\n"
