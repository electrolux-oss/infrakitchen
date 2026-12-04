import uuid
from typing import cast

import strawberry
from strawberry.types import Info
from strawberry.experimental import pydantic as strawberry_pydantic

from application.services.dependencies import get_service_service
from application.services.model import ServiceSecretScope
from application.services.schema import ServiceCreate, ServiceUpdate
from application.services.service import ServiceService
from application.source_codes.dependencies import get_source_code_service
from core.base_models import PatchBodyModel
from core.constants.model import ModelActions
from core.errors import AccessDenied
from core.users.functions import user_has_access_to_entity, user_is_super_admin
from graphql_api.helpers import IsAuthenticated, check_api_permission
from graphql_api.modules.notification.types import SubscriptionType
from graphql_api.modules.permission.mutations import EntityPolicyCreateInput
from graphql_api.modules.permission.types import PermissionType
from graphql_api.modules.service.types import ServiceType
from graphql_api.modules.source_code.types import SourceCodeType


@strawberry_pydantic.input(model=ServiceCreate, all_fields=True)
class ServiceCreateInput:
    name: str = strawberry.UNSET
    description: str = ""
    project_id: uuid.UUID | None = None
    source_code_id: str | None = None
    repository_url: str | None = None
    repository_integration_id: uuid.UUID | None = None
    labels: list[str] = strawberry.field(default_factory=list)
    owners: list[uuid.UUID] = strawberry.field(default_factory=list)


@strawberry_pydantic.input(model=ServiceUpdate, all_fields=False)
class ServiceUpdateInput:
    name: str | None = None
    description: str | None = None
    project_id: uuid.UUID | None = None
    repository_url: str | None = None
    repository_integration_id: uuid.UUID | None = None
    dockerfile_path: str | None = None
    build_context: str | None = None
    build_platforms: list[str] | None = None
    labels: list[str] | None = None
    owners: list[uuid.UUID] | None = None


@strawberry.input
class ServiceSubscriptionCreateInput:
    service_id: str
    user_id: str | None = None


@strawberry.input
class ServiceSubscriptionDeleteInput:
    service_id: str
    user_id: str | None = None


async def _editable_service(info: Info, service_id: uuid.UUID) -> ServiceService:
    service = get_service_service(info.context["session"])
    actions = await service.get_actions(service_id=service_id, requester=info.context["request"].state.user)
    if ModelActions.EDIT not in actions:
        raise AccessDenied(f"Access denied for action {ModelActions.EDIT.value}")
    return service


@strawberry.type
class ServiceMutation:
    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_service(self, info: Info, input: ServiceCreateInput) -> ServiceType:
        await check_api_permission(info, "service", ["admin"])
        session = info.context["session"]
        requester = info.context["request"].state.user
        service = get_service_service(session)
        return await service.create_service(service=input.to_pydantic(), requester=requester)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def update_service(self, info: Info, id: uuid.UUID, input: ServiceUpdateInput) -> ServiceType:
        session = info.context["session"]
        requester = info.context["request"].state.user
        service = get_service_service(session)

        if ModelActions.EDIT not in await service.get_actions(service_id=id, requester=requester):
            raise AccessDenied(f"Access denied for action {ModelActions.EDIT.value}")

        return await service.update_service(service_id=str(id), service=input.to_pydantic(), requester=requester)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def add_service_registry(
        self,
        info: Info,
        service_id: uuid.UUID,
        registry_integration_id: uuid.UUID,
        image_repository: str,
    ) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.add_registry(
            service_id=service_id,
            registry_integration_id=registry_integration_id,
            image_repository=image_repository,
            requester=info.context["request"].state.user,
        )

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def remove_service_registry(self, info: Info, service_id: uuid.UUID, id: uuid.UUID) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.remove_registry(service_id, id, info.context["request"].state.user)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def add_service_base_image_registry(
        self, info: Info, service_id: uuid.UUID, integration_id: uuid.UUID
    ) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.add_base_image_registry(service_id, integration_id, info.context["request"].state.user)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def remove_service_base_image_registry(
        self, info: Info, service_id: uuid.UUID, integration_id: uuid.UUID
    ) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.remove_base_image_registry(service_id, integration_id, info.context["request"].state.user)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def set_service_build_secret(
        self,
        info: Info,
        service_id: uuid.UUID,
        name: str,
        value: str | None = None,
        secret_id: uuid.UUID | None = None,
        secret_key: str | None = None,
    ) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.set_secret(
            service_id,
            ServiceSecretScope.BUILD,
            name,
            info.context["request"].state.user,
            value=value,
            secret_id=secret_id,
            secret_key=secret_key,
        )

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def remove_service_build_secret(self, info: Info, service_id: uuid.UUID, name: str) -> ServiceType:
        service = await _editable_service(info, service_id)
        return await service.remove_secret(
            service_id, ServiceSecretScope.BUILD, name, info.context["request"].state.user
        )

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def sync_service_source_code(self, info: Info, id: uuid.UUID) -> SourceCodeType:
        session = info.context["session"]
        requester = info.context["request"].state.user
        service = get_service_service(session)

        if ModelActions.EDIT not in await service.get_actions(service_id=id, requester=requester):
            raise AccessDenied(f"Access denied for action {ModelActions.SYNC.value}")

        existing = await service.query_by_id(id, fields={"sourceCodeId": None})
        if not existing or not existing.source_code_id:
            raise ValueError("The service has no code repository to sync")

        return await get_source_code_service(session=session).patch_action(
            source_code_id=str(existing.source_code_id),
            body=PatchBodyModel(action=ModelActions.SYNC),
            requester=requester,
        )

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_service(self, info: Info, id: uuid.UUID) -> bool:
        session = info.context["session"]
        requester = info.context["request"].state.user
        service = get_service_service(session)

        if ModelActions.DELETE not in await service.get_actions(service_id=id, requester=requester):
            raise AccessDenied(f"Access denied for action {ModelActions.DELETE.value}")

        await service.delete(service_id=str(id), requester=requester)
        return True

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_service_policy(self, info: Info, input: EntityPolicyCreateInput) -> list[PermissionType]:
        session = info.context["session"]
        requester = info.context["request"].state.user

        if not await user_has_access_to_entity(requester, input.entity_id, "admin", "service"):  # pyright: ignore
            raise AccessDenied("Access denied: admin access to service required")

        service = get_service_service(session)
        return await service.create_service_policy(
            service_policy=input.to_pydantic(),
            requester=requester,
        )

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def create_service_subscription(
        self,
        info: Info,
        input: ServiceSubscriptionCreateInput,
    ) -> list[SubscriptionType]:
        session = info.context["session"]
        requester = info.context["request"].state.user

        if input.user_id and str(input.user_id) != str(requester.id):
            if not await user_is_super_admin(requester):
                raise AccessDenied("Only super admins can create subscriptions for other users")

        service = get_service_service(session)
        subscriptions = await service.create_service_subscription(
            service_id=input.service_id,
            requester=requester,
            user_id=input.user_id,
        )
        return cast(list[SubscriptionType], subscriptions)

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def delete_service_subscription(
        self,
        info: Info,
        input: ServiceSubscriptionDeleteInput,
    ) -> bool:
        session = info.context["session"]
        requester = info.context["request"].state.user

        user_id = input.user_id
        if user_id and str(user_id) != str(requester.id):
            if not await user_is_super_admin(requester):
                raise AccessDenied("Only super admins can delete subscriptions for other users")

        service = get_service_service(session)
        return await service.delete_service_subscription(
            service_id=input.service_id,
            requester=requester,
            user_id=user_id,
        )
