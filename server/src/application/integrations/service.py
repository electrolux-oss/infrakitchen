import json
import logging
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter

from core.models.encrypted_secret import EncryptedSecretStr
from core.adapters.ai_types import AIModelInfo
from core.adapters.functions import get_integration_adapter, list_ai_models
from core.adapters.provider_adapters import ai_provider_names
from application.providers.gcp import gcp_oidc
from application.integrations.schema import (
    AWSECRIntegrationConfig,
    AWSIntegrationConfig,
    BedrockIntegrationConfig,
    GCPIntegrationConfig,
    IntegrationConfigType,
    LlamaCppIntegrationConfig,
    PostgreSQLIntegrationConfig,
)
from application.providers.postgresql import PostgresqlProvider
from core.audit_logs.handler import AuditLogHandler
from core.base_models import PatchBodyModel
from core.constants import ModelStatus
from core.database import FieldSpec
from core.constants.model import ModelActions
from core.database import to_dict
from core.errors import AccessDenied, CloudWrongCredentials, DependencyError, EntityNotFound, EntityWrongState
from core.permissions.schema import EntityPolicyCreate
from core.permissions.service import PermissionService
from core.revisions.handler import RevisionHandler
from core.users.functions import require_entity_write_access, user_has_access_to_entity, user_is_super_admin
from core.users.model import UserDTO
from core.utils.event_sender import EventSender
from core.utils.model_tools import has_field_changes, model_db_dump
from .crud import IntegrationCRUD
from .functions import get_integration_actions
from .model import Integration, IntegrationDTO
from .schema import (
    IntegrationCreate,
    IntegrationResponse,
    IntegrationUpdate,
    IntegrationValidationResponse,
)
from ..utils.constants import MASKED_VALUE

logger = logging.getLogger(__name__)


def _secret_destination(config: Any) -> str | None:
    """Where an AI integration sends its key: the llama.cpp server URL. The other providers have fixed URLs."""
    return config.llamacpp_base_url if isinstance(config, LlamaCppIntegrationConfig) else None


