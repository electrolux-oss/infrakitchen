"""InfraKitchen MCP tools for AI assist, called in-process as the user."""

import asyncio
import copy
import json
import logging
from dataclasses import dataclass
from typing import Any

from fastmcp import FastMCP
from fastmcp.tools import Tool
from pydantic import ValidationError

from application.general_settings.mcp_catalog import patch_action_entity
from application.general_settings.model import AiAssistSettingsDTO, McpSettingsDTO
from core.adapters.ai_types import AIEntityRef, AIToolCallBlock, AIToolResultBlock, AIToolSpec
from mcp_server.context import request_auth_token
from mcp_server.in_process import ai_assist_client_tag

logger = logging.getLogger(__name__)

MAX_ENTITY_REFS = 50


@dataclass(frozen=True)
class ToolLimits:
    """How tool calls of one response run, from the AI assist settings it started with."""

    # longer results are truncated with a note to the model
    max_result_chars: int = 40000
    timeout_s: float = 120
    # tool calls of one model response that run at the same time
    max_parallel: int = 4

    @classmethod
    def from_settings(cls, settings: AiAssistSettingsDTO) -> "ToolLimits":
        return cls(
            max_result_chars=settings.max_tool_result_chars,
            timeout_s=settings.tool_timeout_seconds,
            max_parallel=settings.max_parallel_tool_calls,
        )


DEFAULT_TOOL_LIMITS = ToolLimits()


def is_read_only_tool(tool: Tool) -> bool:
    """Whether an MCP tool only reads, from its `readOnlyHint` annotation. Unannotated tools count as writes."""
    return tool.annotations is not None and tool.annotations.read_only_hint is True


