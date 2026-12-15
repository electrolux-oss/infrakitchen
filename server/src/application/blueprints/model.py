from datetime import datetime
from typing import Any
import uuid

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    UUID,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Table,
    and_,
    func,
    Integer,
    String,
    Text,
)

from core.base_models import Base, BaseRevision
from core.constants.model import ModelStatus
from core.users.model import User

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from application.templates.model import Template
    from application.workflows.model import Workflow


class BlueprintNode(Base):
    """
    A template in a blueprint. Internal nodes are created by the blueprint, a template may have
    several of them (copies); external nodes are parent templates the blueprint takes as inputs.
    """

    __tablename__: str = "blueprint_templates"
    __table_args__ = (Index("ix_blueprint_templates_blueprint_id_node_id", "blueprint_id", "node_id", unique=True),)

    blueprint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("blueprints.id", ondelete="CASCADE"))
    # Identifies the node in the wiring, default variables and overrides of the blueprint: the template id
    # for the first copy of a template and for external templates, a new id for further copies
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("templates.id", ondelete="CASCADE"))
    template: Mapped["Template"] = relationship("Template", lazy="raise")
    # Name of the node set by the user, e.g. "Sessions cache"; unset shows "Redis", "Redis (2)", ...
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_external: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


blueprint_workflows = Table(
    "blueprint_workflows",
    Base.metadata,
    Column("blueprint_id", ForeignKey("blueprints.id", ondelete="CASCADE"), primary_key=True),
    Column("workflow_id", ForeignKey("workflows.id", ondelete="CASCADE"), primary_key=True),
)


class Blueprint(BaseRevision):
    """
    A blueprint combines multiple templates and defines how the outputs of one
    template feed into the inputs of another when the blueprint is executed.
    """

    __tablename__: str = "blueprints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Ordered templates the blueprint creates, one node per copy
    nodes: Mapped[list[BlueprintNode]] = relationship(
        BlueprintNode,
        primaryjoin=lambda: and_(Blueprint.id == BlueprintNode.blueprint_id, BlueprintNode.is_external.is_(False)),
        order_by=lambda: BlueprintNode.position,
        lazy="selectin",
        viewonly=True,
    )

    # Parent templates the blueprint takes as inputs instead of creating them
    external_nodes: Mapped[list[BlueprintNode]] = relationship(
        BlueprintNode,
        primaryjoin=lambda: and_(Blueprint.id == BlueprintNode.blueprint_id, BlueprintNode.is_external.is_(True)),
        order_by=lambda: BlueprintNode.position,
        lazy="selectin",
        viewonly=True,
    )

    @property
    def templates(self) -> list["Template"]:
        """Templates of the nodes in order, each once."""
        return list({node.template_id: node.template for node in self.nodes}.values())

    @property
    def external_templates(self) -> list["Template"]:
        return [node.template for node in self.external_nodes]

    # Workflows created from this blueprint
    workflows: Mapped[list["Workflow"]] = relationship(
        "Workflow",
        secondary=blueprint_workflows,
        lazy="raise",
    )

    # Wiring config: maps node outputs → node inputs, see WiringRule
    # Structure:
    # [
    #   {
    #     "source_template_id": "<uuid>",
    #     "source_node_id": "<uuid>",  # optional, defaults to source_template_id
    #     "source_output": "vpc_id",
    #     "target_template_id": "<uuid>",
    #     "target_node_id": "<uuid>",  # optional, defaults to target_template_id
    #     "target_variable": "vpc_id"
    #   },
    #   ...
    # ]
    wiring: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    # Default variable overrides per node
    # Structure: { "<node_id>": { "var_name": "value", ... }, ... }
    default_variables: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # General configuration (integration defaults, workspace, etc.)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    labels: Mapped[list[str]] = mapped_column(JSON, default=list)

    creator: Mapped[User] = relationship("User", lazy="joined")
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())

    status: Mapped[str] = mapped_column(
        nullable=False,
        default=ModelStatus.ENABLED,
    )

    revision_number: Mapped[int] = mapped_column(default=1)
