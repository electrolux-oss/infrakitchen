import asyncio
import logging
import uuid
from collections import defaultdict
from typing import Any, Literal, cast

from sqlalchemy import select

from core.database import SessionLocal
from core.feature_flags.model import FeatureFlag

from .crud import ObservedGraphCRUD, ObservedMatchRow
from .extractors.base import ObservedGraphExtractor
from .extractors.opentofu import OpenTofuExtractor
from .model import ObservedUnitObject
from .schema import (
    ObservedConflictsResponse,
    ObservedDualOwnershipResponse,
    ObservedEdgeEvidence,
    ObservedLandscapeEdgeResponse,
    ObservedLandscapeExecutorResponse,
    ObservedLandscapeResponse,
    ObservedLandscapeUnitStatResponse,
    ObservedSharedStateResponse,
    ObservedUnitEdge,
    ObservedUnitGraphResponse,
    ObservedUnitObjectResponse,
    ObservedUnitRef,
    ObservedUnitSnapshotResponse,
    UnitKind,
)

logger = logging.getLogger(__name__)

OBSERVED_GRAPH_CAPTURE_TIMEOUT_SECONDS = 30


async def is_observed_graph_enabled() -> bool:
    """Check the persisted `observed_graph` feature flag directly so standalone workers see toggles immediately."""
    try:
        async with SessionLocal() as session:
            enabled = await session.scalar(
                select(FeatureFlag.enabled).where(FeatureFlag.config_name == "observed_graph")
            )
            return bool(enabled)
    except Exception as exc:
        logger.warning("Failed to read observed_graph feature flag: %s", exc)
        return False


def _group_dual_ownership(
    rows: list[ObservedUnitObject],
    names: dict[tuple[str, uuid.UUID], str],
) -> list[ObservedDualOwnershipResponse]:
    grouped: dict[str, dict[tuple[str, uuid.UUID], list[str]]] = defaultdict(lambda: defaultdict(list))
    meta_by_hash: dict[str, tuple[str, str, str, int | None, str]] = {}
    for obj in rows:
        grouped[obj.identity_hash][(obj.unit_kind, obj.unit_id)].append(obj.address)
        meta_by_hash.setdefault(
            obj.identity_hash,
            (obj.identity_source, obj.provider, obj.object_type, obj.identity_schema_version, obj.identity_key),
        )

    result: list[ObservedDualOwnershipResponse] = []
    for ihash, owners_map in grouped.items():
        if len(owners_map) < 2:
            continue
        identity_source, provider, object_type, schema_ver, identity_key = meta_by_hash[ihash]
        owners = [
            ObservedUnitRef(
                unit_kind=cast(UnitKind, kind),
                unit_id=uid,
                name=names.get((kind, uid)),
                addresses=sorted(set(addrs)),
            )
            for (kind, uid), addrs in sorted(owners_map.items(), key=lambda kv: (kv[0][0], str(kv[0][1])))
        ]
        result.append(
            ObservedDualOwnershipResponse(
                identity_source=identity_source,
                provider=provider,
                object_type=object_type,
                identity_schema_version=schema_ver,
                identity_key=identity_key,
                owners=owners,
            )
        )
    return result


def _group_edges(
    matches: list[ObservedMatchRow],
    names: dict[tuple[str, uuid.UUID], str],
) -> list[ObservedUnitEdge]:
    grouped: dict[tuple[str, uuid.UUID, str, uuid.UUID], list[ObservedEdgeEvidence]] = defaultdict(list)
    kinds_by_pair: dict[tuple[str, uuid.UUID, str, uuid.UUID], set[str]] = defaultdict(set)
    seen_ev: dict[tuple[str, uuid.UUID, str, uuid.UUID], set[tuple[str, str, str, str]]] = defaultdict(set)

    for m in matches:
        key = (m.src_unit_kind, m.src_unit_id, m.dst_unit_kind, m.dst_unit_id)
        ek: Literal["data_to_managed", "ref_to_managed"] = (
            "data_to_managed" if m.src_mode == "data" else "ref_to_managed"
        )
        kinds_by_pair[key].add(ek)
        dedup = (ek, m.src_address, m.dst_address, m.src_identity_key)
        if dedup in seen_ev[key]:
            continue
        seen_ev[key].add(dedup)
        if len(grouped[key]) < 15:
            grouped[key].append(
                ObservedEdgeEvidence(
                    edge_kind=ek,
                    identity_source=m.src_identity_source,
                    provider=m.dst_provider,
                    object_type=m.dst_object_type,
                    identity_key=m.src_identity_key,
                    src_address=m.src_address,
                    dst_address=m.dst_address,
                )
            )

    def _combined_kind(ks: set[str]) -> str:
        if ks == {"data_to_managed", "ref_to_managed"}:
            return "data_and_ref"
        return next(iter(ks))

    return [
        ObservedUnitEdge(
            src_unit_kind=cast(UnitKind, sk),
            src_unit_id=sid,
            src_name=names.get((sk, sid)),
            dst_unit_kind=cast(UnitKind, dk),
            dst_unit_id=did,
            dst_name=names.get((dk, did)),
            edge_kind=_combined_kind(kinds_by_pair[(sk, sid, dk, did)]),
            evidence=evs,
        )
        for (sk, sid, dk, did), evs in sorted(
            grouped.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), kv[0][2], str(kv[0][3]))
        )
    ]


