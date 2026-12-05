import strawberry

from application.general_settings.mcp_catalog import MCP_OPTIONS
from application.general_settings.model import McpSettingsDTO


@strawberry.type
class McpOptionType:
    """One operation AI agents can perform through MCP, and whether an admin allows it."""

    key: str
    group: str
    label: str
    kind: str
    destructive: bool
    enabled: bool


def mcp_options_from_settings(settings: McpSettingsDTO) -> list[McpOptionType]:
    """Every catalog option in catalog order, with its effective state."""
    return [
        McpOptionType(
            key=option.key,
            group=option.group,
            label=option.label,
            kind=option.kind,
            destructive=option.destructive,
            enabled=settings.is_enabled(option.key),
        )
        for option in MCP_OPTIONS
    ]


@strawberry.input
class McpOptionChangeInput:
    """Turn one MCP option on or off."""

    key: str
    enabled: bool
