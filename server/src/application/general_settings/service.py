from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from core.audit_logs.handler import AuditLogHandler
from core.users.model import UserDTO

from .crud import GeneralSettingsCRUD
from .mcp_catalog import MCP_OPTIONS, MCP_OPTIONS_BY_KEY
from .model import (
    GENERAL_SETTINGS_ID,
    MCP_OPTIONS_SETTING,
    MCP_SETTINGS_ID,
    McpSettingsDTO,
    SettingDefinition,
)


class GeneralSettingsService:
    """Global settings, each described by a SettingDefinition, changed by an admin at any time."""

    def __init__(self, crud: GeneralSettingsCRUD, audit_log_handler: AuditLogHandler):
        self.crud: GeneralSettingsCRUD = crud
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def get[T](self, setting: SettingDefinition[T]) -> T:
        row = await self.crud.get_by_key(setting.key)
        return setting.parse(None if row is None else row.value)

    async def save(self, values: Mapping[SettingDefinition[Any], Any], requester: UserDTO) -> dict[str, Any]:
        """Validate and save the given settings, without an audit log; the others keep their value."""
        validated: dict[str, Any] = {}
        for setting, value in values.items():
            try:
                validated[setting.key] = setting.validate(value)
            except ValidationError as error:
                raise ValueError(f"{setting.key}: {error.errors()[0]['msg']}") from error
        dumped = {setting.key: setting.dump(validated[setting.key]) for setting in values}
        await self.crud.upsert(dumped, requester.id)
        return validated

    async def update(self, values: Mapping[SettingDefinition[Any], Any], requester: UserDTO) -> dict[str, Any]:
        """Save the given settings and log the change as a general settings update."""
        validated = await self.save(values, requester)
        dumped = {setting.key: setting.dump(validated[setting.key]) for setting in values}
        await self.audit_log_handler.create_log(GENERAL_SETTINGS_ID, requester.id, "update", action_metadata=dumped)
        return validated


class McpSettingsService:
    """What AI agents may do through MCP: one setting holding every option's switch."""

    def __init__(self, settings: GeneralSettingsService, audit_log_handler: AuditLogHandler):
        self.settings: GeneralSettingsService = settings
        self.audit_log_handler: AuditLogHandler = audit_log_handler

    async def get(self) -> McpSettingsDTO:
        return await self.settings.get(MCP_OPTIONS_SETTING)

    async def update(self, changes: Mapping[str, bool], requester: UserDTO) -> McpSettingsDTO:
        """Turn the given options on or off; every option not listed keeps its current state.

        Only the changed options are sent, so a client that does not know an option (for example a
        page loaded before a new action was added) can never switch it on by leaving it out.
        """
        unknown = sorted(changes.keys() - MCP_OPTIONS_BY_KEY.keys())
        if unknown:
            raise ValueError(f"Unknown MCP options: {', '.join(unknown)}")

        current = await self.get()
        effective = {option.key: current.is_enabled(option.key) for option in MCP_OPTIONS} | dict(changes)
        # only the options that differ from their catalog default are stored, so the others follow the
        # catalog: a new or newly destructive action gets its default instead of a choice never made
        settings = McpSettingsDTO(
            enabled={
                option.key: effective[option.key]
                for option in MCP_OPTIONS
                if effective[option.key] != option.default_enabled
            }
        )
        _ = await self.settings.save({MCP_OPTIONS_SETTING: settings}, requester)
        await self.audit_log_handler.create_log(
            MCP_SETTINGS_ID,
            requester.id,
            "update",
            action_metadata={
                "enabled": sorted(key for key, enabled in changes.items() if enabled),
                "disabled": sorted(key for key, enabled in changes.items() if not enabled),
            },
        )
        return settings
