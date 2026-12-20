"""Tests for the admin-controlled MCP tool and action switches (mcp_server/tool_policy.py)."""

import json
import logging
from pathlib import Path

import httpx
import pytest
import strawberry
from fastmcp import FastMCP

from application.general_settings.mcp_catalog import (
    DOCS_TOOLS,
    MCP_ENTITIES,
    MCP_OPTIONS,
    MCP_OPTIONS_BY_KEY,
    READ_TOOLS,
    action_key,
)
from application.general_settings.model import McpSettingsDTO
from mcp_server.docs_tools import register_docs
from mcp_server.graphql_tools import register_graphql_tools
from mcp_server.rest_tools import ENTITIES, register_rest_write_tools
from mcp_server.tool_policy import McpToolPolicyMiddleware


@pytest.fixture(autouse=True)
def _silence_fastmcp_tool_errors():
    logger = logging.getLogger("fastmcp")
    previous = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        logger.setLevel(previous)


@strawberry.type
class Query:
    @strawberry.field
    def ping(self) -> str:
        return "pong"


_schema = strawberry.Schema(query=Query)


def _build_server(
    tmp_path: Path,
    settings: McpSettingsDTO | None = None,
    *,
    with_policy: bool = True,
) -> tuple[FastMCP, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        mutation = "resourceAction" if "resourceAction" in body.get("query", "") else "data"
        return httpx.Response(200, json={"data": {mutation: {"id": "abc", "entityName": "resource"}}})

    async def load_settings() -> McpSettingsDTO:
        return settings or McpSettingsDTO()

    (tmp_path / "intro.md").write_text("# Intro\n")
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://internal")
    server = FastMCP("Test", middleware=[McpToolPolicyMiddleware(load_settings)] if with_policy else [])
    register_graphql_tools(server, client, _schema._schema)
    register_rest_write_tools(server, client)
    register_docs(server, tmp_path)
    return server, requests


async def _tool_names(server: FastMCP) -> set[str]:
    return {tool.name for tool in await server.list_tools()}


async def test_every_registered_tool_has_a_switch(tmp_path):
    """Adding an MCP tool without a catalog entry would leave it permanently denied."""
    server, _ = _build_server(tmp_path, with_policy=False)

    tool_options = {option.key for option in MCP_OPTIONS if option.kind == "tool"}
    patch_action_tools = {f"patch_action_{name}" for name, entity in MCP_ENTITIES.items() if entity.actions}
    assert await _tool_names(server) == tool_options | patch_action_tools


def test_catalog_matches_the_mcp_entities():
    assert set(MCP_ENTITIES) == {entity.name for entity in ENTITIES}
    assert set(READ_TOOLS) | set(DOCS_TOOLS) <= {option.key for option in MCP_OPTIONS}


async def _listed(server: FastMCP) -> dict[str, str | None]:
    return {tool.name: tool.description for tool in await server.list_tools()}


async def test_tool_list_ignores_the_switches(tmp_path):
    """Clients cache tools/list, so it must not depend on settings that can change after they connect."""
    everything_off = McpSettingsDTO(enabled=dict.fromkeys(MCP_OPTIONS_BY_KEY, False))
    server, _ = _build_server(tmp_path, everything_off)
    unfiltered, _ = _build_server(tmp_path, with_policy=False)

    assert await _listed(server) == await _listed(unfiltered)


async def test_disabled_tool_is_rejected(tmp_path):
    server, requests = _build_server(tmp_path, McpSettingsDTO(enabled={"graphql_query": False}))

    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("graphql_query", {"query": "{ ping }"})
    assert requests == []


async def test_disabled_create_tool_never_reaches_the_api(tmp_path):
    server, requests = _build_server(tmp_path, McpSettingsDTO(enabled={"create_resource": False}))

    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("create_resource", {"body": {"name": "x", "template_id": "t"}})
    assert requests == []


async def test_destroy_is_rejected_by_default_before_any_api_call(tmp_path):
    server, requests = _build_server(tmp_path)

    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "destroy"})
    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": " DESTROY "})
    assert requests == []