def truncate_result(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    note = (
        f"\n\n[truncated: showing the first {max_chars} of {len(text)} characters. "
        "Narrow the query with a filter, a range or fewer fields.]"
    )
    return text[:max_chars] + note, True


def _entity_label(node: dict[str, Any]) -> str | None:
    for key in ("name", "identifier", "sourceCodeUrl", "source_code_url", "tag", "email"):
        value = node.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def extract_entity_refs(
    data: Any, limit: int = MAX_ENTITY_REFS, default_entity: str | None = None
) -> list[AIEntityRef]:
    """InfraKitchen entities found in a tool result, for links in the UI.

    An entity is a dict with an `id` and an `entityName` (as GraphQL returns it). ``default_entity``
    names dicts without one, e.g. the nodes of `resource_tree`, which are all resources.
    """
    refs: list[AIEntityRef] = []
    seen: set[tuple[str, str]] = set()

    def visit(node: Any) -> None:
        if len(refs) >= limit:
            return
        if isinstance(node, list):
            for item in node:  # pyright: ignore[reportUnknownVariableType]
                visit(item)
            return
        if not isinstance(node, dict):
            return
        node_id = node.get("id")
        entity = node.get("entityName") or node.get("entity_name") or default_entity
        if isinstance(node_id, str) and isinstance(entity, str) and entity:
            key = (entity, node_id)
            if key not in seen:
                seen.add(key)
                refs.append(AIEntityRef(entity=entity, id=node_id, name=_entity_label(node)))  # pyright: ignore[reportUnknownArgumentType]
        for value in node.values():  # pyright: ignore[reportUnknownVariableType]
            if isinstance(value, (dict, list)):
                visit(value)

    visit(data)
    return refs


def restrict_specs(specs: list[AIToolSpec], settings: McpSettingsDTO) -> list[AIToolSpec]:
    """The tools an administrator allows, as the model should see them (Settings → MCP).

    Tools that are off are left out. A `patch_action_<entity>` tool is offered with only the actions
    that are on (an `enum` on its `action` argument), and left out when none is. The MCP tool policy
    still checks every call, so a switch turned off while a response runs applies from its next call.
    """
    allowed: list[AIToolSpec] = []
    for spec in specs:
        if not settings.offers_tool(spec.name):
            continue
        entity = patch_action_entity(spec.name)
        if entity is not None:
            spec = _with_action_enum(spec, settings.enabled_actions(entity))
        allowed.append(spec)
    return allowed


def _with_action_enum(spec: AIToolSpec, actions: list[str]) -> AIToolSpec:
    schema = copy.deepcopy(spec.input_schema)
    properties = schema.get("properties")
    if isinstance(properties, dict) and isinstance(properties.get("action"), dict):  # pyright: ignore[reportUnknownMemberType]
        properties["action"]["enum"] = actions
    return spec.model_copy(update={"input_schema": schema})


class McpToolbox:
    """Lists the MCP tools and runs them with the user's credentials."""

    def __init__(self, server: FastMCP):
        self.server: FastMCP = server
        self._specs: list[AIToolSpec] | None = None

    async def all_specs(self) -> list[AIToolSpec]:
        """Every tool definition, sorted by name so every request sends the same list (prompt cache)."""
        if self._specs is None:
            tools = await self.server.list_tools()
            self._specs = sorted(
                (
                    AIToolSpec(
                        name=tool.name,
                        description=tool.description or "",
                        input_schema=tool.parameters or {"type": "object", "properties": {}},
                        read_only=is_read_only_tool(tool),
                    )
                    for tool in tools
                ),
                key=lambda spec: spec.name,
            )
        return self._specs

    async def specs(self, settings: McpSettingsDTO) -> list[AIToolSpec]:
        """The tool definitions offered to the model under the administrator's MCP settings."""
        return restrict_specs(await self.all_specs(), settings)

    async def execute_all(
        self,
        calls: list[AIToolCallBlock],
        authorization: str,
        client_tag: str,
        limits: ToolLimits = DEFAULT_TOOL_LIMITS,
    ) -> list[AIToolResultBlock]:
        """Run the tool calls of one model response, at most ``limits.max_parallel`` at a time."""
        # per response, so one user's slow tools do not hold up other conversations
        semaphore = asyncio.Semaphore(max(1, limits.max_parallel))

        async def run(call: AIToolCallBlock) -> AIToolResultBlock:
            async with semaphore:
                return await self.execute(call, authorization, client_tag, limits)

        return list(await asyncio.gather(*(run(call) for call in calls)))

    async def execute(
        self, call: AIToolCallBlock, authorization: str, client_tag: str, limits: ToolLimits = DEFAULT_TOOL_LIMITS
    ) -> AIToolResultBlock:
        def error(message: str) -> AIToolResultBlock:
            return AIToolResultBlock(tool_call_id=call.id, tool_name=call.name, content=message, is_error=True)

        if "__invalid_input__" in call.input:
            return error("The tool input was not a JSON object. Call the tool again with valid arguments.")

        auth_token = request_auth_token.set(authorization)
        tag_token = ai_assist_client_tag.set(client_tag)
        try:
            result = await asyncio.wait_for(self.server.call_tool(call.name, call.input), limits.timeout_s)
        except TimeoutError:
            # the call is stopped, but a change it made before that stays
            return error(
                f"The tool did not finish within {limits.timeout_s:g} seconds and was stopped; it may have finished "
                "part of its work. Check the current state before calling it again."
            )
        except ValidationError as e:
            return error(f"Invalid arguments: {e}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            # ToolError, NotFoundError, backend errors: shown to the model so it can correct itself
            logger.info("AI assist tool %s failed: %s", call.name, e)
            return error(str(e) or e.__class__.__name__)
        finally:
            ai_assist_client_tag.reset(tag_token)
            request_auth_token.reset(auth_token)

        data: Any = result.structured_content
        texts = [text for block in result.content if isinstance(text := getattr(block, "text", None), str)]
        if texts:
            text = "\n".join(texts)
            if data is None:
                try:
                    data = json.loads(text)
                except ValueError:
                    data = None
        else:
            text = json.dumps(data, ensure_ascii=False, default=str) if data is not None else ""

        content, truncated = truncate_result(text, limits.max_result_chars)
        default_entity = "resource" if call.name == "resource_tree" else None
        entities = extract_entity_refs(data, default_entity=default_entity) if data is not None else []
        return AIToolResultBlock(
            tool_call_id=call.id,
            tool_name=call.name,
            content=content,
            truncated=truncated,
            entities=entities,
        )
