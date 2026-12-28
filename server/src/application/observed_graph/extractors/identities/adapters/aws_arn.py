import re
from typing import Any, Literal

from ..base import ExtractedIdentity
from ..sensitivity import is_top_level_attr_sensitive, iter_non_sensitive_strings

# Strict 6-part AWS ARN structure: arn:<partition>:<service>:<region>:<account-id>:<resource>
_AWS_ARN_RE = re.compile(r"^arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:[0-9]{0,12}:[^\s]+$")


def _is_concrete_aws_arn(value: str) -> bool:
    """True for a valid 6-part AWS ARN without wildcards (e.g. excludes `arn:aws:s3:::*`)."""
    return bool(_AWS_ARN_RE.match(value)) and "*" not in value


class AwsArnIdentityAdapter:
    """Explicit AWS provider adapter for self-scoping ARNs (works on AWS v3–v6: managed, data, and ref).

    AWS ARNs embed partition, service, region, account ID, and resource identifier directly in
    the value, so no env-var or bucket-region guessing is needed.
    """

    source: str = "aws_arn"
    globally_unique_key: bool = True

    def extract(
        self,
        *,
        provider: str,
        mode: Literal["managed", "data"],
        object_type: str,
        instance: dict[str, Any],
    ) -> ExtractedIdentity | None:
        if provider != "hashicorp/aws":
            return None
        if is_top_level_attr_sensitive(instance, "arn"):
            return None
        attrs = instance.get("attributes")
        if not isinstance(attrs, dict):
            return None
        arn = attrs.get("arn")
        if not isinstance(arn, str) or not _is_concrete_aws_arn(arn):
            return None
        return ExtractedIdentity(source=self.source, identity_key=arn, schema_version=None)

    def extract_references(
        self,
        *,
        provider: str,
        object_type: str,
        instance: dict[str, Any],
    ) -> list[ExtractedIdentity]:
        # Any provider (e.g. hashicorp/aws, hashicorp/kubernetes, hashicorp/helm) may hold an
        # explicit AWS ARN in its non-sensitive attributes (such as an EKS IRSA annotation).
        seen: set[str] = set()
        refs: list[ExtractedIdentity] = []
        for s in iter_non_sensitive_strings(instance, exclude_top_level=frozenset({"arn"})):
            if s in seen or not _is_concrete_aws_arn(s):
                continue
            seen.add(s)
            refs.append(ExtractedIdentity(source=self.source, identity_key=s, schema_version=None))
        return refs
