import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

UnitKind = Literal["resource", "executor"]


class ObservedInternalEdge(BaseModel):
    src: str
    dst: str


class ObservedUnitSnapshotResponse(BaseModel):
    unit_kind: UnitKind
    unit_id: uuid.UUID
    iac_tool: str
    iac_version: str | None = None
    state_lineage: str | None = None
    state_serial: int | None = None
    compiled_dag_hash: str
    block_count: int
    edge_count: int
    managed_count: int
    identified_count: int
    unidentified_count: int
    data_count: int
    internal_edges: list[ObservedInternalEdge] = Field(default_factory=list)
    captured_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("internal_edges", mode="before")
    @classmethod
    def _pairs_to_edges(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [{"src": v[0], "dst": v[1]} if isinstance(v, (list, tuple)) else v for v in value]
        return value or []


class ObservedUnitObjectResponse(BaseModel):
    mode: Literal["managed", "data", "ref"]
    address: str
    provider: str
    object_type: str
    identity_source: str
    identity_schema_version: int | None = None
    identity_key: str

    model_config = ConfigDict(from_attributes=True)


class ObservedUnitRef(BaseModel):
    unit_kind: UnitKind
    unit_id: uuid.UUID
    name: str | None = None
    addresses: list[str] = Field(default_factory=list)


class ObservedEdgeEvidence(BaseModel):
    edge_kind: Literal["data_to_managed", "ref_to_managed"]
    identity_source: str
    provider: str
    object_type: str
    identity_key: str
    src_address: str
    dst_address: str


class ObservedUnitEdge(BaseModel):
    src_unit_kind: UnitKind
    src_unit_id: uuid.UUID
    src_name: str | None = None
    dst_unit_kind: UnitKind
    dst_unit_id: uuid.UUID
    dst_name: str | None = None
    edge_kind: str
    evidence: list[ObservedEdgeEvidence] = Field(default_factory=list)


class ObservedDualOwnershipResponse(BaseModel):
    identity_source: str
    provider: str
    object_type: str
    identity_schema_version: int | None = None
    identity_key: str
    owners: list[ObservedUnitRef] = Field(default_factory=list)


class ObservedSharedStateResponse(BaseModel):
    storage_id: uuid.UUID
    storage_path: str
    units: list[ObservedUnitRef] = Field(default_factory=list)


class ObservedUnitGraphResponse(BaseModel):
    unit_kind: UnitKind
    unit_id: uuid.UUID
    snapshot: ObservedUnitSnapshotResponse | None = None
    owned_objects: list[ObservedUnitObjectResponse] = Field(default_factory=list)
    read_objects: list[ObservedUnitObjectResponse] = Field(default_factory=list)
    outbound_edges: list[ObservedUnitEdge] = Field(default_factory=list)
    inbound_edges: list[ObservedUnitEdge] = Field(default_factory=list)
    dual_ownership: list[ObservedDualOwnershipResponse] = Field(default_factory=list)
    structural_peers: list[ObservedUnitRef] = Field(default_factory=list)
    structural_peers_has_more: bool = False


class ObservedConflictsResponse(BaseModel):
    dual_ownership: list[ObservedDualOwnershipResponse] = Field(default_factory=list)
    dual_ownership_has_more: bool = False
    shared_states: list[ObservedSharedStateResponse] = Field(default_factory=list)
    shared_states_has_more: bool = False


class ObservedLandscapeEdgeResponse(BaseModel):
    src_unit_kind: UnitKind
    src_unit_id: uuid.UUID
    dst_unit_kind: UnitKind
    dst_unit_id: uuid.UUID
    edge_kind: Literal["data_to_managed", "ref_to_managed", "data_and_ref", "dual_ownership"]
    evidence_count: int = 1


class ObservedLandscapeExecutorResponse(BaseModel):
    id: uuid.UUID
    name: str
    state: str
    source_code_id: uuid.UUID | None = None
    integration_ids: list[uuid.UUID] = Field(default_factory=list)


class ObservedLandscapeUnitStatResponse(BaseModel):
    unit_kind: UnitKind
    unit_id: uuid.UUID
    managed_count: int
    identified_count: int
    unidentified_count: int
    has_conflict: bool = False


class ObservedLandscapeResponse(BaseModel):
    edges: list[ObservedLandscapeEdgeResponse] = Field(default_factory=list)
    executors: list[ObservedLandscapeExecutorResponse] = Field(default_factory=list)
    unit_stats: list[ObservedLandscapeUnitStatResponse] = Field(default_factory=list)
