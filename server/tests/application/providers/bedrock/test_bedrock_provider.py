from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import botocore.exceptions
import pytest
from pydantic import ValidationError

from application.integrations.schema import AWSIntegrationConfig, BedrockIntegrationConfig
from application.providers.bedrock.bedrock_provider import BedrockProvider
from core import EncryptedSecretStr
from core.adapters.ai_types import AIMessage, AITextBlock, AITurnRequest
from core.errors import CannotProceed, CloudWrongCredentials

OWN_CREDENTIALS = {"aws_access_key_id": "AKIA-test", "aws_secret_access_key": "secret"}


def _provider(**config: Any) -> BedrockProvider:
    return BedrockProvider(
        configuration={
            "integration_provider": "bedrock",
            "bedrock_model": "eu.anthropic.claude-test",
            **OWN_CREDENTIALS,
            **config,
        }
    )


def _aws_configuration() -> AWSIntegrationConfig:
    return AWSIntegrationConfig(
        aws_access_key_id="AKIA-linked",
        aws_secret_access_key=EncryptedSecretStr("linked-secret"),  # pyright: ignore[reportArgumentType]
        aws_account="123456789012",
    )


def _bedrock_client(**methods: Any) -> MagicMock:
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    for name, value in methods.items():
        setattr(client, name, value)
    return client


def test_config_requires_exactly_one_credential_source():
    model = {"bedrock_model": "eu.anthropic.claude-test"}
    with pytest.raises(ValidationError):
        BedrockIntegrationConfig.model_validate(model)
    with pytest.raises(ValidationError):
        BedrockIntegrationConfig.model_validate({**model, **OWN_CREDENTIALS, "aws_integration_id": str(uuid4())})
    assert BedrockIntegrationConfig.model_validate({**model, "aws_integration_id": str(uuid4())})


def test_model_is_required_except_to_list_models():
    config = {**OWN_CREDENTIALS, "bedrock_model": "  "}
    with pytest.raises(ValidationError):
        BedrockIntegrationConfig.model_validate(config)
    listing = BedrockIntegrationConfig.model_validate(config, context={"listing": True})
    assert listing.bedrock_model == ""
    # the provider is built from the validated configuration of a listing request
    assert _provider(bedrock_model="").default_model == ""
    assert BedrockProvider(configuration=listing).default_model == ""


@pytest.mark.asyncio
async def test_own_credentials_open_the_bedrock_client():
    provider = _provider(aws_region="eu-west-1")
    await provider.authenticate()
    try:
        assert provider.client.aws_region == "eu-west-1"
        assert provider.client.aws_access_key == "AKIA-test"
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_linked_integration_credentials_are_used():
    provider = BedrockProvider(
        configuration={
            "integration_provider": "bedrock",
            "bedrock_model": "eu.anthropic.claude-test",
            "aws_integration_id": str(uuid4()),
        },
        aws_configuration=_aws_configuration(),
    )

    async def fake_session(self: Any) -> None:
        self.environment_variables.update(
            {"AWS_ACCESS_KEY_ID": "ASIA-temp", "AWS_SECRET_ACCESS_KEY": "temp-secret", "AWS_SESSION_TOKEN": "token"}
        )

    with patch("application.providers.aws.aws_provider.AwsAuthentication.get_account_session", fake_session):
        await provider.authenticate()
    try:
        assert provider.client.aws_access_key == "ASIA-temp"
        assert provider.client.aws_session_token == "token"
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_linked_integration_must_be_resolved():
    provider = BedrockProvider(
        configuration={
            "integration_provider": "bedrock",
            "bedrock_model": "eu.anthropic.claude-test",
            "aws_integration_id": str(uuid4()),
        }
    )
    with pytest.raises(CannotProceed):
        await provider.authenticate()


def test_build_request_has_no_anthropic_api_only_options():
    request = AITurnRequest(
        system="sys",
        messages=[AIMessage(role="user", content=[AITextBlock(text="hi")])],
        tools=[],
        max_tokens=100,
        model=None,
    )
    params = _provider(bedrock_model="eu.anthropic.claude-test").build_request(request)

    assert params["model"] == "eu.anthropic.claude-test"
    assert not {"thinking", "output_config", "cache_control", "betas", "tools", "tool_choice"} & params.keys()


def test_build_request_caches_the_prefix_without_changing_the_history():
    first = AIMessage(role="user", content=[AITextBlock(text="one")])
    last = AIMessage(role="user", content=[AITextBlock(text="two")])
    request = AITurnRequest(system="sys", messages=[first, last], tools=[], max_tokens=100, model=None)

    params = _provider(bedrock_model="eu.anthropic.claude-test").build_request(request)

    assert params["system"] == [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}]
    assert params["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in str(params["messages"][:-1])
    assert "cache_control" not in str(last.content)


@pytest.mark.asyncio
async def test_lists_claude_profiles_and_models_once():
    client = _bedrock_client(
        list_inference_profiles=AsyncMock(
            return_value={
                "inferenceProfileSummaries": [
                    {
                        "inferenceProfileId": "eu.anthropic.claude-a",
                        "inferenceProfileName": "Claude A",
                        "status": "ACTIVE",
                    },
                    {"inferenceProfileId": "eu.amazon.nova", "inferenceProfileName": "Nova", "status": "ACTIVE"},
                ]
            }
        ),
        list_foundation_models=AsyncMock(
            return_value={
                "modelSummaries": [
                    {"modelId": "eu.anthropic.claude-a", "modelName": "dup"},
                    {"modelId": "anthropic.claude-b", "modelName": "Claude B"},
                ]
            }
        ),
    )
    with patch("application.providers.bedrock.bedrock_provider.get_session") as get_session:
        get_session.return_value.create_client.return_value = client
        models = await _provider().list_models()

    assert [(m.id, m.display_name) for m in models] == [
        ("anthropic.claude-b", "Claude B"),
        ("eu.anthropic.claude-a", "Claude A"),
    ]


@pytest.mark.asyncio
async def test_is_valid_reports_rejected_credentials():
    error = botocore.exceptions.ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "no"}}, "ListFoundationModels"
    )
    client = _bedrock_client(list_foundation_models=AsyncMock(side_effect=error))
    with patch("application.providers.bedrock.bedrock_provider.get_session") as get_session:
        get_session.return_value.create_client.return_value = client
        with pytest.raises(CloudWrongCredentials):
            await _provider().is_valid()
