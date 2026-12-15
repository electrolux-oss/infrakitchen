from datetime import datetime
from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, Column, DateTime, ForeignKey, JSON, String, Table, func, Integer, Text

from application.integrations.model import Integration
from application.secrets.model import Secret
from application.source_code_versions.model import SourceCodeVersion
from application.templates.model import Template
from core.base_models import Base
from core.constants.model import ModelStatus, WorkflowAction
from core.users.model import User

if TYPE_CHECKING:
    from application.resources.model import Resource

workflow_step_integrations = Table(
    "workflow_step_integrations",
    Base.metadata,
    Column("workflow_step_id", ForeignKey("workflow_steps.id", ondelete="CASCADE"), primary_key=True),
    Column("integration_id", ForeignKey("integrations.id", ondelete="CASCADE"), primary_key=True),
)

workflow_step_secrets = Table(
    "workflow_step_secrets",
    Base.metadata,
    Column("workflow_step_id", ForeignKey("workflow_steps.id", ondelete="CASCADE"), primary_key=True),
    Column("secret_id", ForeignKey("secrets.id", ondelete="CASCADE"), primary_key=True),
)

workflow_step_parent_resources = Table(
    "workflow_step_parent_resources",
    Base.metadata,
    Column("workflow_step_id", ForeignKey("workflow_steps.id", ondelete="CASCADE"), primary_key=True),
    Column("resource_id", ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True),
)


class Workflow(Base):
    __tablename__: str = "workflows"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    action: Mapped[str] = mapped_column(default=WorkflowAction.CREATE)

    # Snapshot of wiring at execution time (immutable after creation)
    wiring_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    status: Mapped[str] = mapped_column(default=ModelStatus.PENDING)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    creator: Mapped[User] = relationship("User", lazy="joined")

    steps: Mapped[list["WorkflowStep"]] = relationship(
        "WorkflowStep",
        back_populates="workflow",
        lazy="selectin",
        order_by="WorkflowStep.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())


class WorkflowStep(Base):
    __tablename__: str = "workflow_steps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="CASCADE"))
    workflow: Mapped[Workflow] = relationship("Workflow", back_populates="steps")

    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("templates.id"))
    template: Mapped[Template] = relationship("Template", lazy="joined")
    # Blueprint node the step was created for; None for steps not created from a blueprint node
    node_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    # Name of the node when the workflow was created, e.g. "Redis (2)", as the blueprint showed it
    node_label: Mapped[str | None] = mapped_column(String, nullable=True)
    # Resource name pattern overriding the template naming convention
    resource_name: Mapped[str | None] = mapped_column(String, nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="SET NULL"), nullable=True
    )
    resource: Mapped["Resource | None"] = relationship("Resource", foreign_keys=[resource_id], lazy="joined")
    source_code_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_code_versions.id"), nullable=True
    )
    source_code_version: Mapped[SourceCodeVersion | None] = relationship("SourceCodeVersion", lazy="joined")
    parent_resource_ids: Mapped[list[Resource]] = relationship(
        secondary=workflow_step_parent_resources, lazy="selectin"
    )
    integration_ids: Mapped[list[Integration]] = relationship(secondary=workflow_step_integrations, lazy="selectin")
    secret_ids: Mapped[list[Secret]] = relationship(secondary=workflow_step_secrets, lazy="selectin")
    storage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    position: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(default=ModelStatus.PENDING)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Resolved variables after wiring substitution
    resolved_variables: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Resolved dependency config of the step resource, e.g. required config of abstract templates
    resolved_dependency_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
