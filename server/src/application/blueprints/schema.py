from datetime import UTC, datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from application.templates.schema import TemplateShort
from application.workflows.schema import WiringRule
from core.constants.model import ModelStatus
from core.users.schema import UserShort


class BlueprintConstant(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str = Field(...)
    type: Literal["string", "number"] | None = Field(default="string")
    defaultValue: Any = Field(default=None)


class BlueprintConfiguration(BaseModel):
    constants: list[BlueprintConstant] = Field(
        default_factory=list, description="List of constant variable names available in the blueprint"
    )
    constant_wires: list[WiringRule] = Field(
        default_factory=list,
        description="List of wiring rules that connect constant variables to template inputs",
    )


class BlueprintNode(BaseModel):
    node_id: uuid.UUID = Field(
        ...,
        description="Identifies the node in the wiring and overrides: the template id for the first copy of a "
        "template, a new id for further copies",
    )
    template_id: uuid.UUID = Field(...)
    label: str | None = Field(default=None, description="Name of the node; unset shows 'Redis', 'Redis (2)', ...")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("label")
    @classmethod
    def _blank_label_is_unset(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


def nodes_from_template_ids(template_ids: list[uuid.UUID]) -> list[BlueprintNode]:
    """Nodes of clients that send template ids: one copy of each template."""
    return [BlueprintNode(node_id=tid, template_id=tid) for tid in template_ids]


def validate_nodes(nodes: list[BlueprintNode], external_template_ids: list[uuid.UUID]) -> None:
    """
    Node ids identify nodes in the wiring and overrides, where an external template is identified by its
    template id: they must be unique and must not be the id of another template of the blueprint.
    """
    node_ids = [n.node_id for n in nodes]
    if len(node_ids) != len(set(node_ids)):
        raise ValueError("Blueprint node ids must be unique")
    external_ids = set(external_template_ids)
    if both := external_ids & {n.template_id for n in nodes}:
        raise ValueError(f"Template {next(iter(both))} is both in the blueprint and an external input of it")
    other_template_ids = external_ids | {n.template_id for n in nodes}
    for node in nodes:
        if node.node_id != node.template_id and node.node_id in other_template_ids:
            raise ValueError(f"Node id {node.node_id} is the id of another template")


class BlueprintCreate(BaseModel):
    name: str = Field(...)
    description: str = Field(default="")
    nodes: list[BlueprintNode] | None = Field(
        default=None,
        description="Ordered templates of the blueprint; a template may appear more than once",
    )
    template_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Ordered list of template IDs, used when nodes are not given",
    )
    external_template_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Template IDs for external (input) parent templates",
    )
    wiring: list[WiringRule] = Field(default_factory=list)
    default_variables: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="Per-node default variable overrides keyed by node_id",
    )
    configuration: BlueprintConfiguration = Field(default_factory=BlueprintConfiguration)
    labels: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def _nodes(self) -> "BlueprintCreate":
        if self.nodes is None:
            self.nodes = nodes_from_template_ids(self.template_ids)
        if not self.nodes:
            raise ValueError("A blueprint needs at least one template")
        validate_nodes(self.nodes, self.external_template_ids)
        return self


class BlueprintUpdate(BaseModel):
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)
    nodes: list[BlueprintNode] | None = Field(default=None)
    template_ids: list[uuid.UUID] | None = Field(default=None)
    external_template_ids: list[uuid.UUID] | None = Field(default=None)
    wiring: list[WiringRule] | None = Field(default=None)
    default_variables: dict[str, dict[str, Any]] | None = Field(default=None)
    configuration: BlueprintConfiguration = Field(default_factory=BlueprintConfiguration)
    labels: list[str] | None = Field(default=None)

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def at_least_one_field_present(cls, values):
        if not isinstance(values, dict):
            return values
        if not any(values.get(field) not in (None, [], "") for field in BlueprintUpdate.model_fields):
            raise ValueError("At least one field must be provided in Blueprint update.")
        return values

    @model_validator(mode="after")
    def _nodes(self) -> "BlueprintUpdate":
        # Checked with the external templates by the service, which may keep the stored ones
        if self.nodes is None and self.template_ids is not None:
            self.nodes = nodes_from_template_ids(self.template_ids)
        return self


class BlueprintShort(BaseModel):
    id: uuid.UUID
    name: str

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "blueprint"


class BlueprintResponse(BaseModel):
    id: uuid.UUID = Field(...)
    name: str = Field(...)
    description: str = Field(default="")

    templates: list[TemplateShort] = Field(default_factory=list)
    nodes: list[BlueprintNode] = Field(default_factory=list)
    external_templates: list[TemplateShort] = Field(default_factory=list)
    wiring: list[WiringRule] = Field(default_factory=list)
    default_variables: dict[str, dict[str, Any]] = Field(default_factory=dict)
    configuration: BlueprintConfiguration = Field(default_factory=BlueprintConfiguration)
    labels: list[str] = Field(default_factory=list)

    status: ModelStatus = Field(default=ModelStatus.ENABLED)
    revision_number: int = Field(default=1)
    created_by: UserShort | uuid.UUID = Field(...)

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), frozen=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "blueprint"
