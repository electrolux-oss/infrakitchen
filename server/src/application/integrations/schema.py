import re
import uuid
from datetime import datetime, UTC
from typing import Annotated, Any, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Discriminator,
    EmailStr,
    Field,
    Tag,
    ValidationInfo,
    computed_field,
    field_validator,
    model_validator,
)

from application.types import IntegrationProviderType, IntegrationType
from core.models.encrypted_secret import EncryptedSecretStr
from core.constants.model import ModelStatus
from core.users.schema import UserShort


class AWSIntegrationConfig(BaseModel):
    # "access_key": static IAM user keys stored in the integration.
    # "service_account": credentials of the Kubernetes service account InfraKitchen runs as
    # (IRSA / EKS Pod Identity). Restricted to super admins.
    aws_auth_method: Literal["access_key", "service_account"] = Field(default="access_key")
    aws_access_key_id: str | None = Field(default=None)
    aws_secret_access_key: EncryptedSecretStr | None = Field(default=None)
    aws_account: str = Field(..., frozen=True)
    aws_assumed_role_name: str | None = Field(default=None)
    aws_session_duration: int | None = Field(default=3600)
    aws_default_region: str | None = Field(default="us-east-1")
    aws_partition: str | None = Field(default=None)
    integration_provider: Literal["aws"] = Field(default="aws", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        if self.aws_secret_access_key:
            return [("aws_secret_access_key", self.aws_secret_access_key)]
        return []

    @model_validator(mode="after")
    def validate_auth_method_configuration(self) -> "AWSIntegrationConfig":
        if self.aws_auth_method == "access_key" and not (self.aws_access_key_id and self.aws_secret_access_key):
            raise ValueError("AWS access key ID and secret access key are required for access_key authentication")
        if self.aws_auth_method == "service_account":
            # Keys are unused in this mode; drop leftovers from the form or a previous mode.
            self.aws_access_key_id = None
            self.aws_secret_access_key = None
            # Assuming a role from the pod role is role chaining, which AWS limits to one hour.
            if (self.aws_assumed_role_name or "").strip() and (self.aws_session_duration or 3600) > 3600:
                raise ValueError(
                    "AWS session duration cannot exceed 3600 seconds when a role is assumed "
                    "from the Kubernetes service account"
                )
        return self


class GCPIntegrationConfig(BaseModel):
    gcp_auth_method: Literal[
        "service_account_key",
        "workload_identity_federation_oidc",
    ] = Field(default="service_account_key")
    gcp_service_account_key: EncryptedSecretStr | None = Field(default=None)
    # Workload Identity Federation via InfraKitchen-issued OIDC tokens.
    # The full canonical provider resource name, used as the JWT `aud` and STS audience, e.g.
    # //iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/POOL_ID/providers/PROVIDER_ID
    gcp_wif_pool_provider_audience: str | None = Field(default=None)
    # Optional service account to impersonate after federation. When omitted the federated
    # principal must be granted IAM roles directly.
    gcp_wif_service_account_email: str | None = Field(default=None)
    # Optional prebuilt IAMCredentials endpoint for service account impersonation. This keeps
    # compatibility with generic external_account JSON that already uses this exact field name.
    gcp_wif_service_account_impersonation_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "gcp_wif_service_account_impersonation_url",
            "service_account_impersonation_url",
        ),
    )
    # Optional JWT `sub` claim used for GCP attribute mapping. Defaults are derived at auth time.
    gcp_oidc_subject: str | None = Field(default=None)
    # Signing material generated server-side (never entered by the user). The private key signs the
    # subject token JWT; the public JWK is published at the JWKS endpoint / uploaded to GCP.
    gcp_oidc_signing_private_key: EncryptedSecretStr | None = Field(default=None)
    gcp_oidc_signing_public_jwk: str | None = Field(default=None)
    gcp_project_id: str = Field(...)
    integration_provider: Literal["gcp"] = Field(default="gcp", frozen=True)

    @field_validator(
        "gcp_wif_pool_provider_audience",
        "gcp_wif_service_account_email",
        "gcp_wif_service_account_impersonation_url",
        "gcp_oidc_subject",
        mode="before",
    )
    @classmethod
    def normalize_optional_wif_strings(cls, value: object) -> object:
        # The UI submits blank optional fields as "" and textareas may add stray whitespace.
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("gcp_wif_pool_provider_audience")
    @classmethod
    def validate_gcp_wif_pool_provider_audience(cls, value: str | None) -> str | None:
        if value is None:
            return value

        if not value.startswith("//iam.googleapis.com/projects/"):
            raise ValueError(
                "GCP WIF pool provider audience must be the full provider resource name, e.g. "
                "//iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/"
                "workloadIdentityPools/POOL_ID/providers/PROVIDER_ID"
            )

        pattern = (
            r"^//iam\.googleapis\.com/projects/\d+/locations/global/"
            r"workloadIdentityPools/[^/]+/providers/[^/]+$"
        )
        if not re.fullmatch(pattern, value):
            raise ValueError(
                "GCP WIF pool provider audience must match "
                "//iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/"
                "workloadIdentityPools/POOL_ID/providers/PROVIDER_ID"
            )

        return value

    @field_validator("gcp_wif_service_account_impersonation_url")
    @classmethod
    def validate_gcp_wif_service_account_impersonation_url(cls, value: str | None) -> str | None:
        if value is None:
            return value

        pattern = (
            r"^https://iamcredentials\.googleapis\.com/v1/projects/-/serviceAccounts/"
            r"[^/:]+@[^/:]+\.iam\.gserviceaccount\.com:generateAccessToken$"
        )
        if not re.fullmatch(pattern, value):
            raise ValueError(
                "GCP WIF service account impersonation URL must match "
                "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
                "SERVICE_ACCOUNT_EMAIL:generateAccessToken"
            )

        return value

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        secrets = []
        if self.gcp_service_account_key:
            secrets.append(("gcp_service_account_key", self.gcp_service_account_key))
        if self.gcp_oidc_signing_private_key:
            secrets.append(("gcp_oidc_signing_private_key", self.gcp_oidc_signing_private_key))
        return secrets

    @model_validator(mode="after")
    def validate_auth_method_configuration(self) -> "GCPIntegrationConfig":
        if self.gcp_auth_method == "service_account_key" and not self.gcp_service_account_key:
            raise ValueError("GCP service account key is required for service_account_key authentication")
        if self.gcp_auth_method == "workload_identity_federation_oidc" and not self.gcp_wif_pool_provider_audience:
            raise ValueError(
                "GCP Workload Identity pool provider audience is required for "
                "workload_identity_federation_oidc authentication"
            )
        return self


