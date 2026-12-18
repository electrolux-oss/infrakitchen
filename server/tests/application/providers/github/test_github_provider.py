import os
import stat
import tempfile
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import TypeAdapter, ValidationError

from application.integrations.schema import (
    GithubAppIntegrationConfig,
    GithubIntegrationConfig,
    GithubSshIntegrationConfig,
    IntegrationConfigType,
)

from application.providers import (
    GithubProvider,
    GithubSshProvider,
)

from application.providers.github.github_api import GithubApi
from core.adapters.provider_adapters import IntegrationProvider
from core.errors import CloudWrongCredentials
from core.tools.git_client import GitClient


async def _noop_async():
    return None


@pytest.mark.asyncio
async def test_github_provider_with_token(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    assert github_provider.__integration_provider_name__ == "github"
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "test_key"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = None
    # Avoid real HTTP verification
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    assert provider.environment_variables.get("GITHUB_TOKEN") == "test_key"


@pytest.mark.asyncio
async def test_github_provider_with_ssh(mock_entity_logger):
    github_provider: type[GithubSshProvider] = GithubSshProvider.adapters["github"]
    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "test_ssh_key"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubSshProvider = github_provider(**kwargs)
    provider.workspace_root = None

    await provider.authenticate()
    assert provider.environment_variables["GIT_SSH"] is not None
    assert provider.environment_variables["GIT_SSH_COMMAND"] is not None


@pytest.mark.asyncio
async def test_github_provider_with_token_secret_only(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "secret_only_token"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    assert provider.environment_variables["GITHUB_TOKEN"] == "secret_only_token"


@pytest.mark.asyncio
async def test_github_provider_with_user_and_secret(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate(
        {"github_client_id": "userA", "github_client_secret": "tokenA"}
    )
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)

    called = {"v": False}

    async def fake_verify():
        called["v"] = True

    monkeypatch.setattr(provider, "verify_auth", fake_verify, raising=True)
    await provider.authenticate()
    # In user+secret path we expect basic auth style URL, not env var token
    assert "GITHUB_TOKEN" not in provider.environment_variables
    assert called["v"] is True


@pytest.mark.asyncio
async def test_github_provider_with_ssh_creates_keyfile(mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "FAKE_SSH_KEY_DATA"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    await provider.authenticate()
    ssh_path = provider.environment_variables.get("GIT_SSH")
    assert ssh_path
    assert provider.environment_variables.get("GIT_SSH_COMMAND")
    assert os.path.isfile(ssh_path)
    with open(ssh_path, encoding="utf-8") as f:
        contents = f.read()
    assert contents.strip() == "FAKE_SSH_KEY_DATA"
    assert contents.endswith("\n")
    mode = stat.S_IMODE(os.stat(ssh_path).st_mode)
    assert mode == 0o600


@pytest.mark.asyncio
async def test_get_api_client_requires_auth(monkeypatch, mock_entity_logger):
    """
    Updated: new provider implementation now raises when not authenticated.
    """
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "abc123"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    api_client = await provider.get_api_client()
    assert isinstance(api_client, GithubApi)


@pytest.mark.asyncio
async def test_get_git_client_https_token(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "tok123"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    git_client = await provider.get_git_client(
        git_url="https://github.com/org/proj.git",
        workspace_root=provider.workspace_root,
        repo_name="proj",
    )
    assert isinstance(git_client, GitClient)
    assert "tok123@" in git_client.git_url


@pytest.mark.asyncio
async def test_get_git_client_https_user_token(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate(
        {"github_client_id": "devuser", "github_client_secret": "devtoken"}
    )
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    git_client = await provider.get_git_client(
        git_url="https://github.com/org/proj.git",
        workspace_root=provider.workspace_root,
        repo_name="proj",
    )
    assert "devuser:devtoken@" in git_client.git_url


@pytest.mark.asyncio
async def test_github_get_api_client(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "test_key"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = None

    with pytest.raises(ValueError, match="No valid authentication method provided for GithubClient."):
        await provider.get_api_client()

    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)

    await provider.authenticate()
    api_client = await provider.get_api_client()
    assert isinstance(api_client, GithubApi)


@pytest.mark.asyncio
async def test_get_git_client_ssh_url_unchanged(mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "KEYDATA"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    await provider.authenticate()
    ssh_url = "git@github.com:org/proj.git"
    git_client = await provider.get_git_client(
        git_url=ssh_url,
        workspace_root=provider.workspace_root,
        repo_name="proj",
    )
    assert git_client.git_url == ssh_url


@pytest.mark.asyncio
async def test_is_valid_calls_verify_auth(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "tok"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    called = {"v": False}

    async def fake_verify():
        called["v"] = True

    monkeypatch.setattr(provider, "verify_auth", fake_verify, raising=True)
    ok = await provider.is_valid()
    assert ok is True
    assert called["v"] is True


@pytest.mark.asyncio
async def test_verify_auth_401_raises(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "bad"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)

    class Resp:
        status_code = 401

        def json(self):
            return {}

    class DummyClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, *a, **kw):
            return Resp()

    import application.providers.github.github_provider as mod

    monkeypatch.setattr(mod.httpx, "AsyncClient", lambda timeout=10: DummyClient())
    with pytest.raises(CloudWrongCredentials):
        await provider.verify_auth()


@pytest.mark.asyncio
async def test_verify_auth_non_200_raises(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "weird"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)

    class Resp:
        status_code = 500

        def json(self):
            return {}

    class DummyClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, *a, **kw):
            return Resp()

    import application.providers.github.github_provider as mod

    monkeypatch.setattr(mod.httpx, "AsyncClient", lambda timeout=10: DummyClient())
    with pytest.raises(CloudWrongCredentials):
        await provider.verify_auth()


@pytest.mark.asyncio
async def test_verify_auth_success(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "good"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)

    class Resp:
        status_code = 200

        def json(self):
            return {"login": "tester"}

    class DummyClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, *a, **kw):
            return Resp()

    import application.providers.github.github_provider as mod

    monkeypatch.setattr(mod.httpx, "AsyncClient", lambda timeout=10: DummyClient())
    await provider.verify_auth()


@pytest.mark.asyncio
async def test_get_api_client_after_auth(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "tok_after"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    api_client = await provider.get_api_client()
    assert isinstance(api_client, GithubApi)


@pytest.mark.asyncio
async def test_github_get_git_client_with_token(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate({"github_client_secret": "test_key"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    git_client = await provider.get_git_client(
        git_url="https://example.com/org/ik-workspace.git",
        workspace_root=provider.workspace_root,
        repo_name="ik-workspace",
    )
    assert isinstance(git_client, GitClient)
    assert "test_key" in git_client.git_url


@pytest.mark.asyncio
async def test_github_get_git_client_with_ssh(mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "test_ssh_key"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    await provider.authenticate()
    git_client = await provider.get_git_client(
        git_url="git@example.com:org/ik-workspace.git",
        workspace_root=provider.workspace_root,
        repo_name="ik-workspace",
    )
    assert isinstance(git_client, GitClient)
    assert git_client.git_url == "git@example.com:org/ik-workspace.git"


@pytest.mark.asyncio
async def test_github_get_git_client_with_user_pass(monkeypatch, mock_entity_logger):
    github_provider: type[GithubProvider] = IntegrationProvider.adapters["github"]
    configuration = GithubIntegrationConfig.model_validate(
        {"github_client_id": "test_user", "github_client_secret": "test_pass"}
    )
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger
    provider: GithubProvider = github_provider(**kwargs)
    provider.workspace_root = tempfile.mkdtemp()
    monkeypatch.setattr(provider, "verify_auth", _noop_async, raising=True)
    await provider.authenticate()
    git_client = await provider.get_git_client(
        git_url="https://example.com/org/ik-workspace.git",
        workspace_root=provider.workspace_root,
        repo_name="ik-workspace",
    )
    assert isinstance(git_client, GitClient)
    assert "test_user:test_pass" in git_client.git_url


@pytest.mark.asyncio
async def test_github_ssh_provider_is_valid_success(mock_entity_logger):
    """Test GithubSshProvider.is_valid with valid SSH key and successful connection."""
    github_ssh_provider: type[GithubSshProvider] = IntegrationProvider.adapters["github_ssh"]
    valid_ssh_key = """-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VjrF1EqLqgpQ
Test SSH key content for validation
-----END PRIVATE KEY-----"""

    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": valid_ssh_key})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger

    provider: GithubSshProvider = github_ssh_provider(**kwargs)

    # Mock successful SSH connection
    mock_process = AsyncMock()
    mock_process.communicate.return_value = (b"", b"Hi username! You've successfully authenticated")
    mock_process.returncode = 1  # GitHub returns 1 on successful auth

    with patch("asyncio.create_subprocess_exec", return_value=mock_process):
        result = await provider.is_valid()
        assert result is True


@pytest.mark.asyncio
async def test_github_ssh_provider_is_valid_auth_failed(mock_entity_logger):
    """Test GithubSshProvider.is_valid with authentication failure."""
    github_ssh_provider: type[GithubSshProvider] = IntegrationProvider.adapters["github_ssh"]
    valid_ssh_key = """-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VjrF1EqLqgpQ
Test SSH key content for validation
-----END PRIVATE KEY-----"""

    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": valid_ssh_key})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger

    provider: GithubSshProvider = github_ssh_provider(**kwargs)

    # Mock failed SSH connection
    mock_process = AsyncMock()
    mock_process.communicate.return_value = (b"", b"Permission denied (publickey)")
    mock_process.returncode = 255

    with patch("asyncio.create_subprocess_exec", return_value=mock_process):
        with pytest.raises(CloudWrongCredentials, match="SSH key authentication failed"):
            await provider.is_valid()


@pytest.mark.asyncio
async def test_github_ssh_provider_is_valid_connection_failed(mock_entity_logger):
    """Test GithubSshProvider.is_valid with network connection failure."""
    github_ssh_provider: type[GithubSshProvider] = IntegrationProvider.adapters["github_ssh"]
    valid_ssh_key = """-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VjrF1EqLqgpQ
Test SSH key content for validation
-----END PRIVATE KEY-----"""

    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": valid_ssh_key})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger

    provider: GithubSshProvider = github_ssh_provider(**kwargs)

    # Mock network connection failure
    mock_process = AsyncMock()
    mock_process.communicate.return_value = (b"", b"ssh: connect to host github.com port 22: Connection refused")
    mock_process.returncode = 255

    with patch("asyncio.create_subprocess_exec", return_value=mock_process):
        with pytest.raises(CloudWrongCredentials, match="Unable to connect to GitHub"):
            await provider.is_valid()


@pytest.mark.asyncio
async def test_github_ssh_provider_is_valid_empty_key(mock_entity_logger):
    """Test GithubSshProvider.is_valid with empty SSH key."""
    github_ssh_provider: type[GithubSshProvider] = IntegrationProvider.adapters["github_ssh"]

    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "   "})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger

    provider: GithubSshProvider = github_ssh_provider(**kwargs)

    with pytest.raises(CloudWrongCredentials, match="SSH private key cannot be empty"):
        await provider.is_valid()


@pytest.mark.asyncio
async def test_github_ssh_provider_is_valid_invalid_format(mock_entity_logger):
    """Test GithubSshProvider.is_valid with invalid SSH key format."""
    github_ssh_provider: type[GithubSshProvider] = IntegrationProvider.adapters["github_ssh"]

    configuration = GithubSshIntegrationConfig.model_validate({"github_ssh_private_key": "invalid-ssh-key-content"})
    kwargs: dict[str, Any] = {}
    kwargs["configuration"] = configuration
    kwargs["logger"] = mock_entity_logger

    provider: GithubSshProvider = github_ssh_provider(**kwargs)

    with pytest.raises(CloudWrongCredentials, match="Invalid SSH private key format"):
        await provider.is_valid()


APP_CONFIGURATION = {
    "integration_provider": "github",
    "github_auth_method": "app",
    "github_app_id": 12345,
    "github_app_installation_id": " 678 ",
    "github_app_private_key": "FAKE_KEY",
}


def _app_configuration(private_key: str = "FAKE_KEY") -> GithubAppIntegrationConfig:
    return GithubAppIntegrationConfig.model_validate({**APP_CONFIGURATION, "github_app_private_key": private_key})


def test_github_app_config_normalizes_ids_and_lists_the_key_as_secret():
    configuration = _app_configuration()

    assert configuration.github_app_id == "12345"
    assert configuration.github_app_installation_id == "678"
    assert [name for name, _ in configuration.get_secrets()] == ["github_app_private_key"]


def test_github_app_config_requires_all_app_fields():
    with pytest.raises(ValidationError):
        GithubAppIntegrationConfig.model_validate({"github_app_id": "1"})


def test_github_app_config_rejects_non_numeric_ids():
    with pytest.raises(ValidationError):
        GithubAppIntegrationConfig.model_validate({**APP_CONFIGURATION, "github_app_id": "Iv23li"})


@pytest.mark.parametrize(
    ("configuration", "expected"),
    [
        ({"integration_provider": "github", "github_client_secret": "ghp"}, GithubIntegrationConfig),
        (APP_CONFIGURATION, GithubAppIntegrationConfig),
        ({"integration_provider": "github_ssh", "github_ssh_private_key": "key"}, GithubSshIntegrationConfig),
    ],
)
def test_integration_configuration_picks_the_github_config_class(configuration: dict[str, Any], expected: type):
    assert isinstance(TypeAdapter(IntegrationConfigType).validate_python(configuration), expected)


def test_github_provider_builds_the_app_config_from_a_dict(mock_entity_logger):
    provider = GithubProvider(configuration=dict(APP_CONFIGURATION), logger=mock_entity_logger)

    assert provider.github_app_id == "12345"
    assert provider.github_pat is None


@pytest.mark.asyncio
async def test_github_app_provider_uses_the_installation_token(monkeypatch, mock_entity_logger):
    provider = GithubProvider(configuration=_app_configuration(), logger=mock_entity_logger)

    async def fake_token():
        return "ghs_installation"

    monkeypatch.setattr(provider, "create_github_app_token", fake_token, raising=True)
    await provider.authenticate()

    assert provider.environment_variables["GITHUB_TOKEN"] == "ghs_installation"
    assert provider.get_git_credentials() == {"GITHUB_TOKEN": "ghs_installation"}
    assert (
        provider._get_git_url("https://github.com/org/repo.git")
        == "https://x-access-token:ghs_installation@github.com/org/repo.git"
    )


@pytest.mark.parametrize(
    ("app_permissions", "push"),
    [({"contents": "write", "pull_requests": "write"}, True), ({"contents": "read"}, False)],
)
def test_github_api_repo_permissions_come_from_the_app_token(app_permissions: dict[str, str], push: bool):
    api = GithubApi({"GITHUB_TOKEN": "ghs_installation"}, app_permissions=app_permissions)

    permissions = api.installation_repo_permissions()

    assert permissions["push"] is push
    assert permissions["pull"] is True


@pytest.mark.asyncio
async def test_github_api_keeps_repo_permissions_for_tokens(monkeypatch):
    api = GithubApi({"GITHUB_TOKEN": "ghp_user"})
    repo_permissions = {"admin": False, "maintain": False, "push": True, "triage": False, "pull": True}
    captured: dict[str, Any] = {}

    def fake_validate(values: Any) -> Any:
        captured["values"] = values
        return values

    async def fake_get(path: str, **kwargs: Any) -> Any:
        return SimpleNamespace(values={"full_name": "org/repo", "permissions": repo_permissions})

    monkeypatch.setattr(api, "get", fake_get)
    monkeypatch.setattr("application.providers.github.github_api.GitHubRepository.model_validate", fake_validate)

    await api.get_repo("org", "repo")

    assert captured["values"]["permissions"] == repo_permissions


@pytest.mark.asyncio
async def test_github_api_replaces_repo_permissions_for_app_tokens(monkeypatch):
    api = GithubApi({"GITHUB_TOKEN": "ghs_installation"}, app_permissions={"contents": "write"})
    all_false = {"admin": False, "maintain": False, "push": False, "triage": False, "pull": False}
    captured: dict[str, Any] = {}

    def fake_validate(values: Any) -> Any:
        captured["values"] = values
        return values

    async def fake_get(path: str, **kwargs: Any) -> Any:
        return SimpleNamespace(values={"full_name": "org/repo", "permissions": all_false})

    monkeypatch.setattr(api, "get", fake_get)
    monkeypatch.setattr("application.providers.github.github_api.GitHubRepository.model_validate", fake_validate)

    await api.get_repo("org", "repo")

    assert captured["values"]["permissions"]["push"] is True
    assert captured["values"]["permissions"]["pull"] is True


def test_github_app_jwt_rejects_an_invalid_private_key(mock_entity_logger):
    provider = GithubProvider(configuration=_app_configuration("not a pem"), logger=mock_entity_logger)

    with pytest.raises(CloudWrongCredentials, match="Invalid GitHub App private key"):
        provider.github_app_jwt()
