from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from application.integrations.schema import IntegrationShort
from application.resources.schema import ResourceShort, StringWithPattern
from application.secrets.schema import SecretShort
from application.source_code_versions.schema import SourceCodeVersionShort
from application.templates.schema import TemplateShort
from core.constants.model import ModelStatus, WorkflowAction
from core.users.schema import UserShort


class WiringRule(BaseModel):
    """
    Defines how an output from one template's resource feeds into
    a variable of another template's resource.
    """

    source_template_id: uuid.UUID = Field(..., description="Template whose resource produces the output")
    source_output: str = Field(..., description="Name of the output variable on the source resource")
    target_template_id: uuid.UUID = Field(..., description="Template whose resource consumes the value")
    target_variable: str = Field(..., description="Name of the input variable on the target resource")
    source_type: Literal["output", "dependency_config"] = Field(
        default="output",
        description="Whether source_output names an output or a required dependency config variable of the source",
    )
    target_type: Literal["variable", "dependency_config"] = Field(
        default="variable",
        description="Whether target_variable names an input variable or a required dependency config variable",
    )
    source_node_id: uuid.UUID | None = Field(
        default=None, description="Blueprint node producing the value, defaults to source_template_id"
    )
    target_node_id: uuid.UUID | None = Field(
        default=None, description="Blueprint node consuming the value, defaults to target_template_id"
    )

    @property
    def source_node(self) -> uuid.UUID:
        return self.source_node_id or self.source_template_id

    @property
    def target_node(self) -> uuid.UUID:
        return self.target_node_id or self.target_template_id


class WorkflowRequest(BaseModel):
    variable_overrides: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="Per-node variable overrides keyed by node_id (the template_id for a single copy)",
    )
    dependency_config_overrides: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="Per-node dependency config values keyed by node_id",
    )
    workspace_id: uuid.UUID | None = Field(
        default=None,
        description="Workspace to create resources in",
    )
    integration_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Cloud integration IDs shared across all resources",
    )
    storage_id: uuid.UUID | None = Field(
        default=None,
        description="Storage ID for TF state",
    )
    secret_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Secret IDs shared across all resources",
    )
    source_code_version_overrides: dict[str, uuid.UUID] = Field(
        default_factory=dict,
        description="Per-node source code version overrides keyed by node_id",
    )
    parent_overrides: dict[str, list[uuid.UUID]] = Field(
        default_factory=dict,
        description="Per-node parent resource IDs for templates with external parents",
    )
    # Validated like a resource name, so a bad pattern fails here instead of halfway through the run
    name_overrides: dict[str, StringWithPattern] = Field(
        default_factory=dict,
        description="Per-node resource name patterns replacing the template naming convention",
    )


class WorkflowStepCreate(BaseModel):
    template_id: uuid.UUID
    node_id: uuid.UUID | None = None
    node_label: str | None = None
    resource_name: str | None = None
    position: int
    status: str = ModelStatus.PENDING
    resolved_variables: dict[str, Any] = Field(default_factory=dict)
    resolved_dependency_config: dict[str, Any] = Field(default_factory=dict)
    resource_id: uuid.UUID | None = None
    parent_resource_ids: list[uuid.UUID] = Field(default_factory=list)
    source_code_version_id: uuid.UUID | None = None
    integration_ids: list[uuid.UUID] = Field(default_factory=list)
    secret_ids: list[uuid.UUID] = Field(default_factory=list)
    storage_id: uuid.UUID | None = None


class WorkflowCreate(BaseModel):
    action: str = WorkflowAction.CREATE
    wiring_snapshot: list[WiringRule] = Field(default_factory=list)
    status: str = ModelStatus.PENDING
    created_by: uuid.UUID
    steps: list[WorkflowStepCreate] = Field(default_factory=list)


class WorkflowStepUpdate(BaseModel):
    """Per-step editable fields. ``id`` identifies the existing step."""

    id: uuid.UUID
    resolved_variables: dict[str, Any] | None = None
    resolved_dependency_config: dict[str, Any] | None = None
    parent_resource_ids: list[uuid.UUID] | None = None
    source_code_version_id: uuid.UUID | None = None
    integration_ids: list[uuid.UUID] | None = None
    secret_ids: list[uuid.UUID] | None = None
    storage_id: uuid.UUID | None = None


class WorkflowUpdate(BaseModel):
    """Fields that can be updated while a workflow is still pending."""

    steps: list[WorkflowStepUpdate] | None = None


class WorkflowStepResponse(BaseModel):
    id: uuid.UUID
    template_id: uuid.UUID
    template: TemplateShort | None = None
    node_id: uuid.UUID | None = None
    node_label: str | None = None
    resource_name: str | None = None
    resource_id: uuid.UUID | None = None
    resource: ResourceShort | None = None
    position: int
    status: str
    error_message: str | None = None
    resolved_variables: dict[str, Any] = Field(default_factory=dict)
    resolved_dependency_config: dict[str, Any] = Field(default_factory=dict)
    parent_resource_ids: list[ResourceShort] = Field(default_factory=list)
    integration_ids: list[IntegrationShort] = Field(default_factory=list)
    secret_ids: list[SecretShort] = Field(default_factory=list)
    source_code_version_id: uuid.UUID | None = None
    source_code_version: SourceCodeVersionShort | None = None
    storage_id: uuid.UUID | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("resolved_dependency_config", mode="before")
    @classmethod
    def _empty_dependency_config(cls, value: Any) -> Any:
        # Steps not yet flushed to the database have no value set
        return {} if value is None else value


class WorkflowResponse(BaseModel):
    id: uuid.UUID
    action: str = WorkflowAction.CREATE
    status: str
    error_message: str | None = None
    steps: list[WorkflowStepResponse] = Field(default_factory=list)
    wiring_snapshot: list[WiringRule] = Field(default_factory=list)
    creator: UserShort | None = Field(default=None)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "workflow"
