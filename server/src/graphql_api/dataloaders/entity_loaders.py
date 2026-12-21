from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from strawberry.dataloader import DataLoader
from strawberry.types import Info

from application.announcements.model import Announcement
from application.executors.model import Executor
from application.favorites.model import Favorite
from application.integrations.model import Integration
from application.projects.model import Project
from application.resource_drifts.crud import ResourceDriftCRUD
from application.general_settings.model import AI_ASSIST_SETTINGS_ID, GENERAL_SETTINGS_ID, MCP_SETTINGS_ID
from application.resource_drifts.model import DRIFT_SETTINGS_ID, ResourceDrift
from application.resource_temp_state.model import ResourceTempState
from application.resources.model import Resource
from application.services.model import Service
from application.secrets.model import Secret
from application.source_codes.model import SourceCode
from application.source_code_versions.model import SourceCodeVersion
from application.storages.model import Storage
from application.worker_templates.dependencies import get_worker_template_service
from application.templates.model import Template
from application.workspaces.model import Workspace
from application.workflows.model import Workflow
from core.auth_providers.model import AuthProvider
from core.feature_flags.model import FeatureFlag
from core.personal_access_tokens.model import PersonalAccessToken
from core.tools.model import Tool
from core.task_queue.crud import TaskQueueCRUD
from core.task_queue.model import EntityQueueStatus
from core.task_queue.service import TaskQueueService, worker_alive_seconds
from core.tasks.model import TaskEntity
from core.users.model import User
from core.workers.model import Worker


