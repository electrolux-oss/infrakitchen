import uuid
from datetime import UTC, datetime
from typing import Any, NamedTuple

from sqlalchemy import and_, delete, distinct, func, literal, or_, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from application.executors.model import Executor
from application.resources.model import Resource
from application.storages.functions import tf_workspace_name
from application.storages.model import Storage
from core.constants.model import ModelState

from .extractors.base import ExtractedUnitSnapshot
from .model import ObservedUnitObject, ObservedUnitSnapshot


class ObservedMatchRow(NamedTuple):
    src_unit_kind: str
    src_unit_id: uuid.UUID
    src_mode: str
    src_address: str
    src_identity_source: str
    src_identity_key: str
    dst_unit_kind: str
    dst_unit_id: uuid.UUID
    dst_provider: str
    dst_object_type: str
    dst_address: str


def _entity_access_clause(
    kind_col,
    id_col,
    allowed_resource_ids: set[uuid.UUID] | None,
    allowed_executor_ids: set[uuid.UUID] | None,
):
    parts = []
    if allowed_resource_ids is None:
        parts.append(kind_col == "resource")
    elif allowed_resource_ids:
        parts.append(and_(kind_col == "resource", id_col.in_(allowed_resource_ids)))

    if allowed_executor_ids is None:
        parts.append(kind_col == "executor")
    elif allowed_executor_ids:
        parts.append(and_(kind_col == "executor", id_col.in_(allowed_executor_ids)))

    if not parts:
        return literal(False)
    return or_(*parts)


