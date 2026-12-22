from uuid import uuid4

from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers

from application.blueprints.model import Blueprint, BlueprintNode
from application.templates.model import Template


def _compiled_primaryjoin(relationship_attr) -> str:
    configure_mappers()
    return str(relationship_attr.property.primaryjoin.compile(dialect=postgresql.dialect()))


def test_nodes_relationship_filters_internal_nodes():
    assert "blueprint_templates.is_external IS false" in _compiled_primaryjoin(Blueprint.nodes)


def test_external_nodes_relationship_filters_external_nodes():
    assert "blueprint_templates.is_external IS true" in _compiled_primaryjoin(Blueprint.external_nodes)


def test_templates_lists_each_template_of_the_nodes_once_in_order():
    vpc, redis = Template(id=uuid4(), name="VPC"), Template(id=uuid4(), name="Redis")
    blueprint = Blueprint(
        nodes=[
            BlueprintNode(node_id=vpc.id, template_id=vpc.id, template=vpc),
            BlueprintNode(node_id=redis.id, template_id=redis.id, template=redis),
            BlueprintNode(node_id=uuid4(), template_id=vpc.id, template=vpc),
        ],
        external_nodes=[],
    )

    assert blueprint.templates == [vpc, redis]
    assert blueprint.external_templates == []
