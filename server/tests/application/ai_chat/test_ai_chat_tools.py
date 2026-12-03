import asyncio
import json
from typing import Any

import httpx
import pytest
from fastmcp import FastMCP

from application.ai_chat.tools import McpToolbox, extract_entity_refs, is_read_only_tool, truncate_result
from core.adapters.ai_types import AIToolCallBlock
from mcp_server.annotations import READ_ONLY
from mcp_server.in_process import tag_loopback_request
from mcp_server.rest_tools import register_rest_write_tools


def _toolbox(handler, max_result_chars: int = 40000) -> McpToolbox:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://internal",
        event_hooks={"request": [tag_loopback_request]},
    )
    server = FastMCP("Test")
    register_rest_write_tools(server, client)

    @server.tool(annotations=READ_ONLY)
    def echo(text: str) -> str:
        return text

    @server.tool
    def unannotated(text: str) -> str:
        return text

    return McpToolbox(server, max_result_chars=max_result_chars, timeout_s=5)


@pytest.mark.asyncio
async def test_read_only_comes_from_the_tool_annotations():
    toolbox = _toolbox(lambda _: httpx.Response(200, json={}))
    tools = {tool.name: tool for tool in await toolbox.server.list_tools()}
    assert is_read_only_tool(tools["echo"])
    assert not is_read_only_tool(tools["create_resource"])
    assert not is_read_only_tool(tools["patch_action_resource"])
    # a tool nobody marked could change things
    assert not is_read_only_tool(tools["unannotated"])
    assert tools["patch_action_resource"].annotations.destructive_hint is True  # pyright: ignore[reportOptionalMemberAccess]


@pytest.mark.asyncio
async def test_infrakitchen_read_tools_are_annotated_read_only(monkeypatch):
    from fastapi import FastAPI

    import mcp_server.in_process as in_process
    from mcp_server.server import setup_mcp_server

    # setup registers the server process-wide; put the previous one back afterwards
    monkeypatch.setattr(in_process, "_server", None)
    _ = setup_mcp_server(FastAPI())

    tools = {tool.name: tool for tool in await in_process.get_in_process_server().list_tools()}
    for name in ("graphql_query", "resource_tree", "list_schema_types", "get_schema", "list_docs", "read_doc"):
        assert is_read_only_tool(tools[name]), name
    assert not any(is_read_only_tool(tool) for name, tool in tools.items() if name.startswith(("create_", "patch_")))


@pytest.mark.asyncio
async def test_specs_are_sorted_and_classified():
    specs = await _toolbox(lambda _: httpx.Response(200, json={})).specs()
    names = [spec.name for spec in specs]
    assert names == sorted(names)
    by_name = {spec.name: spec for spec in specs}
    assert by_name["echo"].read_only is True
    assert by_name["create_resource"].read_only is False
    assert by_name["create_resource"].input_schema["type"] == "object"


@pytest.mark.asyncio
async def test_parallel_limit_is_per_response():
    server = FastMCP("Test")
    started = 0
    release = asyncio.Event()

    @server.tool(annotations=READ_ONLY)
    async def slow() -> str:
        nonlocal started
        started += 1
        await release.wait()
        return "ok"

    toolbox = McpToolbox(server, max_result_chars=1000, timeout_s=5, max_parallel=1)
    first = asyncio.create_task(toolbox.execute_all([AIToolCallBlock(id="a", name="slow")], "Bearer a", "tag-a"))
    second = asyncio.create_task(toolbox.execute_all([AIToolCallBlock(id="b", name="slow")], "Bearer b", "tag-b"))
    for _ in range(100):
        if started == 2:
            break
        await asyncio.sleep(0.01)

    # two conversations do not wait for each other's tools
    assert started == 2
    release.set()
    results = await asyncio.gather(first, second)
    assert [result[0].content for result in results] == ["ok", "ok"]


@pytest.mark.asyncio
async def test_execute_acts_as_the_user_and_tags_requests():
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["user_agent"] = request.headers.get("User-Agent")
        return httpx.Response(
            200,
            json={"data": {"createResource": {"id": "r1", "name": "bucket", "entityName": "resource"}}},
        )

    toolbox = _toolbox(handler)
    call = AIToolCallBlock(id="c1", name="create_resource", input={"body": {"name": "bucket", "template_id": "t"}})
    [result] = await toolbox.execute_all([call], "Bearer user-token", "infrakitchen-ai-chat/conv-1")

    assert captured == {"auth": "Bearer user-token", "user_agent": "infrakitchen-ai-chat/conv-1"}
    assert not result.is_error
    assert result.tool_call_id == "c1" and result.tool_name == "create_resource"
    assert json.loads(result.content)["id"] == "r1"
    assert [(ref.entity, ref.id, ref.name) for ref in result.entities] == [("resource", "r1", "bucket")]


@pytest.mark.asyncio
async def test_execute_reports_errors_to_the_model():
    toolbox = _toolbox(lambda _: httpx.Response(200, json={"errors": [{"message": "Access denied"}]}))
    result = await toolbox.execute(
        AIToolCallBlock(id="c1", name="create_resource", input={"body": {"name": "x"}}), "Bearer t", "tag"
    )
    assert result.is_error
    assert "Access denied" in result.content

    unknown = await toolbox.execute(AIToolCallBlock(id="c2", name="nope", input={}), "Bearer t", "tag")
    assert unknown.is_error

    invalid = await toolbox.execute(
        AIToolCallBlock(id="c3", name="echo", input={"__invalid_input__": "x"}), "Bearer t", "tag"
    )
    assert invalid.is_error and "JSON object" in invalid.content


@pytest.mark.asyncio
async def test_long_results_are_truncated_with_a_note():
    toolbox = _toolbox(lambda _: httpx.Response(200, json={}), max_result_chars=10)
    result = await toolbox.execute(AIToolCallBlock(id="c1", name="echo", input={"text": "x" * 50}), "Bearer t", "tag")
    assert result.truncated
    assert result.content.startswith("x" * 10)
    assert "truncated" in result.content


def test_truncate_result_keeps_short_text():
    assert truncate_result("abc", 10) == ("abc", False)


def test_extract_entity_refs():
    data = {
        "data": {
            "resources": [
                {
                    "id": "r1",
                    "name": "a",
                    "entityName": "resource",
                    "template": {"id": "t1", "name": "tpl", "entityName": "template"},
                },
                {"id": "r1", "name": "a", "entityName": "resource"},
                {"id": "x", "name": "no entity name"},
            ]
        }
    }
    refs = extract_entity_refs(data)
    assert [(ref.entity, ref.id) for ref in refs] == [("resource", "r1"), ("template", "t1")]

    tree = {"id": "r1", "name": "root", "children": [{"id": "r2", "name": "child", "children": []}]}
    assert [ref.id for ref in extract_entity_refs(tree, default_entity="resource")] == ["r1", "r2"]
