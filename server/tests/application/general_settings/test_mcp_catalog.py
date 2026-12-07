import ast
import inspect
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from application.executors.service import ExecutorService
from application.general_settings.mcp_catalog import MCP_ENTITIES
from application.integrations.service import IntegrationService
from application.resources.service import ResourceService
from application.source_code_versions.service import SourceCodeVersionService
from application.source_codes.service import SourceCodeService
from application.storages.service import StorageService
from application.templates.service import TemplateService
from core.constants.model import ModelActions

# the service method behind each entity's `<entity>Action` GraphQL mutation
PATCH_ACTION_HANDLERS: dict[str, Callable[..., Any]] = {
    "resource": ResourceService.patch_action_resource,
    "template": TemplateService.patch_action,
    "source_code": SourceCodeService.patch_action,
    "source_code_version": SourceCodeVersionService.patch_action,
    "storage": StorageService.patch_action,
    "integration": IntegrationService.patch_action,
    "executor": ExecutorService.patch_action_executor,
}

# the MCP tool sends these to their own `delete<Entity>` / `cascadeDestroy<Entity>` mutations
ROUTED_ACTIONS = {ModelActions.DELETE, ModelActions.CASCADE_DESTROY}


def handled_actions(handler: Callable[..., Any]) -> set[str]:
    """The `case ModelActions.X` values in the handler's `match` statement."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(handler)))
    return {
        node.value.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.MatchValue)
        and isinstance(node.value, ast.Attribute)
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "ModelActions"
    }


def test_every_catalog_entity_has_a_handler():
    assert PATCH_ACTION_HANDLERS.keys() == MCP_ENTITIES.keys()


@pytest.mark.parametrize("entity", sorted(MCP_ENTITIES))
def test_every_catalog_action_is_handled_by_the_entity_service(entity: str):
    # an action in the catalog that the service does not handle is a switch that can never work
    expected = {action.name for action in MCP_ENTITIES[entity].actions if action not in ROUTED_ACTIONS}

    assert expected <= handled_actions(PATCH_ACTION_HANDLERS[entity])
