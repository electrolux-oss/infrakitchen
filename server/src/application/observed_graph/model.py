import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import Base


class ObservedUnitSnapshot(Base):
    """Latest observed state & compiled structure snapshot for a tracked Execution Unit (Resource or Executor)."""

    __tablename__ = "observed_unit_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    unit_kind: Mapped[str] = mapped_column(String(32), nullable=False)  # "resource" | "executor"
    unit_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    iac_tool: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. "opentofu"
    iac_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state_lineage: Mapped[str | None] = mapped_column(String(128), nullable=True)
    state_serial: Mapped[int | None] = mapped_column(Integer, nullable=True)
    compiled_dag_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    block_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    edge_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    managed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    identified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unidentified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    internal_edges: Mapped[list[list[str]]] = mapped_column(JSON, nullable=False, default=list)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("unit_kind", "unit_id", name="uq_observed_unit_snapshots_unit"),
        Index("ix_observed_unit_snapshots_dag_hash", "compiled_dag_hash"),
    )


class ObservedUnitObject(Base):
    """A managed or data cloud object identity emitted by an explicit IdentityAdapter for an Execution Unit."""

    __tablename__ = "observed_unit_objects"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    unit_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)  # "managed" | "data"
    address: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    object_type: Mapped[str] = mapped_column(Text, nullable=False)
    identity_source: Mapped[str] = mapped_column(String(64), nullable=False)
    identity_schema_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    identity_key: Mapped[str] = mapped_column(Text, nullable=False)
    identity_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ref_key_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        Index("ix_observed_unit_objects_unit", "unit_kind", "unit_id"),
        Index("ix_observed_unit_objects_hash_mode", "identity_hash", "mode"),
        Index("ix_observed_unit_objects_ref_hash_mode", "ref_key_hash", "mode"),
    )
