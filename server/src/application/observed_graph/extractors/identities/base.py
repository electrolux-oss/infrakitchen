from dataclasses import dataclass
from typing import Any, Literal, Protocol

ObjectMode = Literal["managed", "data", "ref"]


@dataclass(frozen=True)
class ExtractedIdentity:
    """Canonical identity produced by a single explicit IdentityAdapter."""

    source: str
    identity_key: str
    schema_version: int | None = None


class IdentityAdapter(Protocol):
    """Explicit, self-contained adapter that derives globally scoped identities from a state instance.

    Adapters run independently (no silent fallback chains). Each emitted identity carries its
    `source` identifier so different identity schemes never collide and provenance stays visible.

    `globally_unique_key`:
      - True for self-scoping cloud identifiers (`aws_arn`, `azure_resource_id`, `gcp_self_link`)
        where `(source, identity_key)` uniquely identifies a cloud object across Terraform resource
        types, enabling exact `ref -> managed` cross-type dependency joins.
      - False for provider-local identity tuples (`provider_identity`) whose keys are only unique
        within `(provider, object_type, schema_version)`.
    """

    source: str
    globally_unique_key: bool

    def extract(
        self,
        *,
        provider: str,
        mode: Literal["managed", "data"],
        object_type: str,
        instance: dict[str, Any],
    ) -> ExtractedIdentity | None:
        raise NotImplementedError

    def extract_references(
        self,
        *,
        provider: str,
        object_type: str,
        instance: dict[str, Any],
    ) -> list[ExtractedIdentity]:
        raise NotImplementedError
