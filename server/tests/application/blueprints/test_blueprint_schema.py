from uuid import uuid4

import pytest
from pydantic import ValidationError

from application.blueprints.schema import BlueprintCreate, BlueprintNode, BlueprintUpdate


def test_template_ids_become_one_node_per_template():
    tid = uuid4()
    blueprint = BlueprintCreate(name="b", template_ids=[tid])
    assert blueprint.nodes == [BlueprintNode(node_id=tid, template_id=tid)]


def test_copies_of_a_template_are_allowed():
    tid = uuid4()
    blueprint = BlueprintCreate(
        name="b", nodes=[BlueprintNode(node_id=tid, template_id=tid), BlueprintNode(node_id=uuid4(), template_id=tid)]
    )
    assert blueprint.nodes is not None and len(blueprint.nodes) == 2


def test_a_blueprint_needs_a_template():
    with pytest.raises(ValidationError, match="at least one template"):
        BlueprintCreate(name="b")


def test_node_ids_must_be_unique():
    tid, node_id = uuid4(), uuid4()
    with pytest.raises(ValidationError, match="node ids must be unique"):
        BlueprintCreate(
            name="b",
            nodes=[BlueprintNode(node_id=node_id, template_id=tid), BlueprintNode(node_id=node_id, template_id=tid)],
        )


def test_a_copy_cannot_use_the_id_of_another_template_in_the_blueprint():
    tid, other_tid = uuid4(), uuid4()
    nodes = [
        BlueprintNode(node_id=tid, template_id=tid),
        BlueprintNode(node_id=other_tid, template_id=tid),
        BlueprintNode(node_id=uuid4(), template_id=other_tid),
    ]
    with pytest.raises(ValidationError, match="is the id of another template"):
        BlueprintCreate(name="b", nodes=nodes)


def test_a_copy_cannot_use_the_id_of_an_external_template():
    tid, external_tid = uuid4(), uuid4()
    nodes = [BlueprintNode(node_id=tid, template_id=tid), BlueprintNode(node_id=external_tid, template_id=tid)]
    with pytest.raises(ValidationError, match="is the id of another template"):
        BlueprintCreate(name="b", nodes=nodes, external_template_ids=[external_tid])


def test_a_template_cannot_be_in_the_blueprint_and_an_external_input():
    tid = uuid4()
    with pytest.raises(ValidationError, match="both in the blueprint and an external input"):
        BlueprintCreate(name="b", nodes=[BlueprintNode(node_id=tid, template_id=tid)], external_template_ids=[tid])


def test_blank_label_is_unset():
    tid = uuid4()
    assert BlueprintNode(node_id=tid, template_id=tid, label="  ").label is None
    assert BlueprintNode(node_id=tid, template_id=tid, label=" Sessions ").label == "Sessions"


def test_update_keeps_nodes_unset_unless_given():
    assert BlueprintUpdate(name="renamed").nodes is None
    tid = uuid4()
    assert BlueprintUpdate(template_ids=[tid]).nodes == [BlueprintNode(node_id=tid, template_id=tid)]
