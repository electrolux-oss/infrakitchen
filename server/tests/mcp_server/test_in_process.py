import httpx
import pytest

import mcp_server.in_process as in_process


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
