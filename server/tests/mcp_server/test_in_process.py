import httpx
import pytest
from fastmcp import FastMCP

import mcp_server.in_process as in_process


def test_register_and_get(monkeypatch):
    monkeypatch.setattr(in_process, "_server", None)
    with pytest.raises(RuntimeError):
        _ = in_process.get_in_process_server()
    server = FastMCP("Test")
    in_process.register_in_process_server(server)
    assert in_process.get_in_process_server() is server


@pytest.mark.asyncio
async def test_loopback_requests_are_tagged_only_for_ai_chat():
    request = httpx.Request("POST", "http://internal/api/graphql", headers={"User-Agent": "mcp-client"})
    await in_process.tag_loopback_request(request)
    assert request.headers["User-Agent"] == "mcp-client"

    token = in_process.ai_chat_client_tag.set("infrakitchen-ai-chat/c1")
    try:
        await in_process.tag_loopback_request(request)
    finally:
        in_process.ai_chat_client_tag.reset(token)
    assert request.headers["User-Agent"] == "infrakitchen-ai-chat/c1"
