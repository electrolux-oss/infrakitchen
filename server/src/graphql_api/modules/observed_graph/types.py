# pyright: reportUninitializedInstanceVariable=false
import uuid
from datetime import datetime
from enum import StrEnum

import strawberry

from application.observed_graph.schema import (
    ObservedConflictsResponse,
    ObservedDualOwnershipResponse,
    ObservedEdgeEvidence,
    ObservedInternalEdge,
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
)


@strawberry.enum
class ObservedUnitKind(StrEnum):
    RESOURCE = "resource"
    EXECUTOR = "executor"


@strawberry.experimental.pydantic.type(model=ObservedInternalEdge)
class ObservedInternalEdgeType:
    src: str
    dst: str


@strawberry.experimental.pydantic.type(model=ObservedUnitSnapshotResponse)
class ObservedUnitSnapshotType:
    unit_kind: str
    unit_id: uuid.UUID
    iac_tool: str
    iac_version: str | None
    state_lineage: str | None
    state_serial: int | None
    compiled_dag_hash: str
    block_count: int
    edge_count: int
    managed_count: int
    identified_count: int
    unidentified_count: int
    data_count: int
    internal_edges: list[ObservedInternalEdgeType]
    captured_at: datetime


@strawberry.experimental.pydantic.type(model=ObservedUnitObjectResponse)
class ObservedUnitObjectType:
    mode: str
    address: str
    provider: str
    object_type: str
    identity_source: str
    identity_schema_version: int | None
    identity_key: str


@strawberry.experimental.pydantic.type(model=ObservedUnitRef)
class ObservedUnitRefType:
    unit_kind: str
    unit_id: uuid.UUID
    name: str | None
    addresses: list[str]


@strawberry.experimental.pydantic.type(model=ObservedEdgeEvidence)
class ObservedEdgeEvidenceType:
    edge_kind: str
    identity_source: str
    provider: str
    object_type: str
    identity_key: str
    src_address: str
    dst_address: str


@strawberry.experimental.pydantic.type(model=ObservedUnitEdge)
class ObservedUnitEdgeType:
    src_unit_kind: str
    src_unit_id: uuid.UUID
    src_name: str | None
    dst_unit_kind: str
    dst_unit_id: uuid.UUID
    dst_name: str | None
    edge_kind: str
    evidence: list[ObservedEdgeEvidenceType]


@strawberry.experimental.pydantic.type(model=ObservedDualOwnershipResponse)
class ObservedDualOwnershipType:
    identity_source: str
    provider: str
    object_type: str
    identity_schema_version: int | None
    identity_key: str
    owners: list[ObservedUnitRefType]


@strawberry.experimental.pydantic.type(model=ObservedSharedStateResponse)
class ObservedSharedStateType:
    storage_id: uuid.UUID
    storage_path: str
    units: list[ObservedUnitRefType]


@strawberry.experimental.pydantic.type(model=ObservedUnitGraphResponse)
class ObservedUnitGraphType:
    unit_kind: str
    unit_id: uuid.UUID
    snapshot: ObservedUnitSnapshotType | None
    owned_objects: list[ObservedUnitObjectType]
    read_objects: list[ObservedUnitObjectType]
    outbound_edges: list[ObservedUnitEdgeType]
    inbound_edges: list[ObservedUnitEdgeType]
    dual_ownership: list[ObservedDualOwnershipType]
    structural_peers: list[ObservedUnitRefType]
    structural_peers_has_more: bool


@strawberry.experimental.pydantic.type(model=ObservedConflictsResponse)
class ObservedConflictsType:
    dual_ownership: list[ObservedDualOwnershipType]
    dual_ownership_has_more: bool
    shared_states: list[ObservedSharedStateType]
    shared_states_has_more: bool


@strawberry.experimental.pydantic.type(model=ObservedLandscapeEdgeResponse)
class ObservedLandscapeEdgeType:
    src_unit_kind: str
    src_unit_id: uuid.UUID
    dst_unit_kind: str
    dst_unit_id: uuid.UUID
    edge_kind: str
    evidence_count: int


@strawberry.experimental.pydantic.type(model=ObservedLandscapeExecutorResponse)
class ObservedLandscapeExecutorType:
    id: uuid.UUID
    name: str
    state: str
    source_code_id: uuid.UUID | None
    integration_ids: list[uuid.UUID]


@strawberry.experimental.pydantic.type(model=ObservedLandscapeUnitStatResponse)
class ObservedLandscapeUnitStatType:
    unit_kind: str
    unit_id: uuid.UUID
    managed_count: int
    identified_count: int
    unidentified_count: int
    has_conflict: bool


@strawberry.experimental.pydantic.type(model=ObservedLandscapeResponse)
class ObservedLandscapeType:
    edges: list[ObservedLandscapeEdgeType]
    executors: list[ObservedLandscapeExecutorType]
    unit_stats: list[ObservedLandscapeUnitStatType]
