from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.executors.task import ExecutorTask
from application.resources.task import ResourceTask
from core.config import InfrakitchenConfig
from graphql_api.schema import schema


def _gql_context():
    user = SimpleNamespace(id=uuid4(), identifier="tester")
    request = Mock()
    request.state = SimpleNamespace(user=user)
    request.headers = {}
    return {"session": Mock(), "user": user, "request": request}


@pytest.mark.parametrize(
    "query,variables",
    [
        (
            "query($id: UUID!) { observedUnitGraph(unitKind: RESOURCE, unitId: $id) { snapshot { compiledDagHash } } }",
            {"id": str(uuid4())},
        ),
        (
            "query { observedConflicts { dualOwnership { objectType } } }",
            {},
        ),
        (
            "query($ids: [UUID!]!) { observedLandscape(resourceIds: $ids) { edges { edgeKind } } }",
            {"ids": [str(uuid4())]},
        ),
    ],
)
async def test_graphql_queries_rejected_when_feature_flag_disabled(monkeypatch, query, variables):
    monkeypatch.setattr(InfrakitchenConfig(), "observed_graph", False)
    result = await schema.execute(query, variable_values=variables, context_value=_gql_context())
    assert result.errors is not None
    assert any("Observed Graph is disabled" in err.message for err in result.errors)


async def test_task_capture_skipped_when_feature_flag_disabled(monkeypatch):
    monkeypatch.setattr("application.resources.task.is_observed_graph_enabled", AsyncMock(return_value=False))
    monkeypatch.setattr("application.executors.task.is_observed_graph_enabled", AsyncMock(return_value=False))

    tf_client: Any = SimpleNamespace(show_state_json=AsyncMock())

    res_task = cast(Any, ResourceTask.__new__(ResourceTask))
    res_task.source_code_instance = SimpleNamespace(source_code_language="opentofu")
    res_task.tf_client = tf_client
    res_task.resource_instance = SimpleNamespace(id=uuid4())
    await res_task.capture_observed_graph()

    exec_task = cast(Any, ExecutorTask.__new__(ExecutorTask))
    exec_task.source_code_instance = SimpleNamespace(source_code_language="opentofu")
    exec_task.tf_client = tf_client
    exec_task.executor_instance = SimpleNamespace(id=uuid4())
    await exec_task.capture_observed_graph()

    tf_client.show_state_json.assert_not_awaited()
