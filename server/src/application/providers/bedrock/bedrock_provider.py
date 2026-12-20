import logging
from collections.abc import AsyncIterator
from typing import Any, override

import anthropic
import botocore.exceptions
from aiobotocore.session import get_session

from application.integrations.schema import AWSIntegrationConfig, BedrockIntegrationConfig
from application.providers.anthropic.anthropic_mapping import to_anthropic_messages, to_anthropic_tool
from application.providers.anthropic.anthropic_provider import run_stream
from application.providers.aws.aws_provider import AwsAuthentication
from core.adapters.ai_types import AIModelInfo, AIProviderError, AIStreamEvent, AITurnRequest
from core.adapters.provider_adapters import AIProviderAdapter, IntegrationProvider
from core.custom_entity_log_controller import EntityLogger
from core.errors import CannotProceed, CloudWrongCredentials

PROVIDER_NAME = "bedrock"
SERVICE_NAME = "Amazon Bedrock"
CACHE_CONTROL = {"type": "ephemeral"}

log = logging.getLogger("bedrock_provider")


class BedrockProvider(IntegrationProvider, AIProviderAdapter):
    """Claude models on Amazon Bedrock, for AI assist.

    AWS credentials come either from a linked ``aws`` integration, whose configuration the caller
    resolves and passes as ``aws_configuration``, or from the Bedrock configuration itself.
    """

    __integration_provider_name__: str = PROVIDER_NAME
    __integration_provider_type__: str = "ai"
    logger: logging.Logger | EntityLogger = log

    def __init__(self, logger: EntityLogger | None = None, **kwargs: Any) -> None:
        self.logger = logger if logger else log

        config = kwargs.get("configuration")
        if not config:
            raise ValueError("Configuration is required for BedrockProvider")
        # the model is checked when the integration is saved; listing models runs before one is chosen
        self.configuration: BedrockIntegrationConfig = BedrockIntegrationConfig.model_validate(
            config, context={"listing": True}
        )
        self.environment_variables: dict[str, str] = kwargs.get("environment_variables", {})
        # only the chat call needs the linked integration; reading the model does not
        self._aws_configuration: AWSIntegrationConfig | None = kwargs.get("aws_configuration")
        self._client: anthropic.AsyncAnthropicBedrock | None = None
        self._credentials: dict[str, str | None] = {}

    @property
    def client(self) -> anthropic.AsyncAnthropicBedrock:
        if self._client is None:
            raise RuntimeError("BedrockProvider is not authenticated")
        return self._client

    @property
    @override
    def default_model(self) -> str:
        return self.configuration.bedrock_model

    async def _load_credentials(self) -> dict[str, str | None]:
        if self.configuration.aws_integration_id:
            if self._aws_configuration is None:
                raise CannotProceed(
                    f"AWS integration {self.configuration.aws_integration_id} linked to Bedrock was not resolved"
                )
            aws_authentication = AwsAuthentication(logger=self.logger, configuration=self._aws_configuration)  # pyright: ignore[reportArgumentType]
            await aws_authentication.get_account_session()
            env = aws_authentication.environment_variables
            return {
                "access_key": env["AWS_ACCESS_KEY_ID"],
                "secret_key": env["AWS_SECRET_ACCESS_KEY"],
                "session_token": env.get("AWS_SESSION_TOKEN"),
            }
        secret = self.configuration.aws_secret_access_key
        return {
            "access_key": self.configuration.aws_access_key_id,
            "secret_key": secret.get_decrypted_value() if secret else None,
            "session_token": None,
        }

    @override
    async def authenticate(self, **kwargs: Any) -> None:
        self._credentials = await self._load_credentials()
        self._client = anthropic.AsyncAnthropicBedrock(
            aws_access_key=self._credentials["access_key"],
            aws_secret_key=self._credentials["secret_key"],
            aws_session_token=self._credentials["session_token"],
            aws_region=self.configuration.aws_region,
            max_retries=2,
        )

    @override
    async def get_api_client(self) -> anthropic.AsyncAnthropicBedrock:
        return self.client

    @override
    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.close()

    def _bedrock_client(self) -> Any:
        """Control-plane client (model catalogue), not the runtime client that invokes models."""
        return get_session().create_client(
            "bedrock",
            region_name=self.configuration.aws_region,
            aws_access_key_id=self._credentials.get("access_key"),
            aws_secret_access_key=self._credentials.get("secret_key"),
            aws_session_token=self._credentials.get("session_token"),
        )

    @override
    async def is_valid(self) -> bool:
        # checks the credentials and the Bedrock permission without spending tokens
        try:
            async with self._bedrock_client() as bedrock:
                _ = await bedrock.list_foundation_models(byProvider="Anthropic")
        except botocore.exceptions.ClientError as e:
            raise CloudWrongCredentials(
                "Failed to validate the Amazon Bedrock connection.",
                metadata=[{"cloud_message": str(e)}],
            ) from e
        except botocore.exceptions.BotoCoreError as e:
            raise CloudWrongCredentials("Could not reach Amazon Bedrock.", metadata=[{"cloud_message": str(e)}]) from e
        return True

    @override
    async def list_models(self) -> list[AIModelInfo]:
        """Claude inference profiles and on-demand models of the region."""
        models: dict[str, AIModelInfo] = {}
        try:
            async with self._bedrock_client() as bedrock:
                token: str | None = None
                while True:
                    page: dict[str, Any] = await bedrock.list_inference_profiles(
                        typeEquals="SYSTEM_DEFINED", maxResults=1000, **({"nextToken": token} if token else {})
                    )
                    for profile in page.get("inferenceProfileSummaries", []):
                        profile_id: str = profile["inferenceProfileId"]
                        if "anthropic." in profile_id and profile.get("status", "ACTIVE") == "ACTIVE":
                            models[profile_id] = AIModelInfo(
                                id=profile_id, display_name=profile.get("inferenceProfileName")
                            )
                    token = page.get("nextToken")
                    if not token:
                        break
                catalogue: dict[str, Any] = await bedrock.list_foundation_models(
                    byProvider="Anthropic", byOutputModality="TEXT", byInferenceType="ON_DEMAND"
                )
                for summary in catalogue.get("modelSummaries", []):
                    model_id: str = summary["modelId"]
                    models.setdefault(model_id, AIModelInfo(id=model_id, display_name=summary.get("modelName")))
        except botocore.exceptions.ClientError as e:
            raise AIProviderError(f"Could not list Bedrock models: {e}", "permission", False) from e
        except botocore.exceptions.BotoCoreError as e:
            raise AIProviderError(f"Could not reach {SERVICE_NAME}: {e}", "connection", True) from e
        return sorted(models.values(), key=lambda model: model.id)

    def build_request(self, request: AITurnRequest) -> dict[str, Any]:
        messages = to_anthropic_messages(request.messages)
        if messages:
            # a breakpoint on the last block caches the tools, system prompt and history before it;
            # copied, because the blocks of replayed turns are the stored ones
            last = messages[-1]
            last["content"] = [*last["content"][:-1], {**last["content"][-1], "cache_control": CACHE_CONTROL}]
        params: dict[str, Any] = {
            "model": request.model or self.default_model,
            "max_tokens": request.max_tokens,
            "system": [{"type": "text", "text": request.system, "cache_control": CACHE_CONTROL}],
            "messages": messages,
        }
        if request.tools:
            # an administrator can turn every tool off; `tool_choice` is only accepted with tools
            params["tools"] = [to_anthropic_tool(spec) for spec in request.tools]
            params["tool_choice"] = {"type": "auto"}
        return params

    @override
    async def stream_turn(self, request: AITurnRequest) -> AsyncIterator[AIStreamEvent]:
        params = self.build_request(request)
        async for event in run_stream(
            lambda: self.client.messages.stream(**params),
            request.max_json_retries,
            PROVIDER_NAME,
            self.logger,
            SERVICE_NAME,
        ):
            yield event
