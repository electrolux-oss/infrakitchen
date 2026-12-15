from uuid import uuid4

import pytest
from pydantic import ValidationError

from application.workflows.schema import WorkflowRequest


def test_name_override_is_validated_like_a_resource_name():
    with pytest.raises(ValidationError, match="mismatched braces"):
        WorkflowRequest(name_overrides={str(uuid4()): "redis-{name"})


def test_name_override_with_placeholders_is_accepted():
    node_id = str(uuid4())
    assert WorkflowRequest(name_overrides={node_id: "redis-{name}"}).name_overrides == {node_id: "redis-{name}"}
