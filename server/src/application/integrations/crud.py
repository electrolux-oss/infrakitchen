from typing import Any
from uuid import UUID

from sqlalchemy import column, exists, func, literal, select, table
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import union_all

from application.executors.model import Executor
from application.resources.model import Resource
from application.source_codes.model import SourceCode
from application.storages.model import Storage

from core.database import (
    FieldSpec,
    evaluate_sqlalchemy_filters,
    restrict_ids_to,
    evaluate_sqlalchemy_pagination,
    evaluate_sqlalchemy_sorting,
)
from core.utils.model_tools import is_valid_uuid

from .model import Integration
from .query_options import build_integration_query_options


class IntegrationCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def get_by_id(
        self,
        integration_id: str | UUID,
        fields: FieldSpec | None = None,
    ) -> Integration | None:
        if not is_valid_uuid(integration_id):
            raise ValueError(f"Invalid UUID: {integration_id}")

        statement = select(Integration).where(Integration.id == integration_id)
        statement = statement.options(*build_integration_query_options(fields))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
        restrict_ids: set[str] | None = None,
    ) -> list[Integration]:
        statement = select(Integration)
        statement = evaluate_sqlalchemy_filters(Integration, statement, filter)
        statement = restrict_ids_to(Integration, statement, restrict_ids)
        statement = evaluate_sqlalchemy_sorting(Integration, statement, sort)
        statement = evaluate_sqlalchemy_pagination(statement, range)

        statement = statement.options(*build_integration_query_options(fields))
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def count(self, filter: dict[str, Any] | None = None, restrict_ids: set[str] | None = None) -> int:
        statement = select(func.count()).select_from(Integration)
        statement = evaluate_sqlalchemy_filters(Integration, statement, filter)
        statement = restrict_ids_to(Integration, statement, restrict_ids)

        result = await self.session.execute(statement)
        return result.scalar_one() or 0

    async def create(self, body: dict[str, Any]) -> Integration:
        db_integration = Integration(**body)
        self.session.add(db_integration)
        await self.session.flush()
        return db_integration

    async def update(self, existing_integration: Integration, body: dict[str, Any]) -> Integration:
        for key, value in body.items():
            setattr(existing_integration, key, value)

        return existing_integration

    async def delete(self, integration: Integration) -> None:
        await self.session.delete(integration)

    async def get_dependencies(self, existing_integration: Integration) -> list[Any]:
        resource_statement = select(
            Resource.id.label("id"), Resource.name.label("name"), literal("resource").label("type")
        ).where(Resource.integration_ids.any(Integration.id == existing_integration.id))
        source_code_statement = select(
            SourceCode.id.label("id"),
            SourceCode.source_code_url.label("name"),
            literal("source_code").label("type"),
        ).where(SourceCode.integration_id == existing_integration.id)
        storage_statement = select(
            Storage.id.label("id"),
            Storage.name.label("name"),
            literal("storage").label("type"),
        ).where(Storage.integration_id == existing_integration.id)
        executor_statement = select(
            Executor.id.label("id"),
            Executor.name.label("name"),
            literal("executor").label("type"),
        ).where(Executor.integration_ids.any(Integration.id == existing_integration.id))

        # container registries (e.g. ECR) that authenticate through this integration
        linked_integration_statement = select(
            Integration.id.label("id"),
            Integration.name.label("name"),
            literal("integration").label("type"),
        ).where(Integration.configuration["aws_integration_id"].as_string() == str(existing_integration.id))

        combined_statement = union_all(
            resource_statement,
            source_code_statement,
            storage_statement,
            executor_statement,
            linked_integration_statement,
        )
        result = await self.session.execute(combined_statement)
        return list(result.fetchall())

    async def is_cost_source(self, integration_id: UUID) -> bool:
        """The integration's costs are synced (FinOps); its synced costs go with it when it is deleted."""
        # by table name, so integrations don't import the FinOps models
        cost_sources = table("finops_cost_sources", column("integration_id"))
        statement = select(exists().where(cost_sources.c.integration_id == integration_id))
        return bool(await self.session.scalar(statement))

    async def refresh(self, integration: Integration) -> None:
        await self.session.refresh(integration)