class AzureRMIntegrationConfig(BaseModel):
    client_id: str = Field(...)
    client_secret: EncryptedSecretStr = Field(...)
    tenant_id: str = Field(...)
    subscription_id: str = Field(...)
    integration_provider: Literal["azurerm"] = Field(default="azurerm", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("client_secret", self.client_secret)]


class AzureReposIntegrationConfig(BaseModel):
    azure_access_token: EncryptedSecretStr = Field(...)
    organization: str = Field(
        ...,
        frozen=True,
    )
    integration_provider: Literal["azure_devops"] = Field(default="azure_devops", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("azure_access_token", self.azure_access_token)]


class AzureReposSshIntegrationConfig(BaseModel):
    azure_ssh_private_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["azure_devops_ssh"] = Field(default="azure_devops_ssh", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("azure_ssh_private_key", self.azure_ssh_private_key)]


class MongoDBAtlasIntegrationConfig(BaseModel):
    mongodb_atlas_org_id: str = Field(...)
    mongodb_atlas_public_key: str = Field(...)
    mongodb_atlas_private_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["mongodb_atlas"] = Field(default="mongodb_atlas", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("mongodb_atlas_private_key", self.mongodb_atlas_private_key)]


class DatadogIntegrationConfig(BaseModel):
    datadog_api_url: str = Field(...)
    datadog_api_key: EncryptedSecretStr = Field(...)
    datadog_app_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["datadog"] = Field(default="datadog", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        secrets = []
        if self.datadog_api_key:
            secrets.append(("datadog_api_key", self.datadog_api_key))
        if self.datadog_app_key:
            secrets.append(("datadog_app_key", self.datadog_app_key))
        return secrets


class CloudflareIntegrationConfig(BaseModel):
    cloudflare_api_token: EncryptedSecretStr = Field(...)
    # optional; when set, account-owned API tokens are verified against this account and modules
    # can read it as var.cloudflare_account_id
    cloudflare_account_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    integration_provider: Literal["cloudflare"] = Field(default="cloudflare", frozen=True)

    @field_validator("cloudflare_account_id", mode="before")
    @classmethod
    def empty_account_id_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip().lower()
        return value or None

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("cloudflare_api_token", self.cloudflare_api_token)]


