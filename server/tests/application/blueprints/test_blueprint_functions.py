from uuid import uuid4

from application.blueprints.functions import node_labels, preview_resource_name
from application.blueprints.model import BlueprintNode
from application.templates.model import Template


def test_node_labels_number_copies_unless_labelled():
    redis, vpc = Template(id=uuid4(), name="Redis"), Template(id=uuid4(), name="VPC")
    nodes = [
        BlueprintNode(node_id=redis.id, template_id=redis.id, template=redis),
        BlueprintNode(node_id=vpc.id, template_id=vpc.id, template=vpc),
        BlueprintNode(node_id=uuid4(), template_id=redis.id, template=redis),
        BlueprintNode(node_id=uuid4(), template_id=redis.id, template=redis, label="Sessions"),
    ]
    assert list(node_labels(nodes).values()) == ["Redis", "VPC", "Redis (2)", "Sessions"]


def test_preview_fills_known_values():
    preview = preview_resource_name("redis-{name}", {"name": "cache"}, {}, "p")
    assert preview.resolved
    assert preview.display == "redis-cache"


def test_rendered_and_literal_names_compare_equal():
    rendered = preview_resource_name("redis-{name}", {"name": "cache"}, {}, "p")
    literal = preview_resource_name("redis-cache", {}, {}, "p")
    assert rendered.key == literal.key


def test_placeholders_filled_during_the_run_differ_by_their_source():
    wired_a = preview_resource_name("redis-{vpc}", {}, {"vpc": "vpc-a.output.name"}, "p")
    wired_b = preview_resource_name("redis-{vpc}", {}, {"vpc": "vpc-b.output.name"}, "p")
    assert not wired_a.resolved
    assert wired_a.display == "redis-{vpc}"
    assert wired_a.key != wired_b.key


def test_placeholders_from_parents_differ_by_parent():
    under_a = preview_resource_name("redis-{region}", {}, {}, "parent-a")
    under_b = preview_resource_name("redis-{region}", {}, {}, "parent-b")
    assert under_a.key != under_b.key
    assert under_a.key == preview_resource_name("redis-{region}", {}, {}, "parent-a").key


def test_wired_value_wins_over_a_known_value():
    preview = preview_resource_name("redis-{name}", {"name": "cache"}, {"name": "src.output.name"}, "p")
    assert not preview.resolved
