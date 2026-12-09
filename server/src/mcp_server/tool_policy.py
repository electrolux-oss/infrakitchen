"""Admin-controlled limits on what AI agents may do through MCP.

Every tool and every lifecycle action is an option in `application.general_settings.mcp_catalog`, which an
admin turns on or off in Settings → MCP. The switches are enforced on `tools/call` only: a call to
a disabled tool is rejected, and a `patch_action_<entity>` call is rejected unless its action is in
the catalog for that entity and enabled. Anything not in the catalog is denied, so a new tool or
action stays unreachable until it gets a switch. Reading a `docs://` resource follows the `read_doc`
switch, so turning the documentation tools off also hides the docs served as resources.

The same switches apply to AI assist, which calls these tools in-process through `FastMCP.call_tool`
(it runs this middleware too). AI assist also leaves tools and actions that are off out of the tool
list it sends the model (`McpSettingsDTO.offers_tool` and `enabled_actions`).

`tools/list` deliberately ignores the switches. MCP clients cache the tool list from when they
connected, and this stateless endpoint cannot tell them it changed, so a list filtered by the
switches would stay stale in the client until it reconnects. AI assist builds its list for every
response, so it can filter.

This only narrows what the caller's token already allows; it never grants anything.
"""

from collections.abc import Awaitable, Callable
from typing import override

import mcp.types as mt

from fastmcp.exceptions import AuthorizationError, ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools.base import ToolResult

from application.general_settings.mcp_catalog import (
    MCP_ENTITIES,
    MCP_OPTIONS_BY_KEY,
    normalize_action,
    patch_action_entity,
)
from application.general_settings.dependencies import get_mcp_settings_service
from application.general_settings.model import McpSettingsDTO
from core.dependencies import get_async_session

McpSettingsLoader = Callable[[], Awaitable[McpSettingsDTO]]

# neutral wording: AI assist users read it too, relayed by the model
DISABLED_MESSAGE = "is turned off by an InfraKitchen administrator"
DOCS_RESOURCE_SCHEME = "docs://"
# the documentation resources are the same content as the read_doc tool, so they share its switch
DOCS_RESOURCE_OPTION = "read_doc"


async def load_mcp_settings() -> McpSettingsDTO:
    # read on every call rather than cached and reloaded by event like the feature flags: one small
    # query next to the GraphQL request the tool makes anyway, and a change applies to the next call
    # in every API process with nothing to keep in sync
    async with get_async_session() as session:
        return await get_mcp_settings_service(session).get()


class McpToolPolicyMiddleware(Middleware):
    def __init__(self, load_settings: McpSettingsLoader = load_mcp_settings):
        self._load_settings: McpSettingsLoader = load_settings

    @override
    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        name = context.message.name
        settings = await self._load_settings()

        entity = patch_action_entity(name)
        if entity is None:
            if name not in MCP_OPTIONS_BY_KEY:
                raise ToolError(f"Tool `{name}` is not available through MCP.")
            if not settings.is_enabled(name):
                raise ToolError(f"Tool `{name}` {DISABLED_MESSAGE}.")
            return await call_next(context)

        action = normalize_action((context.message.arguments or {}).get("action"))
        allowed_actions = {item.value for item in MCP_ENTITIES[entity].actions}
        if action not in allowed_actions:
            available = ", ".join(sorted(allowed_actions))
            raise ToolError(
                f"Action `{action}` is not available for {entity} through MCP. Available actions: {available}."
            )
        if action not in settings.enabled_actions(entity):
            raise ToolError(f"Action `{action}` on {entity} {DISABLED_MESSAGE}.")
        return await call_next(context)

    @override
    async def check_resource_access(self, context: MiddlewareContext[mt.ReadResourceRequestParams]) -> None:
        uri = str(context.message.uri)
        if not uri.startswith(DOCS_RESOURCE_SCHEME):
            return
        settings = await self._load_settings()
        if not settings.is_enabled(DOCS_RESOURCE_OPTION):
            raise AuthorizationError(f"Documentation {DISABLED_MESSAGE}.")
