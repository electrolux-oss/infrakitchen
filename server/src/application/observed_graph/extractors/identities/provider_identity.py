import json
from typing import Any, Literal

from .base import ExtractedIdentity


class ProviderIdentityAdapter:
    """Native OpenTofu/Terraform >= 1.12 `instances[].identity` adapter (provider-agnostic, managed only).

    Uses the structured identity object emitted directly by providers implementing
    `resource_identity_schemas`. Zero cloud-specific or provider-specific logic.
    """

    source: str = "provider_identity"
    globally_unique_key: bool = False

    def extract(
        self,
        *,
        provider: str,
        mode: Literal["managed", "data"],
        object_type: str,
        instance: dict[str, Any],
    ) -> ExtractedIdentity | None:
        if mode != "managed":
            return None
        identity = instance.get("identity")
        if not isinstance(identity, dict) or not identity:
            return None
        raw_ver = instance.get("identity_schema_version")
        schema_version = raw_ver if isinstance(raw_ver, int) and not isinstance(raw_ver, bool) else None
        key = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        return ExtractedIdentity(source=self.source, identity_key=key, schema_version=schema_version)

    def extract_references(
        self,
        *,
        provider: str,
        object_type: str,
        instance: dict[str, Any],
    ) -> list[ExtractedIdentity]:
        return []
