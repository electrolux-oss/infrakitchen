import uuid

import strawberry
from strawberry.types import Info
from strawberry_sqlalchemy_mapper import StrawberrySQLAlchemyMapper

from application.templates.model import Template
from core.users.functions import user_has_access_to_entity

from graphql_api.modules.user.types import UserType


template_mapper = StrawberrySQLAlchemyMapper()


@strawberry.type
class TemplateShortType:
    id: uuid.UUID
    name: str
    abstract: bool
    policy_restricted: bool = False
    cloud_resource_types: list[str]

    @strawberry.field
    def entity_name(self) -> str:
        return "template"


@template_mapper.type(Template)
class TemplateType:
    __exclude__ = ["children", "parents", "created_by"]

    id: uuid.UUID = strawberry.UNSET
    policy_restricted: bool = False
    children: list[TemplateShortType] | None = None
    parents: list[TemplateShortType] | None = None
    creator: UserType | None = None

    @strawberry.field
    def entity_name(self) -> str:
        return "template"

    @strawberry.field
    async def resources_count(self, info: Info) -> int:
        return await info.context["loaders"]["template_resource_count"].load(str(self.id))

    @strawberry.field
    async def source_code_versions_count(self, info: Info) -> int:
        return await info.context["loaders"]["template_source_code_version_count"].load(str(self.id))

    @strawberry.field
    async def can_create_resource(self, info: Info) -> bool:
        if not self.policy_restricted:
            return True
        requester = info.context["request"].state.user
        return await user_has_access_to_entity(requester, self.id, "read", "template")


template_mapper.finalize()
