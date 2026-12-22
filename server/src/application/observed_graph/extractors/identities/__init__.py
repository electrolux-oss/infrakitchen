from .aws_arn import AwsArnIdentityAdapter
from .azure_resource_id import AzureResourceIdAdapter
from .base import ExtractedIdentity, IdentityAdapter, ObjectMode
from .gcp_self_link import GcpSelfLinkAdapter
from .provider_identity import ProviderIdentityAdapter

DEFAULT_IDENTITY_ADAPTERS: tuple[IdentityAdapter, ...] = (
    ProviderIdentityAdapter(),
    AwsArnIdentityAdapter(),
    AzureResourceIdAdapter(),
    GcpSelfLinkAdapter(),
)

__all__ = [
    "AwsArnIdentityAdapter",
    "AzureResourceIdAdapter",
    "DEFAULT_IDENTITY_ADAPTERS",
    "ExtractedIdentity",
    "GcpSelfLinkAdapter",
    "IdentityAdapter",
    "ObjectMode",
    "ProviderIdentityAdapter",
]