async def test_enabled_action_reaches_the_api(tmp_path):
    server, requests = _build_server(tmp_path)

    await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "approve"})

    assert len(requests) == 1
    assert requests[0].url.path == "/api/graphql"
    assert json.loads(requests[0].content)["variables"] == {"id": "abc", "action": "approve"}


async def test_destroy_goes_through_once_an_admin_enables_it(tmp_path):
    settings = McpSettingsDTO(enabled={action_key("resource", "destroy"): True})
    server, requests = _build_server(tmp_path, settings)

    await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "destroy"})

    assert len(requests) == 1


async def test_a_change_applies_to_the_next_call(tmp_path):
    """Settings are read per call, so no reconnect is needed after an admin saves."""
    settings = McpSettingsDTO()

    async def load_settings() -> McpSettingsDTO:
        return settings

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"data": {"resourceAction": {"id": "abc"}}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://internal")
    server = FastMCP("Test", middleware=[McpToolPolicyMiddleware(load_settings)])
    register_rest_write_tools(server, client)
    arguments = {"entity_id": "abc", "action": "destroy"}

    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("patch_action_resource", arguments)
    settings = McpSettingsDTO(enabled={action_key("resource", "destroy"): True})
    _ = await server.call_tool("patch_action_resource", arguments)
    settings = McpSettingsDTO(enabled={action_key("resource", "approve"): False})
    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "approve"})

    assert len(requests) == 1


async def test_action_outside_the_catalog_is_rejected(tmp_path):
    server, requests = _build_server(tmp_path)

    with pytest.raises(Exception, match="not available for resource through MCP"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "download"})
    with pytest.raises(Exception, match="not available for template through MCP"):
        await server.call_tool("patch_action_template", {"entity_id": "abc", "action": "destroy"})
    assert requests == []


async def test_settings_failure_denies_the_call():
    async def broken_loader() -> McpSettingsDTO:
        raise RuntimeError("database unavailable")

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://internal")
    server = FastMCP("Test", middleware=[McpToolPolicyMiddleware(broken_loader)])
    register_rest_write_tools(server, client)

    with pytest.raises(Exception, match="database unavailable"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": "approve"})
    assert requests == []


@pytest.mark.parametrize("action", ["delete", "cascade_destroy"])
async def test_delete_and_cascade_destroy_are_rejected_by_default(tmp_path, action):
    server, requests = _build_server(tmp_path)

    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await server.call_tool("patch_action_resource", {"entity_id": "abc", "action": action})
    assert requests == []


async def test_enabled_delete_reaches_the_delete_mutation(tmp_path):
    server, requests = _build_server(tmp_path, McpSettingsDTO(enabled={action_key("template", "delete"): True}))

    _ = await server.call_tool("patch_action_template", {"entity_id": "tmpl-1", "action": "delete"})

    assert len(requests) == 1
    assert "deleteTemplate(id: $id)" in json.loads(requests[0].content)["query"]


async def test_docs_resources_follow_the_read_doc_switch(tmp_path):
    allowed, _ = _build_server(tmp_path)
    assert "Intro" in str(await allowed.read_resource("docs://intro.md"))

    blocked, _ = _build_server(tmp_path, McpSettingsDTO(enabled={"read_doc": False}))
    with pytest.raises(Exception, match="turned off by an InfraKitchen administrator"):
        await blocked.read_resource("docs://intro.md")


async def test_a_tool_outside_the_catalog_is_not_available(tmp_path):
    server, _ = _build_server(tmp_path)

    @server.tool(name="uncatalogued")
    def uncatalogued() -> str:
        return "should never run"

    with pytest.raises(Exception, match="not available through MCP"):
        await server.call_tool("uncatalogued", {})