type AnthropicEffort = Literal["low", "medium", "high", "xhigh", "max"]


ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"


class AnthropicIntegrationConfig(BaseModel):
    anthropic_api_key: EncryptedSecretStr = Field(...)
    # model used for AI assist
    anthropic_model: str = Field(default=ANTHROPIC_DEFAULT_MODEL, min_length=1)
    anthropic_effort: AnthropicEffort = Field(default="medium")
    integration_provider: Literal["anthropic"] = Field(default="anthropic", frozen=True)

    @field_validator("anthropic_model", mode="before")
    @classmethod
    def strip_model(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip()
        return value or ANTHROPIC_DEFAULT_MODEL

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("anthropic_api_key", self.anthropic_api_key)]


class BedrockIntegrationConfig(BaseModel):
    """Claude models on Amazon Bedrock, for AI assist.

    Authenticates either through an existing ``aws`` cloud integration (``aws_integration_id``)
    or with its own AWS credentials (``aws_access_key_id`` + ``aws_secret_access_key``).
    """

    aws_region: str = Field(default="us-east-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d+$")
    aws_integration_id: uuid.UUID | None = Field(default=None)
    aws_access_key_id: str | None = Field(default=None)
    aws_secret_access_key: EncryptedSecretStr | None = Field(default=None)
    # model or inference profile ID used for AI assist; available models depend on the account and region,
    # so there is no default. Only listing the models (validation context "listing") may leave it empty.
    bedrock_model: str = Field(default="")
    integration_provider: Literal["bedrock"] = Field(default="bedrock", frozen=True)

    @field_validator("bedrock_model", mode="before")
    @classmethod
    def strip_model(cls, value: str | None) -> str:
        return value.strip() if isinstance(value, str) else ""

    @model_validator(mode="after")
    def validate_model(self, info: ValidationInfo) -> "BedrockIntegrationConfig":
        if not self.bedrock_model and not (info.context or {}).get("listing"):
            raise ValueError("A Bedrock model or inference profile ID is required")
        return self

    @model_validator(mode="after")
    def validate_auth_source(self) -> "BedrockIntegrationConfig":
        has_own_credentials = bool(self.aws_access_key_id or self.aws_secret_access_key)
        if self.aws_integration_id and has_own_credentials:
            raise ValueError("Use either an AWS integration or AWS credentials for Bedrock, not both")
        if not self.aws_integration_id and not (self.aws_access_key_id and self.aws_secret_access_key):
            raise ValueError("Bedrock requires an AWS integration or an AWS access key ID and secret access key")
        return self

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("aws_secret_access_key", self.aws_secret_access_key)] if self.aws_secret_access_key else []


type GeminiThinkingLevel = Literal["default", "minimal", "low", "medium", "high", "xhigh"]

# free tier and paid; gemini-4-neon and gemini-4-carbon need a paid project
GEMINI_DEFAULT_MODEL = "gemini-4-hydrogen"


