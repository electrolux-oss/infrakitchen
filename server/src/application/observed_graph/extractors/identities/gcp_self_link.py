import re
from typing import Any, Literal

from .base import ExtractedIdentity
from .sensitivity import is_top_level_attr_sensitive, iter_non_sensitive_strings

# Strict GCP self_link URL:
# https://<service>.googleapis.com/<api>/<version>/projects/<project>/<scope>/<type>/<name>
_GCP_SELF_LINK_RE = re.compile(
    r"^https://[a-z0-9.-]*googleapis\.com/[a-z0-9_-]+/v[0-9a-z]+/projects/[a-z][a-z0-9-]{4,29}/[^\s]+$"
)


class GcpSelfLinkAdapter:
    """Explicit Google provider adapter for self-scoping `attributes.self_link` (google / google-beta v3–v6+)."""

    source: str = "gcp_self_link"
    globally_unique_key: bool = True

    def extract(
        self,
        *,
        provider: str,
        mode: Literal["managed", "data"],
        object_type: str,
        instance: dict[str, Any],
    ) -> ExtractedIdentity | None:
        if provider not in ("hashicorp/google", "hashicorp/google-beta"):
            return None
        if is_top_level_attr_sensitive(instance, "self_link"):
            return None
        attrs = instance.get("attributes")
        if not isinstance(attrs, dict):
            return None
        link = attrs.get("self_link")
        if not isinstance(link, str) or not _GCP_SELF_LINK_RE.match(link):
            return None
        return ExtractedIdentity(source=self.source, identity_key=link, schema_version=None)

    def extract_references(
        self,
        *,
        provider: str,
        object_type: str,
        instance: dict[str, Any],
    ) -> list[ExtractedIdentity]:
        seen: set[str] = set()
        refs: list[ExtractedIdentity] = []
        for s in iter_non_sensitive_strings(instance, exclude_top_level=frozenset({"self_link"})):
            if s in seen or not _GCP_SELF_LINK_RE.match(s):
                continue
            seen.add(s)
            refs.append(ExtractedIdentity(source=self.source, identity_key=s, schema_version=None))
        return refs
