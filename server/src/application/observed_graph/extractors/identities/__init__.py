from .adapters.aws_arn import AwsArnIdentityAdapter
from .base import ExtractedIdentity, IdentityAdapter, ObjectMode
from .provider_identity import ProviderIdentityAdapter

DEFAULT_IDENTITY_ADAPTERS: tuple[IdentityAdapter, ...] = (
    ProviderIdentityAdapter(),
    AwsArnIdentityAdapter(),
)

__all__ = [
    "AwsArnIdentityAdapter",
    "DEFAULT_IDENTITY_ADAPTERS",
    "ExtractedIdentity",
    "IdentityAdapter",
    "ObjectMode",
    "ProviderIdentityAdapter",
]
