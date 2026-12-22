from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

ObjectMode = Literal["managed", "data", "ref"]


@dataclass(frozen=True)
class ExtractedObject:
    mode: ObjectMode
    address: str
    provider: str
    object_type: str
    identity_source: str
    identity_schema_version: int | None
    identity_key: str
    identity_hash: str
    ref_key_hash: str | None = None


@dataclass(frozen=True)
class ExtractedUnitSnapshot:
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
    objects: list[ExtractedObject] = field(default_factory=list)
    # Raw (src, dst) config-address dependencies from state, as recorded (incl. data blocks).
    internal_edges: list[tuple[str, str]] = field(default_factory=list)


class ObservedGraphExtractor(Protocol):
    """IaC-tool-specific adapter that turns raw IaC state into an IaC-agnostic observed snapshot."""

    iac_tool: str

    def extract(self, raw_state: dict[str, Any]) -> ExtractedUnitSnapshot:
        raise NotImplementedError
