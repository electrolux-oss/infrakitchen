from typing import Any

from sqlalchemy.orm import raiseload, selectinload

from application.blueprints.model import Blueprint, BlueprintNode
from application.templates.model import Template
from application.templates.query_options import build_template_query_options
from application.workflows.query_options import build_workflow_query_options
from core.database import FieldSpec, build_load_only
from core.users.query_options import build_user_query_options


def build_blueprint_query_options(fields: FieldSpec | None = None) -> list[Any]:
    """Build SQLAlchemy loading options for Blueprint based on requested fields."""
    if fields is None:
        return [
            # Template.parents is self-referential, so SQLAlchemy does not apply its lazy="selectin" below
            # another template; load it here, creating a workflow resolves the parents of each node
            selectinload(Blueprint.nodes).selectinload(BlueprintNode.template).selectinload(Template.parents),
            selectinload(Blueprint.external_nodes).selectinload(BlueprintNode.template),
            selectinload(Blueprint.creator),
            selectinload(Blueprint.workflows),
        ]

    opts: list[Any] = build_load_only(Blueprint, set(fields.keys()))

    # Blueprint.templates is built from the nodes
    if "templates" in fields:
        opts.append(
            selectinload(Blueprint.nodes)
            .selectinload(BlueprintNode.template)
            .options(*build_template_query_options(fields["templates"]))
        )
    elif "nodes" in fields:
        opts.append(selectinload(Blueprint.nodes))
    else:
        opts.append(raiseload(Blueprint.nodes))

    if "externalTemplates" in fields or "external_templates" in fields:
        nested = fields.get("externalTemplates") or fields.get("external_templates")
        opts.append(
            selectinload(Blueprint.external_nodes)
            .selectinload(BlueprintNode.template)
            .options(*build_template_query_options(nested))
        )
    else:
        opts.append(raiseload(Blueprint.external_nodes))

    if "creator" in fields:
        nested = fields["creator"]
        opts.append(selectinload(Blueprint.creator).options(*build_user_query_options(nested)))
    else:
        opts.append(raiseload(Blueprint.creator))

    if "workflows" in fields:
        nested = fields["workflows"]
        opts.append(selectinload(Blueprint.workflows).options(*build_workflow_query_options(nested)))
    else:
        opts.append(raiseload(Blueprint.workflows))

    return opts
