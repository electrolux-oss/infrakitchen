from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from application.providers.aws import aws_provider as aws_provider_module
from application.providers.aws.aws_provider import AwsProvider
from core.errors import CloudWrongCredentials

SA_CONFIG = {"aws_auth_method": "service_account", "aws_account": "123456789012"}


def make_session(credentials, assumed: dict[str, Any] | None = None):
    frozen = SimpleNamespace(access_key="pod_key", secret_key="pod_secret", token="pod_token")
    creds = None
    if credentials:
        creds = MagicMock()
        creds.get_frozen_credentials = AsyncMock(return_value=frozen)

    sts = MagicMock()
    sts.assume_role = AsyncMock(return_value=assumed)
    client_cm = MagicMock()
    client_cm.__aenter__ = AsyncMock(return_value=sts)
    client_cm.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.get_credentials = AsyncMock(return_value=creds)
    session.create_client = MagicMock(return_value=client_cm)
    return session, sts


@pytest.mark.asyncio
async def test_pod_credentials_used_directly(monkeypatch):
    session, sts = make_session(credentials=True)
    monkeypatch.setattr(aws_provider_module, "get_session", lambda: session)

    provider = AwsProvider(configuration=SA_CONFIG)
    await provider.authenticate()

    env = provider.environment_variables
    assert env["AWS_ACCESS_KEY_ID"] == "pod_key"
    assert env["AWS_SECRET_ACCESS_KEY"] == "pod_secret"
    assert env["AWS_SESSION_TOKEN"] == "pod_token"
    assert env["AWS_ACCOUNT"] == "123456789012"
    sts.assume_role.assert_not_awaited()


@pytest.mark.asyncio
async def test_pod_credentials_assume_target_role(monkeypatch):
    assumed = {"Credentials": {"AccessKeyId": "role_key", "SecretAccessKey": "role_secret", "SessionToken": "tok"}}
    session, sts = make_session(credentials=True, assumed=assumed)
    monkeypatch.setattr(aws_provider_module, "get_session", lambda: session)

    provider = AwsProvider(configuration={**SA_CONFIG, "aws_assumed_role_name": "deployer"})
    await provider.authenticate()

    # STS client must come from the pod session, without explicit keys
    _, kwargs = session.create_client.call_args
    assert "aws_access_key_id" not in kwargs
    sts.assume_role.assert_awaited_once()
    assert sts.assume_role.call_args.kwargs["RoleArn"] == "arn:aws:iam::123456789012:role/deployer"
    assert provider.environment_variables["AWS_ACCESS_KEY_ID"] == "role_key"
    assert provider.environment_variables["AWS_SESSION_TOKEN"] == "tok"


@pytest.mark.asyncio
async def test_no_pod_credentials(monkeypatch):
    session, _ = make_session(credentials=False)
    monkeypatch.setattr(aws_provider_module, "get_session", lambda: session)

    provider = AwsProvider(configuration=SA_CONFIG)
    with pytest.raises(CloudWrongCredentials):
        await provider.authenticate()


@pytest.mark.asyncio
async def test_pod_credentials_ignore_env_keys_and_config_files(monkeypatch, tmp_path):
    # Real session: without IRSA or Pod Identity, keys elsewhere in the default chain must not be used.
    for var in [
        "AWS_WEB_IDENTITY_TOKEN_FILE",
        "AWS_ROLE_ARN",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
        "AWS_PROFILE",
    ]:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "env_key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "env_secret")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "credentials"))

    provider = AwsProvider(configuration=SA_CONFIG)
    with pytest.raises(CloudWrongCredentials):
        await provider.authenticate()


@pytest.mark.asyncio
async def test_is_valid_rejects_pod_role_of_another_account(monkeypatch):
    sts = SimpleNamespace(get_caller_identity=AsyncMock(return_value={"Account": "999999999999"}))
    monkeypatch.setattr(aws_provider_module, "AwsSts", lambda _env: sts)

    provider = AwsProvider(configuration=SA_CONFIG)
    with pytest.raises(CloudWrongCredentials, match="999999999999"):
        await provider.is_valid()