async def _load_integrations(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Integration.id, Integration.name, Integration.integration_provider).where(Integration.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": row.name,
            "entityName": "integration",
            # Integration detail links include the provider route segment.
            "integrationProvider": row.integration_provider,
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_projects(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Project.id, Project.name).where(Project.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "project"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_services(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Service.id, Service.name).where(Service.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "service"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_resources(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = (
        select(
            Resource.id,
            Resource.name,
            Resource.status,
            Resource.state,
            Resource.updated_at,
            Template.name.label("template_name"),
        )
        .outerjoin(Template, Resource.template_id == Template.id)
        .where(Resource.id.in_(keys))
    )
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": row.name,
            "status": row.status,
            "state": row.state,
            "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
            "entityName": "resource",
            "template": {"name": row.template_name} if row.template_name else None,
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_resource_temp_states_by_resource(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(ResourceTempState).where(ResourceTempState.resource_id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.resource_id): {
            "id": row.id,
            "resource_id": row.resource_id,
            "value": row.value,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        for row in result.scalars()
    }
    return [mapping.get(key) for key in keys]


async def _load_resource_drifts_by_resource(keys: list[str], session: AsyncSession) -> list[ResourceDrift | None]:
    mapping = {str(row.resource_id): row for row in await ResourceDriftCRUD(session).get_by_resource_ids(keys)}
    return [mapping.get(key) for key in keys]


async def _load_scheduled_actions_by_entity(
    keys: list[str], session: AsyncSession, entity_type: str
) -> list[TaskEntity | None]:
    stmt = (
        select(TaskEntity)
        .where(
            TaskEntity.entity == entity_type,
            TaskEntity.entity_id.in_(keys),
            TaskEntity.run_at.is_not(None),
        )
        .order_by(TaskEntity.run_at.asc())
    )
    result = await session.execute(stmt)
    mapping: dict[str, TaskEntity] = {str(row.entity_id): row for row in result.scalars()}
    return [mapping.get(key) for key in keys]


# Entity pages also show tasks queued under other controllers for the same id
# (workspace syncs are queued with the resource id).
TASK_QUEUE_ENTITIES: dict[str, tuple[str, ...]] = {"resource": ("resource", "workspace")}


async def _load_task_queue_status(
    keys: list[str], session: AsyncSession, entity_type: str
) -> list[EntityQueueStatus | None]:
    service = TaskQueueService(crud=TaskQueueCRUD(session=session))
    statuses = await service.get_entity_queue_status(
        list(TASK_QUEUE_ENTITIES.get(entity_type, (entity_type,))),
        [UUID(key) for key in keys],
        worker_alive_seconds(),
    )
    await get_worker_template_service(session).describe_queue_pools(statuses)
    return [statuses.get(UUID(key)) for key in keys]


async def _load_storages(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Storage.id, Storage.name).where(Storage.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "storage"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_tools(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Tool.id, Tool.name, Tool.version, Tool.os, Tool.arch).where(Tool.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": f"{row.name} {row.version} ({row.os}/{row.arch})",
            "tool": row.name,
            "entityName": "tool",
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_executors(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(
        Executor.id,
        Executor.name,
        Executor.status,
        Executor.state,
        Executor.updated_at,
    ).where(Executor.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": row.name,
            "status": row.status,
            "state": row.state,
            "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
            "entityName": "executor",
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_workspaces(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Workspace.id, Workspace.name, Workspace.workspace_provider).where(Workspace.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": row.name,
            "entityName": "workspace",
            "workspaceProvider": row.workspace_provider,
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_source_codes(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(SourceCode.id, SourceCode.source_code_url, SourceCode.source_code_provider).where(
        SourceCode.id.in_(keys)
    )
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": row.source_code_url,
            "sourceCodeUrl": row.source_code_url,
            "sourceCodeProvider": row.source_code_provider,
            "entityName": "source_code",
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_source_code_versions(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(
        SourceCodeVersion.id,
        SourceCodeVersion.source_code_folder,
        SourceCodeVersion.source_code_version,
        SourceCodeVersion.source_code_branch,
    ).where(SourceCodeVersion.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {
            "id": str(row.id),
            "name": f"{row.source_code_folder}:{row.source_code_version or row.source_code_branch}",
            "entityName": "source_code_version",
            "sourceCodeVersion": row.source_code_version,
            "sourceCodeBranch": row.source_code_branch,
        }
        for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_templates(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Template.id, Template.name).where(Template.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "template"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_auth_providers(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(AuthProvider.id, AuthProvider.name).where(AuthProvider.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "auth_provider"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_secrets(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Secret.id, Secret.name).where(Secret.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "secret"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_workflows(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(Workflow.id, Workflow.action).where(Workflow.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.action, "entityName": "workflow"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_personal_access_tokens(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    """Resolve personal access tokens for entity links (e.g. audit log rows).

    Tokens are named, managed on the owner's user page, and have no detail
    route of their own, so they surface like any other named entity.
    """
    stmt = select(PersonalAccessToken.id, PersonalAccessToken.name).where(PersonalAccessToken.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "personal_access_token"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_feature_flags(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    """Resolve feature flags for entity links (e.g. audit log rows).

    Flags have a name but no detail route of their own — they are managed in
    the admin panel's Feature Flags tab — so they surface named but unlinked.
    """
    stmt = select(FeatureFlag.id, FeatureFlag.name).where(FeatureFlag.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.name, "entityName": "feature_flag"} for row in result
    }
    return [mapping.get(key) for key in keys]


ANNOUNCEMENT_NAME_LENGTH = 60


async def _load_announcements(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    """Name announcements in entity links (e.g. audit log rows) by the start of their message.

    They are managed in the admin panel, not on a detail route.
    """
    stmt = select(Announcement.id, Announcement.message).where(Announcement.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {}
    for row in result:
        message: str = row.message
        name = message if len(message) <= ANNOUNCEMENT_NAME_LENGTH else f"{message[: ANNOUNCEMENT_NAME_LENGTH - 1]}…"
        mapping[str(row.id)] = {"id": str(row.id), "name": name, "entityName": "announcement"}
    return [mapping.get(key) for key in keys]


def _settings_loader(
    settings_id: UUID, name: str, entity_name: str
) -> Callable[[list[str]], Awaitable[list[dict[str, Any] | None]]]:
    """Name global settings in entity links (e.g. audit log rows).

    Like feature flags, they are managed in the admin panel, not on a detail route.
    Their audit logs use a fixed id, so nothing has to be read.
    """
    settings_key = str(settings_id)

    async def load(keys: list[str]) -> list[dict[str, Any] | None]:
        return [{"id": key, "name": name, "entityName": entity_name} if key == settings_key else None for key in keys]

    return load


_load_drift_settings = _settings_loader(DRIFT_SETTINGS_ID, "Drift detection settings", "drift_settings")
_load_general_settings = _settings_loader(GENERAL_SETTINGS_ID, "General settings", "general_settings")
_load_mcp_settings = _settings_loader(MCP_SETTINGS_ID, "MCP settings", "mcp_settings")
_load_ai_assist_settings = _settings_loader(AI_ASSIST_SETTINGS_ID, "AI Assist settings", "ai_assist_settings")


async def _load_users(keys: list[str], session: AsyncSession) -> list[dict[str, Any] | None]:
    stmt = select(User.id, User.identifier).where(User.id.in_(keys))
    result = await session.execute(stmt)
    mapping: dict[str, dict[str, Any]] = {
        str(row.id): {"id": str(row.id), "name": row.identifier, "entityName": "user"} for row in result
    }
    return [mapping.get(key) for key in keys]


async def _load_favorite_status_for_component(
    keys: list[str], user_id: str, component_type: str, session: AsyncSession
) -> list[bool]:
    """Load favorite status for a component type for a specific user."""
    stmt = select(Favorite.component_id).where(
        Favorite.user_id == user_id,
        Favorite.component_type == component_type,
        Favorite.component_id.in_(keys),
    )
    result = await session.execute(stmt)
    favorited_ids = {str(row[0]) for row in result}
    return [key in favorited_ids for key in keys]


def get_favorite_status_loader(info: Info, user_id: str, component_type: str) -> DataLoader[str, bool]:
    """Get or create a DataLoader for component favorite status."""
    loaders = info.context["loaders"]
    loader_key = f"favorite_status:{component_type}:{user_id}"
    if loader_key not in loaders:
        session = info.context["session"]
        loaders[loader_key] = DataLoader[str, bool](
            load_fn=lambda keys: _load_favorite_status_for_component(list(keys), user_id, component_type, session)
        )
    return loaders[loader_key]


def get_resource_temp_state_loader(info: Info) -> DataLoader[str, dict[str, Any] | None]:
    return info.context["loaders"]["resource_temp_state_by_resource"]


def get_resource_drift_loader(info: Info) -> DataLoader[str, ResourceDrift | None]:
    return info.context["loaders"]["resource_drift_by_resource"]


def get_scheduled_action_loader(info: Info, entity_type: str) -> DataLoader[str, TaskEntity | None]:
    return info.context["loaders"][f"scheduled_actions_by_{entity_type}"]


async def _load_worker_hosts(keys: list[str], session: AsyncSession) -> list[str | None]:
    stmt = select(Worker.id, Worker.host).where(Worker.id.in_(keys))
    mapping = {str(row.id): row.host for row in await session.execute(stmt)}
    return [mapping.get(key) for key in keys]


def get_worker_host_loader(info: Info) -> DataLoader[str, str | None]:
    loaders = info.context["loaders"]
    if "worker_host" not in loaders:
        session = info.context["session"]
        loaders["worker_host"] = DataLoader[str, str | None](
            load_fn=lambda keys: _load_worker_hosts(list(keys), session)
        )
    return loaders["worker_host"]


def get_task_queue_status_loader(info: Info, entity_type: str) -> DataLoader[str, EntityQueueStatus | None]:
    """Get or create a DataLoader for the queued/running tasks of an entity type."""
    loaders = info.context["loaders"]
    loader_key = f"task_queue_status:{entity_type}"
    if loader_key not in loaders:
        session = info.context["session"]
        loaders[loader_key] = DataLoader[str, EntityQueueStatus | None](
            load_fn=lambda keys: _load_task_queue_status(list(keys), session, entity_type)
        )
    return loaders[loader_key]


def entity_loaders(session: AsyncSession) -> dict[str, DataLoader[str, Any]]:
    integrations = DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_integrations(list(keys), session))
    return {
        "integration": integrations,
        # AI Assist responses are audited against the integration they were billed to
        "ai_assist": integrations,
        "project": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_projects(list(keys), session)),
        "service": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_services(list(keys), session)),
        "resource": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_resources(list(keys), session)),
        "resource_temp_state_by_resource": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_resource_temp_states_by_resource(list(keys), session)
        ),
        "resource_drift_by_resource": DataLoader[str, ResourceDrift | None](
            load_fn=lambda keys: _load_resource_drifts_by_resource(list(keys), session)
        ),
        "scheduled_actions_by_resource": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_scheduled_actions_by_entity(list(keys), session, "resource")
        ),
        "storage": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_storages(list(keys), session)),
        "executor": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_executors(list(keys), session)),
        "tool": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_tools(list(keys), session)),
        "scheduled_actions_by_executor": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_scheduled_actions_by_entity(list(keys), session, "executor")
        ),
        "workspace": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_workspaces(list(keys), session)),
        "source_code": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_source_codes(list(keys), session)
        ),
        "source_code_version": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_source_code_versions(list(keys), session)
        ),
        "template": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_templates(list(keys), session)),
        "auth_provider": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_auth_providers(list(keys), session)
        ),
        "secret": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_secrets(list(keys), session)),
        "workflow": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_workflows(list(keys), session)),
        "user": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_users(list(keys), session)),
        "personal_access_token": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_personal_access_tokens(list(keys), session)
        ),
        "feature_flag": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_feature_flags(list(keys), session)
        ),
        "drift_settings": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_drift_settings(list(keys))),
        "general_settings": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_general_settings(list(keys))
        ),
        "mcp_settings": DataLoader[str, dict[str, Any] | None](load_fn=lambda keys: _load_mcp_settings(list(keys))),
        "ai_assist_settings": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_ai_assist_settings(list(keys))
        ),
        "announcement": DataLoader[str, dict[str, Any] | None](
            load_fn=lambda keys: _load_announcements(list(keys), session)
        ),
    }


def has_entity_loader(info: Info, entity_type: str | None) -> bool:
    return entity_type in info.context["loaders"]


async def load_entity_data(info: Info, entity_type: str | None, entity_id: str | None) -> Any | None:
    """Load an entity by type and id through its dataloader; None when the type has no loader."""
    if entity_type is None or entity_id is None:
        return None
    loader = info.context["loaders"].get(entity_type)
    if loader is None:
        return None
    return await loader.load(str(entity_id))
