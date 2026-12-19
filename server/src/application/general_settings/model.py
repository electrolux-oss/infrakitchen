import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError, field_validator, model_validator
from sqlalchemy import UUID, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.base_models import BaseWithoutId

from .mcp_catalog import MCP_ENTITIES, MCP_OPTIONS, MCP_OPTIONS_BY_KEY, action_key, patch_action_entity

# entity id used for audit logs of the general settings
GENERAL_SETTINGS_ID = uuid.UUID(int=2)
# entity id used for audit logs of the MCP settings
MCP_SETTINGS_ID = uuid.UUID(int=3)
# entity id used for audit logs of the AI assist settings
AI_ASSIST_SETTINGS_ID = uuid.UUID(int=4)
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

        Callers that build the tool list on every request (AI assist) leave the others out.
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


# longest system prompt instructions an admin can save
AI_ASSIST_INSTRUCTIONS_MAX_LENGTH = 20000
# a running response reports this many times per lease, so one slow heartbeat does not end it
AI_ASSIST_HEARTBEATS_PER_LEASE = 3


class AiAssistSettingsDTO(BaseModel):
    """How AI assist responses run, and the instructions the model gets."""

    # None: the built-in instructions, so a better default in a later release reaches installs that kept it
    instructions: str | None = Field(default=None, max_length=AI_ASSIST_INSTRUCTIONS_MAX_LENGTH)
    # model calls per user message
    max_tool_iterations: int = Field(default=25, ge=1, le=100)
    # a response running longer than this is stopped
    turn_timeout_seconds: int = Field(default=900, ge=60, le=3600)
    # one tool call
    tool_timeout_seconds: int = Field(default=120, ge=5, le=1800)
    # longer tool results are truncated with a note to the model
    max_tool_result_chars: int = Field(default=40000, ge=1000, le=200000)
    # output tokens per model call
    max_tokens: int = Field(default=64000, ge=1024, le=128000)
    max_parallel_tool_calls: int = Field(default=4, ge=1, le=16)
    max_active_turns_per_user: int = Field(default=2, ge=1, le=20)
    max_input_chars: int = Field(default=100000, ge=1000, le=200000)
    # a running response without a heartbeat for this long is marked interrupted
    turn_lease_seconds: int = Field(default=90, ge=30, le=600)
    heartbeat_seconds: int = Field(default=20, ge=5, le=120)
    # streamed text is sent to the browser in batches this often
    stream_flush_ms: int = Field(default=100, ge=20, le=2000)
    # retries when the model writes a tool call that cannot be read
    max_json_retries: int = Field(default=2, ge=0, le=5)

    @field_validator("instructions", mode="before")
    @classmethod
    def _blank_is_default(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def _limits_fit_together(self) -> "AiAssistSettingsDTO":
        if self.tool_timeout_seconds > self.turn_timeout_seconds:
            raise ValueError("The tool timeout cannot be longer than the response timeout.")
        if self.turn_lease_seconds < AI_ASSIST_HEARTBEATS_PER_LEASE * self.heartbeat_seconds:
            raise ValueError(
                f"The response lease must be at least {AI_ASSIST_HEARTBEATS_PER_LEASE} times the heartbeat interval."
            )
        return self


AI_ASSIST_SETTING = SettingDefinition[AiAssistSettingsDTO](
    key="ai_assist",
    adapter=TypeAdapter(AiAssistSettingsDTO),
    default=AiAssistSettingsDTO,
)