class GeminiIntegrationConfig(BaseModel):
    """Google Gemini through the Gemini API, with a key from Google AI Studio."""

    gemini_api_key: EncryptedSecretStr = Field(...)
    # model used for AI assist
    gemini_model: str = Field(default=GEMINI_DEFAULT_MODEL, min_length=1)
    # "default" leaves the level to the model; not every model accepts every level
    gemini_thinking_level: GeminiThinkingLevel = Field(default="default")
    integration_provider: Literal["gemini"] = Field(default="gemini", frozen=True)

    @field_validator("gemini_model", mode="before")
    @classmethod
    def strip_model(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip().removeprefix("models/")
        return value or GEMINI_DEFAULT_MODEL

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("gemini_api_key", self.gemini_api_key)]


type LlamaCppReasoning = Literal["default", "off", "low", "medium", "high"]


class LlamaCppIntegrationConfig(BaseModel):
    """A self-hosted llama.cpp server (llama-server), through its OpenAI-compatible API."""

    # e.g. http://llama.internal:8080; a trailing /v1 is removed
    llamacpp_base_url: str = Field(..., min_length=1)
    # only when the server runs with --api-key
    llamacpp_api_key: EncryptedSecretStr | None = Field(default=None)
    # blank uses the model the server runs; a server in router mode needs one
    llamacpp_model: str = Field(default="")
    # "default" leaves it to the server and the chat template; "off" disables reasoning
    llamacpp_reasoning: LlamaCppReasoning = Field(default="default")
    # output tokens per model call; 0 leaves it to the server (until the context is full)
    llamacpp_max_tokens: int = Field(default=0, ge=0)
    llamacpp_verify_tls: bool = Field(default=True)
    integration_provider: Literal["llamacpp"] = Field(default="llamacpp", frozen=True)

    @field_validator("llamacpp_base_url", mode="before")
    @classmethod
    def normalize_base_url(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip().rstrip("/").removesuffix("/v1").rstrip("/")
            if not re.match(r"^https?://[^/\s]+", value):
                raise ValueError("The server URL must start with http:// or https://")
        return value

    @field_validator("llamacpp_model", mode="before")
    @classmethod
    def strip_model(cls, value: str | None) -> str:
        return value.strip() if isinstance(value, str) else ""

    @field_validator("llamacpp_api_key", mode="before")
    @classmethod
    def blank_key_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("llamacpp_api_key", self.llamacpp_api_key)] if self.llamacpp_api_key else []


class PostgreSQLIntegrationConfig(BaseModel):
    pg_host: str = Field(...)
    pg_port: int = Field(default=5432, ge=1, le=65535)
    pg_database: str = Field(...)
    # existing database used to create pg_database when it does not exist
    pg_maintenance_database: str = Field(default="postgres")
    pg_user: str = Field(...)
    pg_password: EncryptedSecretStr = Field(...)
    pg_sslmode: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] = Field(default="require")
    integration_provider: Literal["postgresql"] = Field(default="postgresql", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("pg_password", self.pg_password)]


class GithubIntegrationConfig(BaseModel):
    github_client_id: str | None = Field(default=None)
    github_client_secret: EncryptedSecretStr = Field(...)
    integration_provider: Literal["github"] = Field(default="github", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("github_client_secret", self.github_client_secret)] if self.github_client_secret else []


class GithubAppIntegrationConfig(BaseModel):
    github_auth_method: Literal["app"] = Field(default="app", frozen=True)
    github_app_id: str = Field(..., pattern=r"^\d+$")
    github_app_installation_id: str = Field(..., pattern=r"^\d+$")
    github_app_private_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["github"] = Field(default="github", frozen=True)

    @field_validator("github_app_id", "github_app_installation_id", mode="before")
    @classmethod
    def normalize_app_ids(cls, value: object) -> object:
        if isinstance(value, int):
            return str(value)
        if isinstance(value, str):
            return value.strip()
        return value

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("github_app_private_key", self.github_app_private_key)]


