import uuid

import strawberry
from strawberry.types import Info
from strawberry_sqlalchemy_mapper import StrawberrySQLAlchemyMapper

from application.resources.model import Resource
from application.validation_rules.schema import ValidationRuleResponse

from graphql_api.modules.task_queue.types import EntityQueueStatusType, resolve_task_queue_status
from graphql_api.dataloaders.entity_loaders import (
    get_favorite_status_loader,
    get_scheduled_action_loader,
    get_resource_drift_loader,
    get_resource_temp_state_loader,
)
from graphql_api.modules.tool.types import ToolType
from graphql_api.modules.worker_template.types import WorkerTemplateShortType
from graphql_api.modules.integration.types import IntegrationType
from graphql_api.modules.resource_drift.types import ResourceDriftType
from graphql_api.modules.resource_temp_state.types import ResourceTempStateType
from graphql_api.modules.secret.types import SecretType
from graphql_api.modules.source_code_version.types import SourceCodeVersionType
from graphql_api.modules.storage.types import StorageType
from graphql_api.modules.template.types import TemplateType
from graphql_api.modules.task.types import TaskType
from graphql_api.modules.user.types import UserType
from graphql_api.modules.workspace.types import WorkspaceType
from graphql_api.modules.project.types import ProjectType


resource_mapper = StrawberrySQLAlchemyMapper()


@resource_mapper.type(Resource)
class ResourceType:
    __exclude__ = [
        "template_id",
        "template",
        "storage",
        "storage_id",
        "tool",
        "tool_id",
        "worker_template",
        "worker_template_id",
        "integration_ids",
        "secret_ids",
        "parents",
        "children",
        "created_by",
        "workspace_id",
        "project_id",
        "project",
        "source_code_version_id",
    ]

    id: uuid.UUID = strawberry.UNSET
    template: TemplateType | None = None
    storage: StorageType | None = None
    tool: ToolType | None = None
    # not the full type: its configuration is only for worker template admins
    worker_template: WorkerTemplateShortType | None = None
    workspace: WorkspaceType | None = None
    project: ProjectType | None = None
    source_code_version: SourceCodeVersionType | None = None
    integration_ids: list[IntegrationType] | None = None
    secret_ids: list[SecretType] | None = None
    parents: list["ResourceType"] | None = None
    children: list["ResourceType"] | None = None
    creator: UserType | None = None

    @strawberry.field
    def entity_name(self) -> str:
        return "resource"

    @strawberry.field
    async def task_queue_status(self, info: Info) -> EntityQueueStatusType | None:
        return await resolve_task_queue_status(info, "resource", self.id)

    @strawberry.field
    async def is_favorite(self, info: Info) -> bool:
        user = info.context.get("user")
        if user is None:
            return False

        loader = get_favorite_status_loader(info, str(user.id), "resource")
        return await loader.load(str(self.id))

    @strawberry.field
    async def temp_state(self, info: Info) -> ResourceTempStateType | None:
        loader = get_resource_temp_state_loader(info)
        temp_state = await loader.load(str(self.id))
        if temp_state is None:
            return None

        return ResourceTempStateType(**temp_state)

    @strawberry.field
    async def drift(self, info: Info) -> ResourceDriftType | None:
        """Result of the last drift check; None while the resource was never checked."""
        return await get_resource_drift_loader(info).load(str(self.id))  # type: ignore[return-value]

    @strawberry.field
    async def scheduled_actions(self, info: Info) -> list[TaskType]:
        loader = get_scheduled_action_loader(info, "resource")
        scheduled_actions = await loader.load(str(self.id))
        return [scheduled_actions] if scheduled_actions else []


resource_mapper.finalize()


@strawberry.type
class ValidationRuleResponseType:
    id: uuid.UUID | None
    target_type: str
    description: str | None
    min_value: str | None
    max_value: str | None
    regex_pattern: str | None
    max_length: int | None

    @classmethod
    def from_pydantic(cls, rule: ValidationRuleResponse) -> "ValidationRuleResponseType":
        return cls(
            id=rule.id,
            target_type=rule.target_type,
            description=rule.description,
            min_value=str(rule.min_value) if rule.min_value is not None else None,
            max_value=str(rule.max_value) if rule.max_value is not None else None,
            regex_pattern=rule.regex_pattern,
            max_length=rule.max_length,
        )


@strawberry.type
class DependencySourceType:
    kind: str
    name: str


@strawberry.type
class InheritedTagType:
    name: str
    value: strawberry.scalars.JSON | None
    source: DependencySourceType


@strawberry.type
class ResourceVariableSchemaType:
    name: str
    type: str
    description: str | None
    options: list[str]
    required: bool
    frozen: bool
    unique: bool
    sensitive: bool
    restricted: bool
    inherited_from: str | None
    config_source: DependencySourceType | None
    inherited_tags: list[InheritedTagType]
    value: strawberry.scalars.JSON | None
    index: int
    validation_rules: list[ValidationRuleResponseType]


@strawberry.type
class ResourceDownloadType:
    filename: str
    content_type: str
    content_base64: str
