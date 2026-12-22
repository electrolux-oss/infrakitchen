import re
from typing import Any, Literal

from .base import ExtractedIdentity
from .sensitivity import is_top_level_attr_sensitive, iter_non_sensitive_strings

# Strict Azure Resource Manager (ARM) resource ID:
# /subscriptions/<uuid>/resourceGroups/<rg>/providers/<namespace>/<type>/<name>[/...]
_AZURE_ARM_ID_RE = re.compile(
    r"^/subscriptions/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"/resourceGroups/[^/\s]+/providers/[^/\s]+/[^/\s]+/[^\s]+$",
    re.IGNORECASE,
)


def _normalize_azure_id(value: str) -> str | None:
    if not _AZURE_ARM_ID_RE.match(value):
        return None
    # ARM resource IDs are case-insensitive across subscriptions, resourceGroups, and providers.
    return value.rstrip("/").lower()


class AzureResourceIdAdapter:
    """Explicit AzureRM provider adapter for self-scoping ARM resource IDs (azurerm v1–v4+)."""

    source: str = "azure_resource_id"
    globally_unique_key: bool = True

    def extract(
        self,
        *,
        provider: str,
        mode: Literal["managed", "data"],
        object_type: str,
        instance: dict[str, Any],
    ) -> ExtractedIdentity | None:
        if provider != "hashicorp/azurerm":
            return None
        if is_top_level_attr_sensitive(instance, "id"):
            return None
        attrs = instance.get("attributes")
        if not isinstance(attrs, dict):
            return None
        raw_id = attrs.get("id")
        if not isinstance(raw_id, str):
            return None
        norm = _normalize_azure_id(raw_id)
        if norm is None:
            return None
        return ExtractedIdentity(source=self.source, identity_key=norm, schema_version=None)

    def extract_references(
        self,
        *,
        provider: str,
        object_type: str,
        instance: dict[str, Any],
    ) -> list[ExtractedIdentity]:
        seen: set[str] = set()
        refs: list[ExtractedIdentity] = []
        for s in iter_non_sensitive_strings(instance, exclude_top_level=frozenset({"id"})):
            norm = _normalize_azure_id(s)
            if norm is None or norm in seen:
                continue
            seen.add(norm)
            refs.append(ExtractedIdentity(source=self.source, identity_key=norm, schema_version=None))
        return refs
