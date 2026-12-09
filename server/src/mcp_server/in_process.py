"""In-process access to the MCP server, for AI assist.

AI assist calls the tools directly through ``FastMCP.call_tool`` instead of over HTTP. The caller sets
``request_auth_token`` (see ``context.py``) so tools act as the user, and ``ai_assist_client_tag`` so the
loopback requests carry a User-Agent that marks the writes as made by AI assist in the audit log.
"""

from contextvars import ContextVar

import httpx
from fastmcp import FastMCP

ai_assist_client_tag: ContextVar[str | None] = ContextVar("ai_assist_client_tag", default=None)

_server: FastMCP | None = None


def register_in_process_server(server: FastMCP) -> None:
    global _server
    _server = server


def get_in_process_server() -> FastMCP:
    if _server is None:
        raise RuntimeError("The MCP server is not set up in this process")
    return _server


async def tag_loopback_request(request: httpx.Request) -> None:
    tag = ai_assist_client_tag.get()
    if tag:
        request.headers["User-Agent"] = tag