class IntegrationService:
    """
    IntegrationService implements all required business-logic. It uses additional services and utils as helpers
    e.g. IntegrationCRUD for crud operations, RevisionHandler for handling revisions, EventSender to send an event, etc
    """

    def __init__(
        self,
        crud: IntegrationCRUD,
        revision_handler: RevisionHandler,
        event_sender: EventSender,
        audit_log_handler: AuditLogHandler,
        permission_service: PermissionService,
    ):
        self.crud: IntegrationCRUD = crud
        self.revision_handler: RevisionHandler = revision_handler
        self.event_sender: EventSender = event_sender
        self.audit_log_handler: AuditLogHandler = audit_log_handler
        self.permission_service: PermissionService = permission_service

    async def get_dto_by_id(self, integration_id: str | UUID) -> IntegrationDTO | None:
        integration = await self.crud.get_by_id(integration_id)
        if integration is None:
            return None
        return IntegrationDTO.model_validate(integration)

    async def get_by_id(self, integration_id: str | UUID) -> IntegrationResponse | None:
        integration = await self.crud.get_by_id(integration_id)
        if integration is None:
            return None
        return IntegrationResponse.model_validate(integration)

    async def get_all(self, **kwargs) -> list[IntegrationResponse]:
        integrations = await self.crud.get_all(**kwargs)
        return [IntegrationResponse.model_validate(integration) for integration in integrations]

    async def get_all_dto(self, **kwargs) -> list[IntegrationDTO]:
        integrations = await self.crud.get_all(**kwargs)
        return [IntegrationDTO.model_validate(integration) for integration in integrations]

    async def query_by_id(self, integration_id: str | UUID, fields: FieldSpec | None = None) -> Integration | None:
        """Return the ORM model directly, with optimized loading based on requested fields."""
        return await self.crud.get_by_id(integration_id, fields=fields)

    async def query_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
        restrict_ids: set[str] | None = None,
    ) -> list[Integration]:
        """Return ORM models directly, with optimized loading based on requested fields."""
        return await self.crud.get_all(filter=filter, range=range, sort=sort, fields=fields, restrict_ids=restrict_ids)

    async def count(self, filter: dict[str, Any] | None = None, restrict_ids: set[str] | None = None) -> int:
        return await self.crud.count(filter=filter, restrict_ids=restrict_ids)

    async def create_integration(self, integration: IntegrationCreate, requester: UserDTO) -> Integration:
        """
        Create a new integration and return the ORM model.
        :param integration: IntegrationCreate to create
        :param requester: User who creates the integration
        :return: Created integration ORM model
        """
        cloud_providers = ["aws", "azurerm", "gcp", "mongodb_atlas", "datadog", "cloudflare", "postgresql"]
        source_code_providers = [
            "github",
            "gitlab",
            "bitbucket",
            "azure_devops",
            "azure_devops_ssh",
            "github_ssh",
            "bitbucket_ssh",
            "git_public",
        ]
        notification_providers = ["slack"]
        container_registry_providers = ["aws_ecr"]
        await self.ensure_aws_service_account_allowed(getattr(integration, "configuration", None), requester)
        # the registered AIProviderAdapters, as AI assist and the model list use them
        ai_providers = ai_provider_names()
        if integration.integration_type == "cloud":
            if integration.integration_provider not in cloud_providers:
                raise ValueError(f"Invalid integration provider, must be one of {', '.join(cloud_providers)}")
        elif integration.integration_type == "git":
            if integration.integration_provider not in source_code_providers:
                raise ValueError(f"Invalid integration provider, must be one of {', '.join(source_code_providers)}")
        elif integration.integration_type == "notification":
            if integration.integration_provider not in notification_providers:
                raise ValueError(f"Invalid integration provider, must be one of {', '.join(notification_providers)}")
        elif integration.integration_type == "container_registry":
            if integration.integration_provider not in container_registry_providers:
                raise ValueError(
                    f"Invalid integration provider, must be one of {', '.join(container_registry_providers)}"
                )
        elif integration.integration_type == "ai":
            if integration.integration_provider not in ai_providers:
                raise ValueError(f"Invalid integration provider, must be one of {', '.join(ai_providers)}")

        _ = await self.resolve_linked_aws_configuration(getattr(integration, "configuration", None), requester)
        self._ensure_gcp_oidc_signing_material(getattr(integration, "configuration", None))
        await self._ensure_postgresql_database(getattr(integration, "configuration", None))
        body = model_db_dump(integration)
        body["created_by"] = requester.id
        new_integration = await self.crud.create(body)
        new_integration.status = ModelStatus.ENABLED
        result = await self.crud.get_by_id(new_integration.id)

        if not result:
            raise EntityNotFound("Integration not found after creation")

        await self.revision_handler.handle_revision(new_integration)
        await self.audit_log_handler.create_log(
            new_integration.id, requester.id, ModelActions.CREATE, revision_number=new_integration.revision_number
        )
        response = IntegrationResponse.model_validate(result)
        await self.event_sender.send_event(response, ModelActions.CREATE)
        await self.permission_service.create_entity_policy(
            EntityPolicyCreate(
                user_id=requester.id,
                entity_id=new_integration.id,
                entity_name="integration",
                action="admin",
            ),
            requester=requester,
            reload_permission=False,
        )
        await self.permission_service.casbin_enforcer.send_reload_event()
        return result

    async def update_integration(
        self, integration_id: str, integration: IntegrationUpdate, requester: UserDTO
    ) -> Integration:
        """
        Update an existing integration and return the ORM model.
        :param integration_id: ID of the integration to update
        :param integration: Integration to update
        :param requester: User who updates the integration
        :return: Updated integration ORM model
        """
        existing_integration = await self.crud.get_by_id(integration_id)

        if not existing_integration:
            raise EntityNotFound("Integration not found")

        await self.ensure_aws_service_account_allowed(integration.configuration, requester)
        # Switching an integration away from the pod service account is an edit of it too.
        await self.ensure_aws_service_account_allowed(
            IntegrationDTO.model_validate(existing_integration).configuration, requester
        )

        self.revision_handler.original_entity_instance_dump = to_dict(existing_integration)

        self.validate_configuration(integration_update=integration, existing_integration=existing_integration)
        _ = await self.resolve_linked_aws_configuration(integration.configuration, requester)
        self._validate_postgresql_database_unchanged(integration.configuration, existing_integration)
        self._carry_over_gcp_oidc_signing_material(integration, existing_integration)
        self._ensure_gcp_oidc_signing_material(integration.configuration)
        body = model_db_dump(integration, exclude_defaults=True, exclude_none=True)

        # configuration is a replacement JSON object – it must be serialized in
        # full (including discriminator/default fields like integration_provider,
        # aws_default_region, etc.) so the stored value stays valid.  The
        # exclude_defaults used above strips those nested defaults, so
        # re-serialize configuration without that flag when it was provided.
        if integration.configuration is not None:
            body["configuration"] = model_db_dump(integration.configuration)

        if not has_field_changes(body, existing_integration):
            raise ValueError("No changes detected; the integration is already up to date.")

        await self.crud.update(existing_integration, body)

        await self.revision_handler.handle_revision(existing_integration)
        await self.audit_log_handler.create_log(
            existing_integration.id,
            requester.id,
            ModelActions.UPDATE,
            revision_number=existing_integration.revision_number,
        )
        await self.crud.refresh(existing_integration)
        response = IntegrationResponse.model_validate(existing_integration)
        await self.event_sender.send_event(response, ModelActions.UPDATE)
        return existing_integration

    async def patch_action(self, integration_id: str, body: PatchBodyModel, requester: UserDTO) -> Integration:
        """
        Patch an existing integration and return the ORM model.
        :param integration_id: ID of the integration to patch
        :param body: PatchBodyModel to patch
        :param requester: User who patches the integration
        :return: Patched integration ORM instance
        """
        existing_integration = await self.crud.get_by_id(integration_id)
        if not existing_integration:
            raise EntityNotFound("Integration not found")

        await self.audit_log_handler.create_log(
            existing_integration.id, requester.id, body.action, revision_number=existing_integration.revision_number
        )
        match body.action:
            case ModelActions.DISABLE:
                existing_integration.status = ModelStatus.DISABLED
            case ModelActions.ENABLE:
                if existing_integration.status == ModelStatus.DISABLED:
                    existing_integration.status = ModelStatus.ENABLED
                else:
                    raise EntityWrongState("Integration is already enabled")
            case _:
                raise ValueError(f"Action {body.action} is not supported")

        response = IntegrationResponse.model_validate(existing_integration)
        await self.event_sender.send_event(response, body.action)
        return existing_integration

    async def delete(self, integration_id: str, requester: UserDTO) -> None:
        existing_integration = await self.crud.get_by_id(integration_id)
        if not existing_integration:
            raise EntityNotFound("Integration not found")

        if existing_integration.status == ModelStatus.ENABLED:
            raise EntityWrongState("Integration must be disabled before deletion")

        if await self.crud.is_cost_source(existing_integration.id):
            raise EntityWrongState(
                "Integration is a cost source: remove it on the Costs page first, which deletes its synced costs"
            )

        dependencies = await self.crud.get_dependencies(existing_integration)
        dependencies_to_raise = []
        if dependencies:
            for dependency in dependencies:
                dependencies_to_raise.append(
                    {
                        "id": dependency.id,
                        "name": dependency.name,
                        "entityName": dependency.type,
                    }
                )

        if dependencies_to_raise:
            raise DependencyError(
                message=f"Cannot delete integration, it is used by {len(dependencies_to_raise)} entities",
                metadata=dependencies_to_raise,
            )

        await self.audit_log_handler.create_log(integration_id, requester.id, ModelActions.DELETE)
        await self.revision_handler.delete_revisions(integration_id)
        await self.permission_service.delete_entity_permissions("integration", integration_id)
        await self.crud.delete(existing_integration)

    async def get_actions(self, integration_id: str, requester: UserDTO) -> list[str]:
        """
        Get all actions available for the integration.
        :param integration_id: ID of the integration
        :return: List of actions
        """
        integration = await self.crud.get_by_id(integration_id, fields={"status": None})
        if not integration:
            raise EntityNotFound("Integration not found")
        return await get_integration_actions(requester, integration_id, integration.status)

    def validate_configuration(self, integration_update: IntegrationUpdate, existing_integration: Integration) -> None:
        if not integration_update.configuration:
            return
        self._restore_masked_secrets(integration_update.configuration, existing_integration, integration_update.name)

    @staticmethod
    def _restore_masked_secrets(config: Any, existing_integration: Integration, name: str | None) -> None:
        """Secrets the form sends back masked (how it shows saved ones) keep their saved value."""
        existing_secrets = IntegrationDTO.model_validate(existing_integration).configuration.get_secrets()
        new_secret_names = {secret_name for secret_name, _ in config.get_secrets()}

        for secret_name, existing_secret_value in existing_secrets:
            if secret_name not in new_secret_names:
                continue

            new_secret_value: EncryptedSecretStr | None = getattr(config, secret_name, None)
            if new_secret_value is None:
                raise ValueError(f"Secret field '{secret_name}' is required for integration '{name}'")

            if MASKED_VALUE in new_secret_value.get_decrypted_value():
                setattr(config, secret_name, existing_secret_value)

    async def resolve_linked_aws_configuration(
        self, config: Any, requester: UserDTO | None = None
    ) -> AWSIntegrationConfig | None:
        """Return the configuration of the AWS integration an ECR registry or Bedrock integration authenticates through.

        Returns None when the configuration is not linked to an AWS integration.
        With a requester, the requester must have write access to the linked integration: the registry
        hands out tokens with all of its permissions, and Bedrock acts with its IAM role.
        """
        if not isinstance(config, (AWSECRIntegrationConfig, BedrockIntegrationConfig)) or not config.aws_integration_id:
            return None

        aws_integration = await self.crud.get_by_id(config.aws_integration_id)
        if not aws_integration or aws_integration.integration_provider != "aws":
            raise ValueError(f"AWS integration {config.aws_integration_id} not found")
        if requester and not await user_has_access_to_entity(
            requester, config.aws_integration_id, action="read", entity_name="integration"
        ):
            raise ValueError(f"AWS integration {config.aws_integration_id} not found")
        if requester:
            await require_entity_write_access(requester, "integration", [config.aws_integration_id])

        aws_configuration = IntegrationDTO.model_validate(aws_integration).configuration
        if not isinstance(aws_configuration, AWSIntegrationConfig):
            raise ValueError(f"Integration {config.aws_integration_id} is not an AWS integration")
        return aws_configuration

    @staticmethod
    async def ensure_aws_service_account_allowed(configuration: Any, requester: UserDTO) -> None:
        """AWS integrations using the pod service account act with InfraKitchen's own IAM role,
        so only super admins may create, change or test them."""
        if not isinstance(configuration, AWSIntegrationConfig):
            return
        if configuration.aws_auth_method != "service_account":
            return
        if not await user_is_super_admin(requester):
            raise AccessDenied("Only super admins can use the pod service account for AWS integrations")

    async def validate(
        self,
        integration_config: Any,
        integration_provider: str,
        integration_id: str | UUID | None = None,
        requester: UserDTO | None = None,
    ) -> IntegrationValidationResponse:
        provider_adapter_instance = None
        try:
            adapter_kwargs: dict[str, Any] = {}
            aws_configuration = await self.resolve_linked_aws_configuration(integration_config, requester)
            if aws_configuration:
                adapter_kwargs["aws_configuration"] = aws_configuration
            provider_adapter_instance = await get_integration_adapter(
                integration_provider, integration_config, integration_id=integration_id, **adapter_kwargs
            )
            await provider_adapter_instance.authenticate()
            integration_is_valid = await provider_adapter_instance.is_valid()
            message = "Validation successful" if integration_is_valid else "Validation failed"
        except CloudWrongCredentials as e:
            raise e
        except Exception as e:
            logger.error(f"Unexpected error during connection validation: {e}", exc_info=True)
            integration_is_valid = False
            message = f"Unexpected error: {str(e)}"
        finally:
            if provider_adapter_instance is not None:
                try:
                    await provider_adapter_instance.aclose()
                except Exception as e:
                    logger.warning(f"Could not close the {integration_provider} client: {e}")
        return IntegrationValidationResponse(is_valid=integration_is_valid, message=message)

    async def list_ai_models(
        self,
        integration_provider: str,
        configuration: dict[str, Any],
        existing_integration_id: str | UUID | None = None,
        requester: UserDTO | None = None,
    ) -> list[AIModelInfo]:
        """Models an AI integration's credentials can use, for picking one in the form.

        The configuration may be unsaved. With an existing integration, a secret the form shows
        masked is taken from the saved configuration.
        """
        if integration_provider not in ai_provider_names():
            raise ValueError(f"{integration_provider} is not an AI provider")
        config = TypeAdapter(IntegrationConfigType).validate_python(
            {**configuration, "integration_provider": integration_provider}, context={"listing": True}
        )
        if existing_integration_id is not None:
            existing = await self.crud.get_by_id(existing_integration_id)
            if existing is None:
                raise EntityNotFound("Integration not found")
            if existing.integration_provider != integration_provider:
                raise ValueError("The integration provider cannot change")
            masked = any(MASKED_VALUE in value.get_decrypted_value() for _, value in config.get_secrets())
            saved_config = IntegrationDTO.model_validate(existing).configuration
            if masked and _secret_destination(config) != _secret_destination(saved_config):
                # the saved key is only sent where the saved integration sends it
                raise ValueError("The server URL changed: enter the API key again to list its models")
            self._restore_masked_secrets(config, existing, existing.name)

        adapter_kwargs: dict[str, Any] = {}
        aws_configuration = await self.resolve_linked_aws_configuration(config, requester)
        if aws_configuration:
            adapter_kwargs["aws_configuration"] = aws_configuration
        return await list_ai_models(integration_provider, config, **adapter_kwargs)

    # PostgreSQL: one integration owns one database, created on integration creation
    @staticmethod
    def _postgresql_database_key(config: dict[str, Any]) -> tuple[str, int, str]:
        return (str(config.get("pg_host", "")).lower(), int(config.get("pg_port", 5432)), config.get("pg_database", ""))

    async def _ensure_postgresql_database(self, config: Any) -> None:
        if not isinstance(config, PostgreSQLIntegrationConfig):
            return
        database_key = self._postgresql_database_key(config.model_dump())
        for other in await self.crud.get_all(filter={"integration_provider": "postgresql"}):
            if self._postgresql_database_key(other.configuration) == database_key:
                raise ValueError(
                    f"Database {config.pg_database} on {config.pg_host}:{config.pg_port} "
                    f"is already used by integration {other.name}"
                )
        _ = await PostgresqlProvider(configuration=config).ensure_database()

    def _validate_postgresql_database_unchanged(self, config: Any, existing_integration: Integration) -> None:
        if not isinstance(config, PostgreSQLIntegrationConfig):
            return
        if self._postgresql_database_key(config.model_dump()) != self._postgresql_database_key(
            existing_integration.configuration
        ):
            raise ValueError("PostgreSQL host, port and database cannot be changed, create a new integration instead")

    # GCP OIDC signing keypair handling: generate on creation, preserve on update
    @staticmethod
    def _ensure_gcp_oidc_signing_material(config: Any) -> None:
        """Generate a per-integration OIDC signing keypair when needed.

        For GCP integrations using the ``workload_identity_federation_oidc`` auth method, a private
        signing key (encrypted) and its public JWK are required. When they are missing (new
        integration, or switching into OIDC mode) a fresh RSA keypair is generated in place on the
        config. Existing keys are preserved.
        """
        if not isinstance(config, GCPIntegrationConfig):
            return
        if config.gcp_auth_method != "workload_identity_federation_oidc":
            return
        if config.gcp_oidc_signing_private_key and config.gcp_oidc_signing_public_jwk:
            return

        private_pem, public_jwk = gcp_oidc.generate_signing_keypair()
        config.gcp_oidc_signing_private_key = EncryptedSecretStr(private_pem)
        config.gcp_oidc_signing_public_jwk = json.dumps(public_jwk)

    @staticmethod
    def _carry_over_gcp_oidc_signing_material(
        integration_update: IntegrationUpdate, existing_integration: Integration
    ) -> None:
        """Preserve an existing GCP OIDC keypair across updates.

        The private signing key is never sent back by the frontend, so when an integration stays in
        (or is edited while in) OIDC mode we copy the previously generated keypair from the stored
        config instead of regenerating it (which would invalidate the published JWKS).
        """
        new_config = integration_update.configuration
        if not isinstance(new_config, GCPIntegrationConfig):
            return
        if new_config.gcp_auth_method != "workload_identity_federation_oidc":
            return
        if new_config.gcp_oidc_signing_private_key and new_config.gcp_oidc_signing_public_jwk:
            return

        existing_config = IntegrationDTO.model_validate(existing_integration).configuration
        if not isinstance(existing_config, GCPIntegrationConfig):
            return
        if existing_config.gcp_oidc_signing_private_key and existing_config.gcp_oidc_signing_public_jwk:
            new_config.gcp_oidc_signing_private_key = existing_config.gcp_oidc_signing_private_key
            new_config.gcp_oidc_signing_public_jwk = existing_config.gcp_oidc_signing_public_jwk
