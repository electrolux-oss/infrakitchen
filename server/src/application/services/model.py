from datetime import datetime, UTC
from enum import StrEnum
import uuid

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Mapped, mapped_column, relationship

from application.integrations.model import Integration
from application.projects.model import Project
from application.secrets.model import Secret
from application.source_codes.model import SourceCode
from core.base_models import Base, BaseRevision
from sqlalchemy import (
    UUID,
    CheckConstraint,
    Column,
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    JSON,
    Table,
    UniqueConstraint,
    func,
    text,
)

from core.users.model import User, UserDTO


service_owners = Table(
    "service_owners",
    Base.metadata,
    Column("service_id", ForeignKey("services.id"), primary_key=True),
    Column("user_id", ForeignKey("users.id"), primary_key=True),
)

service_base_image_registries = Table(
    "service_base_image_registries",
    Base.metadata,
    Column("service_id", ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
    Column("integration_id", ForeignKey("integrations.id", ondelete="CASCADE"), primary_key=True),
)


class ServiceRegistry(Base):
    __tablename__: str = "service_registries"

    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", name="fk_service_registry_service_id", ondelete="CASCADE"),
    )
    registry_integration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("integrations.id", name="fk_service_registry_registry_integration_id", ondelete="CASCADE"),
    )
    registry_integration: Mapped["Integration"] = relationship("Integration", lazy="joined")
    image_repository: Mapped[str] = mapped_column()

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())

    __table_args__ = (
        UniqueConstraint("service_id", "registry_integration_id", "image_repository", name="uq_service_registry"),
    )


class ServiceSecretScope(StrEnum):
    BUILD = "build"


class ServiceSecret(Base):
    __tablename__: str = "service_secrets"

    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", name="fk_service_secret_service_id", ondelete="CASCADE"),
    )
    scope: Mapped[ServiceSecretScope] = mapped_column(
        SQLAlchemyEnum(ServiceSecretScope, name="service_secret_scope", native_enum=False, length=32),
        default=ServiceSecretScope.BUILD,
    )
    name: Mapped[str] = mapped_column()
    value: Mapped[str | None] = mapped_column(nullable=True)
    secret_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("secrets.id", name="fk_service_secret_secret_id", ondelete="CASCADE"),
        nullable=True,
    )
    secret: Mapped["Secret | None"] = relationship("Secret", lazy="joined")
    secret_key: Mapped[str | None] = mapped_column(nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())

    __table_args__ = (
        UniqueConstraint("service_id", "scope", "name", name="uq_service_secret_name"),
        CheckConstraint(
            "(value IS NOT NULL AND secret_id IS NULL AND secret_key IS NULL)"
            " OR (value IS NULL AND secret_id IS NOT NULL AND secret_key IS NOT NULL)",
            name="ck_service_secret_source",
        ),
    )


class Service(BaseRevision):
    __tablename__: str = "services"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(index=True)
    description: Mapped[str | None] = mapped_column()

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", name="fk_service_project_id"),
        nullable=True,
    )
    project: Mapped["Project | None"] = relationship("Project", lazy="joined")

    source_code_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("source_codes.id", name="fk_service_source_code_id"),
        nullable=True,
    )
    source_code: Mapped["SourceCode | None"] = relationship("SourceCode", lazy="joined")

    registries: Mapped[list[ServiceRegistry]] = relationship(
        lazy="selectin",
        order_by=ServiceRegistry.created_at,
        cascade="all, delete-orphan",
    )
    base_image_registries: Mapped[list[Integration]] = relationship(
        secondary=service_base_image_registries, lazy="selectin"
    )
    secrets: Mapped[list[ServiceSecret]] = relationship(
        lazy="selectin",
        order_by=(ServiceSecret.scope, ServiceSecret.name),
        cascade="all, delete-orphan",
    )
    dockerfile_path: Mapped[str] = mapped_column(default="Dockerfile", server_default="Dockerfile")
    build_context: Mapped[str] = mapped_column(default=".", server_default=".")
    build_platforms: Mapped[list[str]] = mapped_column(
        JSON, default=lambda: ["linux/amd64"], server_default='["linux/amd64"]'
    )

    labels: Mapped[list[str]] = mapped_column(JSON, default=list)

    creator: Mapped[User] = relationship("User", lazy="joined")
    owners: Mapped[list[User]] = relationship(secondary=service_owners, lazy="selectin")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), default=func.now())
    revision_number: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[str | uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    # Names are unique per project rather than globally, so two projects can each own an "api" service.
    __table_args__ = (
        Index("ix_service_project_id_name", "project_id", "name", unique=True),
        Index("ix_service_name_without_project", "name", unique=True, postgresql_where=text("project_id IS NULL")),
    )


class ServiceDTO(BaseModel):
    id: uuid.UUID = Field(...)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), frozen=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    revision_number: int = Field(default=1)
    created_by: UserDTO | uuid.UUID = Field()

    name: str = Field(...)
    description: str = Field(default="")
    project_id: uuid.UUID | None = Field(default=None)
    source_code_id: uuid.UUID | None = Field(default=None)
    dockerfile_path: str = Field(default="Dockerfile")
    build_context: str = Field(default=".")
    build_platforms: list[str] = Field(default_factory=lambda: ["linux/amd64"])
    owners: list[UserDTO] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
