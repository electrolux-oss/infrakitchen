import httpx
import pytest

import mcp_server.in_process as in_process


@pytest.mark.asyncio
async def test_loopback_requests_are_tagged_only_for_ai_assist():
    request = httpx.Request("POST", "http://internal/api/graphql", headers={"User-Agent": "mcp-client"})
    await in_process.tag_loopback_request(request)
    assert request.headers["User-Agent"] == "mcp-client"

    token = in_process.ai_assist_client_tag.set("infrakitchen-ai-assist/c1")
    try:
        await in_process.tag_loopback_request(request)
    finally:
        in_process.ai_assist_client_tag.reset(token)
    assert request.headers["User-Agent"] == "infrakitchen-ai-assist/c1"