def github_auth_method(value: Any) -> str:
    if isinstance(value, dict):
        return "app" if value.get("github_auth_method") == "app" else "token"
    return "app" if isinstance(value, GithubAppIntegrationConfig) else "token"


GithubConfigType = Annotated[
    Annotated[GithubIntegrationConfig, Tag("token")] | Annotated[GithubAppIntegrationConfig, Tag("app")],
    Discriminator(github_auth_method),
]


class GithubSshIntegrationConfig(BaseModel):
    github_ssh_private_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["github_ssh"] = Field(default="github_ssh", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("github_ssh_private_key", self.github_ssh_private_key)] if self.github_ssh_private_key else []


class GitLabIntegrationConfig(BaseModel):
    gitlab_server_url: str = Field(default="https://gitlab.com")
    gitlab_token: EncryptedSecretStr = Field(...)
    integration_provider: Literal["gitlab"] = Field(default="gitlab", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("gitlab_token", self.gitlab_token)] if self.gitlab_token else []


class BitbucketIntegrationConfig(BaseModel):
    bitbucket_user: EmailStr = Field(...)
    bitbucket_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["bitbucket"] = Field(default="bitbucket", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("bitbucket_key", self.bitbucket_key)] if self.bitbucket_key else []


class BitbucketSshIntegrationConfig(BaseModel):
    bitbucket_ssh_private_key: EncryptedSecretStr = Field(...)
    integration_provider: Literal["bitbucket_ssh"] = Field(default="bitbucket_ssh", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("bitbucket_ssh_private_key", self.bitbucket_ssh_private_key)] if self.bitbucket_ssh_private_key else []


class GitPublicIntegrationConfig(BaseModel):
    integration_provider: Literal["git_public"] = Field(default="git_public", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return []


class SlackIntegrationConfig(BaseModel):
    slack_bot_token: EncryptedSecretStr = Field(...)
    integration_provider: Literal["slack"] = Field(default="slack", frozen=True)

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("slack_bot_token", self.slack_bot_token)] if self.slack_bot_token else []


class AWSECRIntegrationConfig(BaseModel):
    """Amazon ECR private registry.

    Authenticates either through an existing ``aws`` cloud integration (``aws_integration_id``)
    or with its own AWS credentials (``aws_access_key_id`` + ``aws_secret_access_key``).
    """

    aws_account: str = Field(..., pattern=r"^\d{12}$")
    aws_region: str = Field(default="us-east-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d+$")
    aws_integration_id: uuid.UUID | None = Field(default=None)
    aws_access_key_id: str | None = Field(default=None)
    aws_secret_access_key: EncryptedSecretStr | None = Field(default=None)
    aws_assumed_role_name: str | None = Field(default=None)
    aws_session_duration: int | None = Field(default=3600)
    aws_partition: str | None = Field(default=None)
    integration_provider: Literal["aws_ecr"] = Field(default="aws_ecr", frozen=True)

    @model_validator(mode="after")
    def validate_auth_source(self) -> "AWSECRIntegrationConfig":
        has_own_credentials = bool(self.aws_access_key_id or self.aws_secret_access_key)
        if self.aws_integration_id and has_own_credentials:
            raise ValueError("Use either an AWS integration or AWS credentials for ECR, not both")
        if not self.aws_integration_id and not (self.aws_access_key_id and self.aws_secret_access_key):
            raise ValueError("ECR requires an AWS integration or an AWS access key ID and secret access key")
        return self

    @property
    def registry_host(self) -> str:
        return self.registry_host_for_partition(self.aws_partition)

    def registry_host_for_partition(self, aws_partition: str | None) -> str:
        suffix = "amazonaws.com.cn" if (aws_partition or "").strip() == "aws-cn" else "amazonaws.com"
        return f"{self.aws_account}.dkr.ecr.{self.aws_region}.{suffix}"

    def get_secrets(self) -> list[tuple[str, EncryptedSecretStr]]:
        return [("aws_secret_access_key", self.aws_secret_access_key)] if self.aws_secret_access_key else []


