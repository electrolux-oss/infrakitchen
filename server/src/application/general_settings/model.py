import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError, field_validator
from sqlalchemy import UUID, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import BaseWithoutId

from .mcp_catalog import MCP_ENTITIES, MCP_OPTIONS, MCP_OPTIONS_BY_KEY, action_key, patch_action_entity

# entity id used for audit logs of the general settings
GENERAL_SETTINGS_ID = uuid.UUID(int=2)
# entity id used for audit logs of the MCP settings
MCP_SETTINGS_ID = uuid.UUID(int=3)
# admins may only add a suffix after the product name: the platform name always starts with it
PRODUCT_NAME = "InfraKitchen"
PLATFORM_NAME_SUFFIX_MAX_LENGTH = 50


class GeneralSettings(BaseWithoutId):
    """Global instance configuration: one row per setting key, its value validated by its SettingDefinition."""

    __tablename__: str = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now()
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)


@dataclass(frozen=True)
class SettingDefinition[T]:
    """A known setting: its key, the type of its value and the value used until an admin saves one."""

    key: str
    adapter: TypeAdapter[T] = field(compare=False)
    default: Callable[[], T] = field(compare=False)

    def parse(self, stored: Any) -> T:
        """The stored value, or the default when nothing is stored or it no longer fits the type."""
        if stored is None:
            return self.default()
        try:
            return self.adapter.validate_python(stored)
        except ValidationError:
            return self.default()

    def validate(self, value: Any) -> T:
        return self.adapter.validate_python(value)

    def dump(self, value: T) -> Any:
        return self.adapter.dump_python(value, mode="json")


class McpSettingsDTO(BaseModel):
    """Which MCP options an admin turned on or off; options not listed use the catalog default."""

    enabled: dict[str, bool] = Field(default_factory=dict)

    @field_validator("enabled")
    @classmethod
    def _drop_unknown_options(cls, value: dict[str, bool]) -> dict[str, bool]:
        # options removed from the catalog may still be stored
        return {key: enabled for key, enabled in value.items() if key in MCP_OPTIONS_BY_KEY}

    def is_enabled(self, key: str) -> bool:
        option = MCP_OPTIONS_BY_KEY.get(key)
        if option is None:
            return False
        return self.enabled.get(key, option.default_enabled)

    def disabled_keys(self) -> set[str]:
        return {option.key for option in MCP_OPTIONS if not self.is_enabled(option.key)}

    def enabled_actions(self, entity: str) -> list[str]:
        """The lifecycle actions of an entity's `patch_action_<entity>` tool that are on, in catalog order."""
        mcp_entity = MCP_ENTITIES.get(entity)
        if mcp_entity is None:
            return []
        return [action.value for action in mcp_entity.actions if self.is_enabled(action_key(entity, action.value))]

    def offers_tool(self, name: str) -> bool:
        """Whether a tool can do anything: it is on, or it is a `patch_action_<entity>` with an action on.

        Callers that build the tool list on every request (AI chat) leave the others out.
        """
        entity = patch_action_entity(name)
        if entity is not None:
            return bool(self.enabled_actions(entity))
        return self.is_enabled(name)


PlatformNameSuffix = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=PLATFORM_NAME_SUFFIX_MAX_LENGTH)
]

# empty means no suffix: the platform is called just InfraKitchen
PLATFORM_NAME_SUFFIX = SettingDefinition[str](
    key="platform_name_suffix",
    adapter=TypeAdapter(PlatformNameSuffix),
    default=lambda: "",
)


def platform_name(suffix: str) -> str:
    """The name shown in the header and the browser tab title: InfraKitchen, then the admin's suffix."""
    return f"{PRODUCT_NAME} {suffix}" if suffix else PRODUCT_NAME


MCP_OPTIONS_SETTING = SettingDefinition[McpSettingsDTO](
    key="mcp_options",
    adapter=TypeAdapter(McpSettingsDTO),
    default=McpSettingsDTO,
)
