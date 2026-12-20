"""MCP tool annotations: how clients (and AI assist) tell reading tools from tools that change things."""

from mcp_types import ToolAnnotations

READ_ONLY = ToolAnnotations(read_only_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False)
# lifecycle actions can destroy, reject or disable an entity
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True)