class ObservedGraphService:
    """IaC-agnostic service for capturing and querying the Observed Infrastructure Graph."""

    def __init__(
        self,
        crud: ObservedGraphCRUD,
        extractors: dict[str, ObservedGraphExtractor] | None = None,
    ):
        self.crud = crud
        self.extractors: dict[str, ObservedGraphExtractor] = extractors or {"opentofu": OpenTofuExtractor()}

    async def capture_snapshot(
        self,
        unit_kind: UnitKind,
        unit_id: uuid.UUID,
        iac_tool: str,
        raw_state: dict[str, Any],
    ) -> ObservedUnitSnapshotResponse | None:
        extractor = self.extractors.get(iac_tool)
        if extractor is None:
            logger.debug("No observed_graph extractor registered for iac_tool=%s", iac_tool)
            return None
        extracted = await asyncio.to_thread(extractor.extract, raw_state)
        snapshot = await self.crud.upsert_snapshot(unit_kind, unit_id, extracted)
        return ObservedUnitSnapshotResponse.model_validate(snapshot)

    async def clear_unit(self, unit_kind: UnitKind, unit_id: uuid.UUID) -> None:
        await self.crud.delete_unit(unit_kind, unit_id)

    async def get_unit_graph(
        self,
        unit_kind: UnitKind,
        unit_id: uuid.UUID,
        allowed_resource_ids: set[uuid.UUID] | None = None,
        allowed_executor_ids: set[uuid.UUID] | None = None,
    ) -> ObservedUnitGraphResponse:
        snapshot = await self.crud.get_snapshot(unit_kind, unit_id)
        objects = await self.crud.get_unit_objects(unit_kind, unit_id)
        outbound_pairs = await self.crud.find_outbound_matches(
            unit_kind, unit_id, allowed_resource_ids, allowed_executor_ids
        )
        inbound_pairs = await self.crud.find_inbound_matches(
            unit_kind, unit_id, allowed_resource_ids, allowed_executor_ids
        )
        dual_rows = await self.crud.find_unit_dual_ownership(
            unit_kind, unit_id, allowed_resource_ids, allowed_executor_ids
        )
        peer_keys, peers_has_more = (
            await self.crud.find_structural_peers(
                unit_kind, unit_id, snapshot.compiled_dag_hash, allowed_resource_ids, allowed_executor_ids
            )
            if snapshot is not None
            else ([], False)
        )

        unit_keys: set[tuple[str, uuid.UUID]] = (
            {(unit_kind, unit_id)}
            | {(r.unit_kind, r.unit_id) for r in dual_rows}
            | set(peer_keys)
            | {(m.dst_unit_kind, m.dst_unit_id) for m in outbound_pairs}
            | {(m.src_unit_kind, m.src_unit_id) for m in inbound_pairs}
        )
        names = await self.crud.resolve_unit_names(unit_keys)

        owned = [ObservedUnitObjectResponse.model_validate(o) for o in objects if o.mode == "managed"]
        reads = [ObservedUnitObjectResponse.model_validate(o) for o in objects if o.mode == "data"]

        return ObservedUnitGraphResponse(
            unit_kind=unit_kind,
            unit_id=unit_id,
            snapshot=ObservedUnitSnapshotResponse.model_validate(snapshot) if snapshot else None,
            owned_objects=owned,
            read_objects=reads,
            outbound_edges=_group_edges(outbound_pairs, names),
            inbound_edges=_group_edges(inbound_pairs, names),
            dual_ownership=_group_dual_ownership(dual_rows, names),
            structural_peers=[
                ObservedUnitRef(unit_kind=cast(UnitKind, k), unit_id=uid, name=names.get((k, uid)))
                for k, uid in peer_keys
            ],
            structural_peers_has_more=peers_has_more,
        )

    async def get_conflicts(
        self,
        allowed_resource_ids: set[uuid.UUID] | None = None,
        allowed_executor_ids: set[uuid.UUID] | None = None,
        dual_limit: int = 100,
        dual_offset: int = 0,
        shared_limit: int = 100,
        shared_offset: int = 0,
    ) -> ObservedConflictsResponse:
        dual_rows, dual_has_more = await self.crud.find_dual_ownership(
            allowed_resource_ids, allowed_executor_ids, limit=dual_limit, offset=dual_offset
        )
        shared_raw, shared_has_more = await self.crud.find_shared_states(
            allowed_resource_ids, allowed_executor_ids, limit=shared_limit, offset=shared_offset
        )

        unit_keys: set[tuple[str, uuid.UUID]] = {(r.unit_kind, r.unit_id) for r in dual_rows}
        names = await self.crud.resolve_unit_names(unit_keys)

        return ObservedConflictsResponse(
            dual_ownership=_group_dual_ownership(dual_rows, names),
            dual_ownership_has_more=dual_has_more,
            shared_states=[
                ObservedSharedStateResponse(
                    storage_id=item["storage_id"],
                    storage_path=item["storage_path"],
                    units=[
                        ObservedUnitRef(unit_kind=u["unit_kind"], unit_id=u["unit_id"], name=u["name"])
                        for u in item["units"]
                    ],
                )
                for item in shared_raw
            ],
            shared_states_has_more=shared_has_more,
        )

    async def get_landscape(
        self,
        resource_ids: list[uuid.UUID],
        allowed_resource_ids: set[uuid.UUID] | None = None,
        allowed_executor_ids: set[uuid.UUID] | None = None,
    ) -> ObservedLandscapeResponse:
        scoped_resources = set(resource_ids)
        if allowed_resource_ids is not None:
            scoped_resources &= allowed_resource_ids
        if not scoped_resources:
            return ObservedLandscapeResponse()

        raw_edges = await self.crud.find_landscape_edges(scoped_resources, allowed_resource_ids, allowed_executor_ids)
        pair_kinds: dict[tuple[str, uuid.UUID, str, uuid.UUID], set[str]] = defaultdict(set)
        pair_counts: dict[tuple[str, uuid.UUID, str, uuid.UUID], int] = defaultdict(int)
        included_executors: set[uuid.UUID] = set()
        included_resources: set[uuid.UUID] = set(scoped_resources)

        for sk, sid, dk, did, ek, cnt in raw_edges:
            key = (sk, sid, dk, did)
            pair_kinds[key].add(ek)
            pair_counts[key] += cnt
            if sk == "executor":
                included_executors.add(sid)
            else:
                included_resources.add(sid)
            if dk == "executor":
                included_executors.add(did)
            else:
                included_resources.add(did)

        unit_keys: set[tuple[str, uuid.UUID]] = {("resource", r) for r in included_resources} | {
            ("executor", e) for e in included_executors
        }
        dual_pairs = await self.crud.find_landscape_dual_pairs(unit_keys, allowed_resource_ids, allowed_executor_ids)
        conflict_units: set[tuple[str, uuid.UUID]] = set()
        edges_out: list[ObservedLandscapeEdgeResponse] = []

        for (sk, sid, dk, did), ks in sorted(
            pair_kinds.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), kv[0][2], str(kv[0][3]))
        ):
            ek_combined = cast(
                Literal["data_to_managed", "ref_to_managed", "data_and_ref", "dual_ownership"],
                "data_and_ref" if len(ks) > 1 else next(iter(ks)),
            )
            edges_out.append(
                ObservedLandscapeEdgeResponse(
                    src_unit_kind=cast(UnitKind, sk),
                    src_unit_id=sid,
                    dst_unit_kind=cast(UnitKind, dk),
                    dst_unit_id=did,
                    edge_kind=ek_combined,
                    evidence_count=pair_counts[(sk, sid, dk, did)],
                )
            )

        for sk, sid, dk, did, cnt in dual_pairs:
            conflict_units.add((sk, sid))
            conflict_units.add((dk, did))
            if sk == "resource":
                included_resources.add(sid)
            elif sk == "executor":
                included_executors.add(sid)
            if dk == "resource":
                included_resources.add(did)
            elif dk == "executor":
                included_executors.add(did)
            edges_out.append(
                ObservedLandscapeEdgeResponse(
                    src_unit_kind=cast(UnitKind, sk),
                    src_unit_id=sid,
                    dst_unit_kind=cast(UnitKind, dk),
                    dst_unit_id=did,
                    edge_kind="dual_ownership",
                    evidence_count=cnt,
                )
            )

        exec_meta = await self.crud.get_executors_metadata(included_executors)
        snaps = await self.crud.get_unit_snapshots_bulk(included_resources, included_executors)

        return ObservedLandscapeResponse(
            edges=edges_out,
            executors=[ObservedLandscapeExecutorResponse(**m) for m in exec_meta],
            unit_stats=[
                ObservedLandscapeUnitStatResponse(
                    unit_kind=cast(UnitKind, s.unit_kind),
                    unit_id=s.unit_id,
                    managed_count=s.managed_count,
                    identified_count=s.identified_count,
                    unidentified_count=s.unidentified_count,
                    has_conflict=(s.unit_kind, s.unit_id) in conflict_units,
                )
                for s in snaps
            ],
        )


async def capture_unit_snapshot_isolated(
    unit_kind: UnitKind,
    unit_id: uuid.UUID,
    iac_tool: str,
    raw_state: dict[str, Any],
) -> None:
    """Capture a snapshot in an isolated DB session so errors can never poison a parent worker task's transaction."""
    try:
        async with SessionLocal() as session:
            service = ObservedGraphService(crud=ObservedGraphCRUD(session=session))
            await service.capture_snapshot(unit_kind, unit_id, iac_tool, raw_state)
            await session.commit()
    except Exception as exc:
        logger.warning(
            "Observed graph capture failed for %s %s: %s",
            unit_kind,
            unit_id,
            exc,
        )
