from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import (
    FieldSpec,
    evaluate_sqlalchemy_filters,
    evaluate_sqlalchemy_pagination,
    evaluate_sqlalchemy_sorting,
)
from core.utils.model_tools import is_valid_uuid

from .model import Blueprint, BlueprintNode
from .query_options import build_blueprint_query_options


class BlueprintCRUD:
    def __init__(self, session: AsyncSession):
        self.session: AsyncSession = session

    async def get_by_id(
        self,
        blueprint_id: str | UUID,
        fields: FieldSpec | None = None,
    ) -> Blueprint | None:
        if not is_valid_uuid(blueprint_id):
            raise ValueError(f"Invalid UUID: {blueprint_id}")

        statement = select(Blueprint).where(Blueprint.id == blueprint_id)
        statement = statement.options(*build_blueprint_query_options(fields))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
    ) -> list[Blueprint]:
        statement = select(Blueprint)
        statement = evaluate_sqlalchemy_filters(Blueprint, statement, filter)
        statement = evaluate_sqlalchemy_sorting(Blueprint, statement, sort)
        statement = evaluate_sqlalchemy_pagination(statement, range)
        statement = statement.options(*build_blueprint_query_options(fields))
        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        statement = select(func.count()).select_from(Blueprint)
        statement = evaluate_sqlalchemy_filters(Blueprint, statement, filter)
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def create(self, data: dict[str, Any]) -> Blueprint:
        _ = data.pop("template_ids", None)
        nodes = data.pop("nodes", None) or []
        external_template_ids = data.pop("external_template_ids", [])
        blueprint = Blueprint(**data)
        self.session.add(blueprint)
        await self.session.flush()

        await self._insert_nodes(blueprint.id, nodes, external_template_ids)
        await self.session.flush()
        # Re-fetch with selectinload so the node relationships are populated
        result = await self.get_by_id(blueprint.id)
        if result is None:
            raise ValueError("Failed to create blueprint")
        return result

    async def _insert_nodes(
        self, blueprint_id: UUID, nodes: list[dict[str, Any]], external_template_ids: list[UUID]
    ) -> None:
        """Insert the nodes in order, then the external templates, each its own node."""
        rows = [
            {
                "blueprint_id": blueprint_id,
                "node_id": node["node_id"],
                "template_id": node["template_id"],
                "label": node.get("label"),
                "position": position,
                "is_external": False,
            }
            for position, node in enumerate(nodes)
        ] + [
            {
                "blueprint_id": blueprint_id,
                "node_id": template_id,
                "template_id": template_id,
                "label": None,
                "position": position,
                "is_external": True,
            }
            for position, template_id in enumerate(external_template_ids)
        ]
        if rows:
            await self.session.execute(insert(BlueprintNode), rows)

    async def update(self, blueprint_id: str | UUID, data: dict[str, Any]) -> Blueprint | None:
        """``nodes`` and ``external_template_ids`` replace the node rows, so they are given together."""
        blueprint = await self.get_by_id(blueprint_id)
        if blueprint is None:
            return None

        _ = data.pop("template_ids", None)
        nodes = data.pop("nodes", None)
        external_template_ids = data.pop("external_template_ids", None)
        if (nodes is None) != (external_template_ids is None):
            raise ValueError("Blueprint nodes and external template ids must be updated together")
        for key, value in data.items():
            if hasattr(blueprint, key):
                setattr(blueprint, key, value)

        if nodes is not None and external_template_ids is not None:
            await self.session.execute(delete(BlueprintNode).where(BlueprintNode.blueprint_id == blueprint.id))
            await self._insert_nodes(blueprint.id, nodes, external_template_ids)
            # The loaded collections still hold the deleted rows; load them again below
            self.session.expire(blueprint, ["nodes", "external_nodes"])

        await self.session.flush()
        return await self.get_by_id(blueprint_id)

    async def delete(self, blueprint_id: str | UUID) -> None:
        blueprint = await self.get_by_id(blueprint_id)
        if blueprint:
            await self.session.delete(blueprint)
            await self.session.flush()