type IntegrationConfigType = Annotated[
    AWSIntegrationConfig
    | GCPIntegrationConfig
    | AzureRMIntegrationConfig
    | AzureReposIntegrationConfig
    | AzureReposSshIntegrationConfig
    | MongoDBAtlasIntegrationConfig
    | GithubConfigType
    | GithubSshIntegrationConfig
    | GitLabIntegrationConfig
    | BitbucketIntegrationConfig
    | BitbucketSshIntegrationConfig
    | DatadogIntegrationConfig
    | CloudflareIntegrationConfig
    | PostgreSQLIntegrationConfig
    | GitPublicIntegrationConfig
    | SlackIntegrationConfig
    | AWSECRIntegrationConfig
    | AnthropicIntegrationConfig
    | BedrockIntegrationConfig
    | GeminiIntegrationConfig
    | LlamaCppIntegrationConfig,
    Field(discriminator="integration_provider"),
]


class IntegrationResponse(BaseModel):
    id: uuid.UUID = Field(...)

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), frozen=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: Literal[
        ModelStatus.ENABLED,
        ModelStatus.DISABLED,
    ] = Field(default=ModelStatus.ENABLED)

    revision_number: int = Field(default=1)
    creator: UserShort = Field()

    name: str = Field(...)
    description: str = Field(default="")
    integration_type: IntegrationType = Field(..., frozen=True)
    integration_provider: IntegrationProviderType = Field(..., frozen=True)
    labels: list[str] = Field(default_factory=list)
    configuration: IntegrationConfigType = Field(...)

    model_config = ConfigDict(
        from_attributes=True,
    )

    @computed_field
    def _entity_name(self) -> str:
        return "integration"


class IntegrationCreate(BaseModel):
    name: str = Field(...)
    description: str = Field(default="")
    integration_type: IntegrationType = Field(..., frozen=True)
    integration_provider: IntegrationProviderType = Field(..., frozen=True)
    labels: list[str] = Field(default_factory=list)
    configuration: IntegrationConfigType = Field(...)

    @field_validator("integration_provider")
    @classmethod
    def validate_name_and_integration_provider(cls, value: str) -> str:
        pattern = r"[a-zA-Z0-9_-]+"
        if not re.fullmatch(pattern, value):
            raise ValueError(f"field has to match pattern {pattern}")
        return value.lower()

    @model_validator(mode="after")
    def validate_provider_consistency(self) -> "IntegrationCreate":
        """
        Ensures the integration_provider field in the configuration object
        matches the top-level integration_provider field.
        """
        # Access the already validated fields
        config_provider = self.configuration.integration_provider
        root_provider = self.integration_provider

        if config_provider != root_provider:
            raise ValueError(
                f"Configuration provider '{config_provider}' must match the integration provider '{root_provider}'."
            )
        return self


class IntegrationUpdate(BaseModel):
    name: str | None = Field(default=None)
    description: str | None = Field(default=None)
    labels: list[str] | None = Field(default=None)
    configuration: IntegrationConfigType | None = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def at_least_one_field_present(cls, values):
        if not isinstance(values, dict):
            return values
        if not any(values.get(field) not in (None,) for field in IntegrationUpdate.model_fields):
            raise ValueError("At least one field must be provided in Integration update.")
        return values


class IntegrationShort(BaseModel):
    id: uuid.UUID
    name: str
    integration_provider: IntegrationProviderType = Field(..., frozen=True)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "integration"


class IntegrationValidationRequest(BaseModel):
    integration_type: IntegrationType = Field(..., frozen=True)
    integration_provider: IntegrationProviderType = Field(..., frozen=True)
    configuration: IntegrationConfigType = Field(...)

    @computed_field
    def _entity_name(self) -> str:
        return "integration_validation_request"


class IntegrationValidationResponse(BaseModel):
    is_valid: bool = Field(default=False)
    message: str | None = Field(default=None)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "integration_validation_response"