class ObservedGraphCRUD:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _lock_unit(self, unit_kind: str, unit_id: uuid.UUID) -> None:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"observed_graph:{unit_kind}:{unit_id}"},
        )

    async def upsert_snapshot(
        self,
        unit_kind: str,
        unit_id: uuid.UUID,
        extracted: ExtractedUnitSnapshot,
    ) -> ObservedUnitSnapshot:
        """Atomically replace a unit's observed snapshot and objects, rejecting stale state serials."""
        await self._lock_unit(unit_kind, unit_id)

        now = datetime.now(UTC)
        existing = (
            await self.session.execute(
                select(ObservedUnitSnapshot).where(
                    ObservedUnitSnapshot.unit_kind == unit_kind,
                    ObservedUnitSnapshot.unit_id == unit_id,
                )
            )
        ).scalar_one_or_none()

        if (
            existing is not None
            and existing.state_lineage is not None
            and extracted.state_lineage == existing.state_lineage
            and existing.state_serial is not None
            and extracted.state_serial is not None
            and extracted.state_serial < existing.state_serial
        ):
            return existing

        if existing is None:
            snapshot = ObservedUnitSnapshot(
                unit_kind=unit_kind,
                unit_id=unit_id,
                iac_tool=extracted.iac_tool,
                iac_version=extracted.iac_version,
                state_lineage=extracted.state_lineage,
                state_serial=extracted.state_serial,
                compiled_dag_hash=extracted.compiled_dag_hash,
                block_count=extracted.block_count,
                edge_count=extracted.edge_count,
                managed_count=extracted.managed_count,
                identified_count=extracted.identified_count,
                unidentified_count=extracted.unidentified_count,
                data_count=extracted.data_count,
                internal_edges=[list(e) for e in extracted.internal_edges],
                captured_at=now,
            )
            self.session.add(snapshot)
        else:
            existing.iac_tool = extracted.iac_tool
            existing.iac_version = extracted.iac_version
            existing.state_lineage = extracted.state_lineage
            existing.state_serial = extracted.state_serial
            existing.compiled_dag_hash = extracted.compiled_dag_hash
            existing.block_count = extracted.block_count
            existing.edge_count = extracted.edge_count
            existing.managed_count = extracted.managed_count
            existing.identified_count = extracted.identified_count
            existing.unidentified_count = extracted.unidentified_count
            existing.data_count = extracted.data_count
            existing.internal_edges = [list(e) for e in extracted.internal_edges]
            existing.captured_at = now
            snapshot = existing

        await self.session.execute(
            delete(ObservedUnitObject).where(
                ObservedUnitObject.unit_kind == unit_kind,
                ObservedUnitObject.unit_id == unit_id,
            )
        )

        if extracted.objects:
            self.session.add_all(
                [
                    ObservedUnitObject(
                        unit_kind=unit_kind,
                        unit_id=unit_id,
                        mode=obj.mode,
                        address=obj.address,
                        provider=obj.provider,
                        object_type=obj.object_type,
                        identity_source=obj.identity_source,
                        identity_schema_version=obj.identity_schema_version,
                        identity_key=obj.identity_key,
                        identity_hash=obj.identity_hash,
                        ref_key_hash=obj.ref_key_hash,
                    )
                    for obj in extracted.objects
                ]
            )

        await self.session.flush()
        return snapshot

    async def delete_unit(self, unit_kind: str, unit_id: uuid.UUID) -> None:
        await self._lock_unit(unit_kind, unit_id)
        await self.session.execute(
            delete(ObservedUnitObject).where(
                ObservedUnitObject.unit_kind == unit_kind,
                ObservedUnitObject.unit_id == unit_id,
            )
        )
        await self.session.execute(
            delete(ObservedUnitSnapshot).where(
                ObservedUnitSnapshot.unit_kind == unit_kind,
                ObservedUnitSnapshot.unit_id == unit_id,
            )
        )

    async def get_snapshot(self, unit_kind: str, unit_id: uuid.UUID) -> ObservedUnitSnapshot | None:
        res = await self.session.execute(
            select(ObservedUnitSnapshot).where(
                ObservedUnitSnapshot.unit_kind == unit_kind,
                ObservedUnitSnapshot.unit_id == unit_id,
            )
        )
        return res.scalar_one_or_none()

    async def get_unit_objects(self, unit_kind: str, unit_id: uuid.UUID) -> list[ObservedUnitObject]:
        res = await self.session.execute(
            select(ObservedUnitObject)
            .where(
                ObservedUnitObject.unit_kind == unit_kind,
                ObservedUnitObject.unit_id == unit_id,
            )
            .order_by(ObservedUnitObject.mode, ObservedUnitObject.address, ObservedUnitObject.identity_source)
        )
        return list(res.scalars().all())

    async def _run_bounded_match_query(
        self,
        stmt: Any,
        partition_cols: tuple[Any, ...],
        order_cols: tuple[Any, ...],
        max_per_pair: int,
    ) -> list[ObservedMatchRow]:
        dedup = stmt.distinct().subquery()
        ranked = select(
            dedup,
            func.row_number()
            .over(
                partition_by=[getattr(dedup.c, col) for col in partition_cols],
                order_by=[getattr(dedup.c, col) for col in order_cols],
            )
            .label("rn"),
        ).subquery()
        final_stmt = (
            select(
                ranked.c.src_unit_kind,
                ranked.c.src_unit_id,
                ranked.c.src_mode,
                ranked.c.src_address,
                ranked.c.src_identity_source,
                ranked.c.src_identity_key,
                ranked.c.dst_unit_kind,
                ranked.c.dst_unit_id,
                ranked.c.dst_provider,
                ranked.c.dst_object_type,
                ranked.c.dst_address,
            )
            .where(ranked.c.rn <= max_per_pair)
            .order_by(*[getattr(ranked.c, col) for col in (*partition_cols, *order_cols)])
        )
        return [ObservedMatchRow(*row) for row in (await self.session.execute(final_stmt)).all()]

    async def find_outbound_matches(
        self,
        unit_kind: str,
        unit_id: uuid.UUID,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
        max_evidence_per_pair: int = 15,
    ) -> list[ObservedMatchRow]:
        """Other visible units owning (`mode='managed'`) an object read (`mode='data'`) or directly
        referenced (`mode='ref'`) by this unit, deduplicated and bounded per target unit in SQL."""
        src = aliased(ObservedUnitObject)
        dst = aliased(ObservedUnitObject)
        dst_access = _entity_access_clause(dst.unit_kind, dst.unit_id, allowed_resource_ids, allowed_executor_ids)

        cols = (
            src.unit_kind.label("src_unit_kind"),
            src.unit_id.label("src_unit_id"),
            src.mode.label("src_mode"),
            src.address.label("src_address"),
            src.identity_source.label("src_identity_source"),
            src.identity_key.label("src_identity_key"),
            dst.unit_kind.label("dst_unit_kind"),
            dst.unit_id.label("dst_unit_id"),
            dst.provider.label("dst_provider"),
            dst.object_type.label("dst_object_type"),
            dst.address.label("dst_address"),
        )
        data_stmt = (
            select(*cols)
            .join(
                dst,
                (dst.identity_hash == src.identity_hash)
                & (dst.mode == "managed")
                & ~((dst.unit_kind == unit_kind) & (dst.unit_id == unit_id)),
            )
            .where(src.unit_kind == unit_kind, src.unit_id == unit_id, src.mode == "data", dst_access)
        )
        ref_stmt = (
            select(*cols)
            .join(
                dst,
                (dst.ref_key_hash == src.ref_key_hash)
                & (dst.mode == "managed")
                & ~((dst.unit_kind == unit_kind) & (dst.unit_id == unit_id)),
            )
            .where(
                src.unit_kind == unit_kind,
                src.unit_id == unit_id,
                src.mode == "ref",
                src.ref_key_hash.is_not(None),
                dst_access,
            )
        )
        data_rows = await self._run_bounded_match_query(
            data_stmt,
            ("dst_unit_kind", "dst_unit_id"),
            ("src_address", "dst_address", "src_identity_key"),
            max_evidence_per_pair,
        )
        ref_rows = await self._run_bounded_match_query(
            ref_stmt,
            ("dst_unit_kind", "dst_unit_id"),
            ("src_address", "dst_address", "src_identity_key"),
            max_evidence_per_pair,
        )
        return data_rows + ref_rows

    async def find_inbound_matches(
        self,
        unit_kind: str,
        unit_id: uuid.UUID,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
        max_evidence_per_pair: int = 15,
    ) -> list[ObservedMatchRow]:
        """Other visible units reading (`mode='data'`) or directly referencing (`mode='ref'`) an
        object owned (`mode='managed'`) by this unit, deduplicated and bounded per source unit in SQL."""
        src = aliased(ObservedUnitObject)
        dst = aliased(ObservedUnitObject)
        src_access = _entity_access_clause(src.unit_kind, src.unit_id, allowed_resource_ids, allowed_executor_ids)

        cols = (
            src.unit_kind.label("src_unit_kind"),
            src.unit_id.label("src_unit_id"),
            src.mode.label("src_mode"),
            src.address.label("src_address"),
            src.identity_source.label("src_identity_source"),
            src.identity_key.label("src_identity_key"),
            dst.unit_kind.label("dst_unit_kind"),
            dst.unit_id.label("dst_unit_id"),
            dst.provider.label("dst_provider"),
            dst.object_type.label("dst_object_type"),
            dst.address.label("dst_address"),
        )
        data_stmt = (
            select(*cols)
            .join(
                src,
                (src.identity_hash == dst.identity_hash)
                & (src.mode == "data")
                & ~((src.unit_kind == unit_kind) & (src.unit_id == unit_id)),
            )
            .where(dst.unit_kind == unit_kind, dst.unit_id == unit_id, dst.mode == "managed", src_access)
        )
        ref_stmt = (
            select(*cols)
            .join(
                src,
                (src.ref_key_hash == dst.ref_key_hash)
                & (src.mode == "ref")
                & ~((src.unit_kind == unit_kind) & (src.unit_id == unit_id)),
            )
            .where(
                dst.unit_kind == unit_kind,
                dst.unit_id == unit_id,
                dst.mode == "managed",
                dst.ref_key_hash.is_not(None),
                src_access,
            )
        )
        data_rows = await self._run_bounded_match_query(
            data_stmt,
            ("src_unit_kind", "src_unit_id"),
            ("src_address", "dst_address", "src_identity_key"),
            max_evidence_per_pair,
        )
        ref_rows = await self._run_bounded_match_query(
            ref_stmt,
            ("src_unit_kind", "src_unit_id"),
            ("src_address", "dst_address", "src_identity_key"),
            max_evidence_per_pair,
        )
        return data_rows + ref_rows

    async def find_unit_dual_ownership(
        self,
        unit_kind: str,
        unit_id: uuid.UUID,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
    ) -> list[ObservedUnitObject]:
        access_filter = _entity_access_clause(
            ObservedUnitObject.unit_kind,
            ObservedUnitObject.unit_id,
            allowed_resource_ids,
            allowed_executor_ids,
        )
        own_hashes = (
            select(ObservedUnitObject.identity_hash)
            .where(
                ObservedUnitObject.unit_kind == unit_kind,
                ObservedUnitObject.unit_id == unit_id,
                ObservedUnitObject.mode == "managed",
            )
            .distinct()
            .subquery()
        )
        conflicted_hashes = (
            select(ObservedUnitObject.identity_hash)
            .join(own_hashes, ObservedUnitObject.identity_hash == own_hashes.c.identity_hash)
            .where(ObservedUnitObject.mode == "managed", access_filter)
            .group_by(ObservedUnitObject.identity_hash)
            .having(func.count(distinct(tuple_(ObservedUnitObject.unit_kind, ObservedUnitObject.unit_id))) > 1)
            .subquery()
        )
        stmt = (
            select(ObservedUnitObject)
            .join(conflicted_hashes, ObservedUnitObject.identity_hash == conflicted_hashes.c.identity_hash)
            .where(ObservedUnitObject.mode == "managed", access_filter)
            .order_by(
                ObservedUnitObject.identity_hash,
                ObservedUnitObject.unit_kind,
                ObservedUnitObject.unit_id,
                ObservedUnitObject.address,
            )
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def find_structural_peers(
        self,
        unit_kind: str,
        unit_id: uuid.UUID,
        compiled_dag_hash: str,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
        limit: int = 50,
    ) -> tuple[list[tuple[str, uuid.UUID]], bool]:
        if not compiled_dag_hash or compiled_dag_hash == "EMPTY":
            return [], False
        access_filter = _entity_access_clause(
            ObservedUnitSnapshot.unit_kind,
            ObservedUnitSnapshot.unit_id,
            allowed_resource_ids,
            allowed_executor_ids,
        )
        stmt = (
            select(ObservedUnitSnapshot.unit_kind, ObservedUnitSnapshot.unit_id)
            .where(
                ObservedUnitSnapshot.compiled_dag_hash == compiled_dag_hash,
                ~((ObservedUnitSnapshot.unit_kind == unit_kind) & (ObservedUnitSnapshot.unit_id == unit_id)),
                access_filter,
            )
            .order_by(ObservedUnitSnapshot.unit_kind, ObservedUnitSnapshot.unit_id)
            .limit(limit + 1)
        )
        rows = [(row[0], row[1]) for row in (await self.session.execute(stmt)).all()]
        return rows[:limit], len(rows) > limit

    async def find_dual_ownership(
        self,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[ObservedUnitObject], bool]:
        access_filter = _entity_access_clause(
            ObservedUnitObject.unit_kind,
            ObservedUnitObject.unit_id,
            allowed_resource_ids,
            allowed_executor_ids,
        )
        dup_hashes_rows = (
            (
                await self.session.execute(
                    select(ObservedUnitObject.identity_hash)
                    .where(ObservedUnitObject.mode == "managed", access_filter)
                    .group_by(ObservedUnitObject.identity_hash)
                    .having(func.count(distinct(tuple_(ObservedUnitObject.unit_kind, ObservedUnitObject.unit_id))) > 1)
                    .order_by(ObservedUnitObject.identity_hash)
                    .limit(limit + 1)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )

        has_more = len(dup_hashes_rows) > limit
        page_hashes = list(dup_hashes_rows[:limit])
        if not page_hashes:
            return [], False

        stmt = (
            select(ObservedUnitObject)
            .where(
                ObservedUnitObject.mode == "managed",
                ObservedUnitObject.identity_hash.in_(page_hashes),
                access_filter,
            )
            .order_by(
                ObservedUnitObject.identity_hash,
                ObservedUnitObject.unit_kind,
                ObservedUnitObject.unit_id,
                ObservedUnitObject.address,
            )
        )
        return list((await self.session.execute(stmt)).scalars().all()), has_more

    async def find_shared_states(
        self,
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], bool]:
        res_where = [
            Resource.storage_id.is_not(None),
            Resource.storage_path.is_not(None),
            Resource.storage_path != "",
            Resource.state != ModelState.DESTROYED,
        ]
        if allowed_resource_ids is not None:
            res_where.append(Resource.id.in_(allowed_resource_ids) if allowed_resource_ids else literal(False))

        exec_where = [
            Executor.storage_id.is_not(None),
            Executor.storage_path.is_not(None),
            Executor.storage_path != "",
            Executor.state != ModelState.DESTROYED,
        ]
        if allowed_executor_ids is not None:
            exec_where.append(Executor.id.in_(allowed_executor_ids) if allowed_executor_ids else literal(False))

        res_part = (
            select(
                Resource.storage_id.label("storage_id"),
                Storage.storage_provider.label("storage_provider"),
                Resource.storage_path.label("storage_path"),
                literal("resource").label("unit_kind"),
                Resource.id.label("unit_id"),
                Resource.name.label("name"),
            )
            .join(Storage, Storage.id == Resource.storage_id)
            .where(*res_where)
        )

        exec_part = (
            select(
                Executor.storage_id.label("storage_id"),
                Storage.storage_provider.label("storage_provider"),
                Executor.storage_path.label("storage_path"),
                literal("executor").label("unit_kind"),
                Executor.id.label("unit_id"),
                Executor.name.label("name"),
            )
            .join(Storage, Storage.id == Executor.storage_id)
            .where(*exec_where)
        )

        all_units = res_part.union_all(exec_part).subquery()
        rows = (
            await self.session.execute(
                select(
                    all_units.c.storage_id,
                    all_units.c.storage_provider,
                    all_units.c.storage_path,
                    all_units.c.unit_kind,
                    all_units.c.unit_id,
                    all_units.c.name,
                ).order_by(
                    all_units.c.storage_id,
                    all_units.c.storage_path,
                    all_units.c.unit_kind,
                    all_units.c.unit_id,
                )
            )
        ).all()

        # Group by canonical backend state key (PostgreSQL backends key by normalized workspace name)
        grouped: dict[tuple[uuid.UUID, str], dict[str, Any]] = {}
        for storage_id, storage_provider, storage_path, unit_kind, unit_id, name in rows:
            canonical_key = tf_workspace_name(storage_path) if storage_provider == "postgresql" else storage_path
            bucket = grouped.setdefault(
                (storage_id, canonical_key),
                {"storage_id": storage_id, "storage_path": storage_path, "units": [], "_seen": set()},
            )
            unit_key = (unit_kind, unit_id)
            if unit_key not in bucket["_seen"]:
                bucket["_seen"].add(unit_key)
                bucket["units"].append({"unit_kind": unit_kind, "unit_id": unit_id, "name": name})

        conflicts = [
            {"storage_id": b["storage_id"], "storage_path": b["storage_path"], "units": b["units"]}
            for _, b in sorted(grouped.items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))
            if len(b["units"]) > 1
        ]
        page = conflicts[offset : offset + limit]
        has_more = len(conflicts) > offset + limit
        return page, has_more

    async def find_landscape_edges(
        self,
        resource_ids: set[uuid.UUID],
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
    ) -> list[tuple[str, uuid.UUID, str, uuid.UUID, str, int]]:
        """
        Return aggregated unit-level (src_kind, src_id, dst_kind, dst_id, mode, count)
        for all data_to_managed and ref_to_managed edges where at least one endpoint is
        in `resource_ids` and both endpoints are authorized.
        """
        if not resource_ids:
            return []
        src_obj = aliased(ObservedUnitObject)
        dst_obj = aliased(ObservedUnitObject)
        src_access = _entity_access_clause(
            src_obj.unit_kind, src_obj.unit_id, allowed_resource_ids, allowed_executor_ids
        )
        dst_access = _entity_access_clause(
            dst_obj.unit_kind, dst_obj.unit_id, allowed_resource_ids, allowed_executor_ids
        )
        touches_scope = or_(
            and_(src_obj.unit_kind == "resource", src_obj.unit_id.in_(resource_ids)),
            and_(dst_obj.unit_kind == "resource", dst_obj.unit_id.in_(resource_ids)),
        )
        not_self = ~((src_obj.unit_kind == dst_obj.unit_kind) & (src_obj.unit_id == dst_obj.unit_id))

        data_stmt = (
            select(
                src_obj.unit_kind,
                src_obj.unit_id,
                dst_obj.unit_kind,
                dst_obj.unit_id,
                literal("data_to_managed").label("edge_kind"),
                func.count(distinct(src_obj.identity_hash)).label("cnt"),
            )
            .join(dst_obj, src_obj.identity_hash == dst_obj.identity_hash)
            .where(
                src_obj.mode == "data",
                dst_obj.mode == "managed",
                not_self,
                touches_scope,
                src_access,
                dst_access,
            )
            .group_by(src_obj.unit_kind, src_obj.unit_id, dst_obj.unit_kind, dst_obj.unit_id)
        )
        ref_stmt = (
            select(
                src_obj.unit_kind,
                src_obj.unit_id,
                dst_obj.unit_kind,
                dst_obj.unit_id,
                literal("ref_to_managed").label("edge_kind"),
                func.count(distinct(src_obj.ref_key_hash)).label("cnt"),
            )
            .join(dst_obj, src_obj.ref_key_hash == dst_obj.ref_key_hash)
            .where(
                src_obj.mode == "ref",
                src_obj.ref_key_hash.is_not(None),
                dst_obj.mode == "managed",
                dst_obj.ref_key_hash.is_not(None),
                not_self,
                touches_scope,
                src_access,
                dst_access,
            )
            .group_by(src_obj.unit_kind, src_obj.unit_id, dst_obj.unit_kind, dst_obj.unit_id)
        )

        rows: list[tuple[str, uuid.UUID, str, uuid.UUID, str, int]] = []
        for stmt in (data_stmt, ref_stmt):
            for sk, sid, dk, did, ek, cnt in (await self.session.execute(stmt)).all():
                rows.append((sk, sid, dk, did, ek, int(cnt)))
        return rows

    async def find_landscape_dual_pairs(
        self,
        unit_keys: set[tuple[str, uuid.UUID]],
        allowed_resource_ids: set[uuid.UUID] | None,
        allowed_executor_ids: set[uuid.UUID] | None,
    ) -> list[tuple[str, uuid.UUID, str, uuid.UUID, int]]:
        """Return distinct dual-ownership unit pairs touching any unit in `unit_keys`."""
        if not unit_keys:
            return []
        a = aliased(ObservedUnitObject)
        b = aliased(ObservedUnitObject)
        a_access = _entity_access_clause(a.unit_kind, a.unit_id, allowed_resource_ids, allowed_executor_ids)
        b_access = _entity_access_clause(b.unit_kind, b.unit_id, allowed_resource_ids, allowed_executor_ids)

        res_ids = {uid for k, uid in unit_keys if k == "resource"}
        exec_ids = {uid for k, uid in unit_keys if k == "executor"}
        parts = []
        if res_ids:
            parts.append(and_(a.unit_kind == "resource", a.unit_id.in_(res_ids)))
            parts.append(and_(b.unit_kind == "resource", b.unit_id.in_(res_ids)))
        if exec_ids:
            parts.append(and_(a.unit_kind == "executor", a.unit_id.in_(exec_ids)))
            parts.append(and_(b.unit_kind == "executor", b.unit_id.in_(exec_ids)))
        if not parts:
            return []

        stmt = (
            select(
                a.unit_kind,
                a.unit_id,
                b.unit_kind,
                b.unit_id,
                func.count(distinct(a.identity_hash)).label("cnt"),
            )
            .join(b, a.identity_hash == b.identity_hash)
            .where(
                a.mode == "managed",
                b.mode == "managed",
                tuple_(a.unit_kind, a.unit_id) < tuple_(b.unit_kind, b.unit_id),
                or_(*parts),
                a_access,
                b_access,
            )
            .group_by(a.unit_kind, a.unit_id, b.unit_kind, b.unit_id)
        )
        return [(sk, sid, dk, did, int(cnt)) for sk, sid, dk, did, cnt in (await self.session.execute(stmt)).all()]

    async def get_executors_metadata(self, executor_ids: set[uuid.UUID]) -> list[dict[str, Any]]:
        if not executor_ids:
            return []
        from sqlalchemy.orm import selectinload

        stmt = (
            select(Executor)
            .options(selectinload(Executor.integration_ids))
            .where(Executor.id.in_(executor_ids))
            .order_by(Executor.name)
        )
        execs = (await self.session.execute(stmt)).scalars().all()
        return [
            {
                "id": ex.id,
                "name": ex.name,
                "state": ex.state.value if hasattr(ex.state, "value") else str(ex.state),
                "source_code_id": ex.source_code_id,
                "integration_ids": [i.id for i in (ex.integration_ids or [])],
            }
            for ex in execs
        ]

    async def get_unit_snapshots_bulk(
        self,
        resource_ids: set[uuid.UUID],
        executor_ids: set[uuid.UUID],
    ) -> list[ObservedUnitSnapshot]:
        parts = []
        if resource_ids:
            parts.append(
                and_(ObservedUnitSnapshot.unit_kind == "resource", ObservedUnitSnapshot.unit_id.in_(resource_ids))
            )
        if executor_ids:
            parts.append(
                and_(ObservedUnitSnapshot.unit_kind == "executor", ObservedUnitSnapshot.unit_id.in_(executor_ids))
            )
        if not parts:
            return []
        stmt = select(ObservedUnitSnapshot).where(or_(*parts))
        return list((await self.session.execute(stmt)).scalars().all())

    async def resolve_unit_names(self, units: set[tuple[str, uuid.UUID]]) -> dict[tuple[str, uuid.UUID], str]:
        names: dict[tuple[str, uuid.UUID], str] = {}
        res_ids = [uid for kind, uid in units if kind == "resource"]
        exec_ids = [uid for kind, uid in units if kind == "executor"]
        if res_ids:
            res_stmt = select(Resource.id, Resource.name).where(Resource.id.in_(res_ids))
            for uid, name in (await self.session.execute(res_stmt)).all():
                names[("resource", uid)] = name
        if exec_ids:
            exec_stmt = select(Executor.id, Executor.name).where(Executor.id.in_(exec_ids))
            for uid, name in (await self.session.execute(exec_stmt)).all():
                names[("executor", uid)] = name
        return names
