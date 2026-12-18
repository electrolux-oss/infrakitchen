from datetime import datetime, UTC
from typing import Annotated, Any, Literal, TypeVar, cast
import re
import uuid

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field
from pydantic_core import MISSING

from application.common.schema import DependencyConfig, DependencyTag, OptionalUUID
from application.projects.schema import ProjectShort
from application.secrets.schema import SecretShort
from application.templates.schema import TemplateShort
from application.integrations.schema import IntegrationShort
from application.source_code_versions.schema import SourceCodeVersionShort
from application.validation_rules.schema import ValidationRuleResponse
from application.workspaces.schema import WorkspaceShort
from application.worker_templates.schema import WorkerTemplateShort
from core.tools.schema import ToolShort
from core.constants.model import ModelState, ModelStatus
from core.users.schema import UserShort
from ..storages.schema import StorageShort

_PATTERN_PLACEHOLDER_RE = re.compile(r"\{([^}]*)\}")
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


def _validate_string_with_pattern(value: str) -> str:
    if "{" not in value and "}" not in value:
        return value

    if value.count("{") != value.count("}"):
        raise ValueError("Invalid name pattern: mismatched braces.")

    placeholders = _PATTERN_PLACEHOLDER_RE.findall(value)
    if not placeholders:
        raise ValueError("Invalid name pattern: found '{' but no valid placeholders.")
    for placeholder in placeholders:
        if not _IDENTIFIER_RE.match(placeholder):
            raise ValueError(
                f"Invalid placeholder '{{{placeholder}}}' in name pattern. "
                "Placeholders must be valid identifiers (letters, digits, underscores)."
            )
    return value


StringWithPattern = Annotated[str, AfterValidator(_validate_string_with_pattern)]


class Outputs(BaseModel):
    """
    Used for getting outputs from automation
    """

    name: str = Field(..., frozen=True)
    value: Any = Field(..., frozen=True)
    sensitive: bool = Field(default=False)


class Variables(BaseModel):
    """
    Used for setting variables for automation
    """

    name: str = Field(...)
    value: Any = Field(...)
    sensitive: bool = Field(default=False)
    type: str = Field(default="any")
    description: str = Field(default="")


DependencyType = TypeVar("DependencyType", DependencyTag, DependencyConfig)


class ResourceShort(BaseModel):
    id: uuid.UUID = Field(...)

    name: str = Field(
        ...,
        frozen=True,
    )

    template: TemplateShort = Field(...)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "resource"


class ResourceResponse(BaseModel):
    id: uuid.UUID = Field(...)

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), frozen=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    state: Literal[
        ModelState.PROVISIONED,
        ModelState.PROVISION,
        ModelState.DESTROY,
        ModelState.DESTROYED,
    ] = Field(default=ModelState.PROVISION)
    status: Literal[
        ModelStatus.QUEUED,
        ModelStatus.IN_PROGRESS,
        ModelStatus.DONE,
        ModelStatus.ERROR,
        ModelStatus.UNKNOWN,
        ModelStatus.APPROVAL_PENDING,
        ModelStatus.PENDING,
        ModelStatus.REJECTED,
        ModelStatus.READY,
    ] = Field(default=ModelStatus.QUEUED)

    abstract: bool = Field(default=False)
    revision_number: int = Field(default=1)
    creator: UserShort = Field()

    name: str = Field(
        ...,
        frozen=True,
    )
    description: str = Field(default="")
    template: TemplateShort = Field(...)

    source_code_version: SourceCodeVersionShort | None = Field(...)
    source_code_version_id: uuid.UUID | None = Field(
        default=None,
    )
    integration_ids: list[IntegrationShort] = Field(
        default=[],
    )

    secret_ids: list[SecretShort] = Field(
        default=[],
    )

    storage: StorageShort | None = Field(...)
    storage_path: StringWithPattern | None = Field(
        default=None,
    )
    tool: ToolShort | None = Field(default=None)
    worker_template: WorkerTemplateShort | None = Field(default=None)
    variables: list[Variables] = Field(default=[])
    outputs: list[Outputs] = Field(default=[])
    dependency_tags: list[DependencyTag] = Field(default_factory=list)
    dependency_config: list[DependencyConfig] = Field(default_factory=list)
    parents: list[ResourceShort] = Field(
        default_factory=list,
    )
    children: list[ResourceShort] = Field(
        default_factory=list,
    )
    labels: list[str] = Field(default_factory=list)
    workspace: WorkspaceShort | None = Field(default=None)
    workspace_id: uuid.UUID | None = Field(
        default=None,
    )
    project_id: uuid.UUID | None = Field(default=None)
    project: ProjectShort | None = Field(default=None)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "resource"


