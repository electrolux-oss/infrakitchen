import uuid
from typing import cast

import strawberry
from strawberry_sqlalchemy_mapper import StrawberrySQLAlchemyMapper

from application.services.model import Service, ServiceRegistry, ServiceSecret, ServiceSecretScope
from graphql_api.modules.integration.types import IntegrationType
from graphql_api.modules.project.types import ProjectType
from graphql_api.modules.secret.types import SecretType
from graphql_api.modules.source_code.types import SourceCodeType
from graphql_api.modules.user.types import UserType


service_mapper = StrawberrySQLAlchemyMapper()


@service_mapper.type(ServiceRegistry)
class ServiceRegistryType:
    __exclude__ = ["registry_integration"]

    id: uuid.UUID = strawberry.UNSET
    registry_integration: IntegrationType | None = None


def resolve_secret_source(root: strawberry.Parent[ServiceSecret]) -> str:
    return "secret" if root.secret_id else "inline"


@service_mapper.type(ServiceSecret)
class ServiceSecretType:
    __exclude__ = ["value", "secret", "scope"]

    id: uuid.UUID = strawberry.UNSET
    secret: SecretType | None = None
    source: str = strawberry.field(resolver=resolve_secret_source)


def resolve_build_secrets(root: strawberry.Parent[Service]) -> list[ServiceSecretType]:
    return cast(
        list[ServiceSecretType], [secret for secret in root.secrets if secret.scope == ServiceSecretScope.BUILD]
    )


@service_mapper.type(Service)
class ServiceType:
    # Relations are re-declared below with their own GraphQL types
    __exclude__ = ["created_by", "project", "source_code", "registries", "base_image_registries", "secrets"]

    id: uuid.UUID = strawberry.UNSET
    creator: UserType | None = None
    owners: list[UserType] = strawberry.field(default_factory=list)
    project: ProjectType | None = None
    source_code: SourceCodeType | None = None
    registries: list[ServiceRegistryType] = strawberry.field(default_factory=list)
    base_image_registries: list[IntegrationType] = strawberry.field(default_factory=list)
    build_secrets: list[ServiceSecretType] = strawberry.field(resolver=resolve_build_secrets)

    @strawberry.field
    def entity_name(self) -> str:
        return "service"


service_mapper.finalize()