class ResourceCreate(BaseModel):
    name: StringWithPattern = Field(
        ...,
    )
    description: str = Field(default="")
    template_id: uuid.UUID = Field(..., frozen=True)

    source_code_version_id: uuid.UUID | None = Field(
        default=None,
    )
    integration_ids: list[uuid.UUID] = Field(
        default=[],
    )

    secret_ids: list[uuid.UUID] = Field(
        default=[],
    )

    storage_id: uuid.UUID | StorageShort | None = Field(
        default=None,
    )
    storage_path: StringWithPattern | None = Field(
        default=None,
    )
    tool_id: uuid.UUID | None = Field(default=None)
    worker_template_id: uuid.UUID | None = Field(default=None)
    variables: list[Variables] = Field(default=[])
    dependency_tags: list[DependencyTag] = Field(default_factory=list)
    dependency_config: list[DependencyConfig] = Field(default_factory=list)
    parents: list[uuid.UUID] = Field(
        default_factory=list,
    )
    children: list[uuid.UUID] = Field(
        default_factory=list,
    )
    labels: list[str] = Field(default_factory=list)
    workspace_id: OptionalUUID = Field(
        default=None,
    )
    project_id: OptionalUUID = Field(
        default=None,
    )


class ResourceUpdate(BaseModel):
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)
    source_code_version_id: uuid.UUID | None = Field(
        default=None,
    )
    integration_ids: list[uuid.UUID] | None = Field(
        default=None,
    )
    secret_ids: list[uuid.UUID] | None = Field(
        default=None,
    )
    variables: list[Variables] | None = Field(default=None)
    dependency_tags: list[DependencyTag] | None = Field(default=None)
    dependency_config: list[DependencyConfig] | None = Field(default=None)
    labels: list[str] | None = Field(default=None)
    workspace_id: OptionalUUID = Field(
        default=cast(Any, MISSING),
    )
    project_id: OptionalUUID = Field(
        default=cast(Any, MISSING),
    )
    tool_id: OptionalUUID = Field(
        default=cast(Any, MISSING),
    )
    worker_template_id: OptionalUUID = Field(
        default=cast(Any, MISSING),
    )

    # critical change, as changing storage may cause issues with existing resources
    storage_id: uuid.UUID | StorageShort | None = Field(
        default=None,
    )
    storage_path: str | None = Field(
        default=None,
    )


class ResourceWithConfigs(BaseModel):
    """
    Used for getting resource with configs to setup new children resources
    """

    id: uuid.UUID
    name: str
    template_id: uuid.UUID
    source_code_version_id: uuid.UUID | None
    integration_ids: list[uuid.UUID | IntegrationShort]
    variables: list[Variables]
    dependency_tags: list[DependencyTag]
    dependency_config: list[DependencyConfig]
    outputs: list[Outputs]
    model_config = ConfigDict(from_attributes=True)


class DependencySource(BaseModel):
    kind: Literal["project", "resource"]
    name: str


class InheritedTag(BaseModel):
    name: str
    value: Any
    source: DependencySource


class ResourceVariableSchema(BaseModel):
    """
    Used for getting resource with configs to setup new children resources
    """

    name: str
    type: str
    description: str | None = Field(default=None)
    options: list[str] = Field(default_factory=list)
    required: bool = Field(default=False)
    frozen: bool = Field(default=False)
    unique: bool = Field(default=False)
    sensitive: bool = Field(default=False)
    restricted: bool = Field(default=False)
    inherited_from: str | None = Field(default=None)
    config_source: DependencySource | None = Field(default=None)
    inherited_tags: list[InheritedTag] = Field(default_factory=list)
    value: Any | None = Field(default=None)
    index: int = Field(default=0)
    validation_rules: list[ValidationRuleResponse] = Field(default_factory=list)


class ResourceTreeResponse(BaseModel):
    id: uuid.UUID
    template_id: uuid.UUID
    name: str
    state: str
    status: str
    template_name: str
    node_id: uuid.UUID
    children: list["ResourceTreeResponse"] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


ResourceTreeResponse.model_rebuild()


class RoleResourcesResponse(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    resource_name: str
    role: str
    action: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class UserResourceResponse(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    resource_name: str
    action: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )
