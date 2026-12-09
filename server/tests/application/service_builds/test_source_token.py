import logging
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from application.integrations.model import IntegrationDTO
from application.integrations.schema import (
    AzureReposIntegrationConfig,
    BitbucketIntegrationConfig,
    GithubIntegrationConfig,
    GithubSshIntegrationConfig,
    GitLabIntegrationConfig,
    GitPublicIntegrationConfig,
)
from application.service_builds.builder import (
    BUILD_CONTAINER,
    BUILD_SECRETS_DIR,
    CLONE_CONTAINER,
    PUSH_CONTAINER,
    GitSource,
    ImageBuildRequest,
    build_args,
    job_manifest,
    mask,
    secret_data,
)
from application.providers import PublicProvider
from application.service_builds.task import git_credentials, git_provider
from application.types import IntegrationProviderType
from core.config import Settings
from core.models.encrypted_secret import EncryptedSecretStr

LOGGER: Any = logging.getLogger(__name__)
SOURCE = GitSource(url="https://example.com/org/repo.git", commit_sha="a" * 40)


def make_request(secrets: dict[str, str]) -> ImageBuildRequest:
    return ImageBuildRequest(
        context_dir="/workspace",
        dockerfile="/workspace/Dockerfile",
        images=("registry.example.com/team/api:1",),
        logins=(),
        secrets=secrets,
    )


def source_code(provider: IntegrationProviderType, configuration: Any) -> Any:
    integration = IntegrationDTO(
        id=uuid4(),
        created_by=uuid4(),
        name=provider,
        integration_type="git",
        integration_provider=provider,
        configuration=configuration,
    )
    return SimpleNamespace(integration=integration)


def containers(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    spec = manifest["spec"]["template"]["spec"]
    return {c["name"]: c for c in [*spec["initContainers"], *spec["containers"]]}


@pytest.mark.parametrize(
    ("provider", "configuration", "expected"),
    [
        (
            "github",
            GithubIntegrationConfig(github_client_secret=EncryptedSecretStr("ghp_x")),
            {"GITHUB_TOKEN": "ghp_x"},
        ),
        (
            "github",
            GithubIntegrationConfig(github_client_id="bot", github_client_secret=EncryptedSecretStr("ghp_y")),
            {"GITHUB_TOKEN": "ghp_y"},
        ),
        ("gitlab", GitLabIntegrationConfig(gitlab_token=EncryptedSecretStr("glpat")), {"GITLAB_TOKEN": "glpat"}),
        (
            "bitbucket",
            BitbucketIntegrationConfig(bitbucket_user="bot@example.com", bitbucket_key=EncryptedSecretStr("bb")),
            {"BITBUCKET_USERNAME": "bot@example.com", "BITBUCKET_API_TOKEN": "bb"},
        ),
        (
            "azure_devops",
            AzureReposIntegrationConfig(azure_access_token=EncryptedSecretStr("pat"), organization="org"),
            {"AZURE_DEVOPS_EXT_PAT": "pat"},
        ),
        ("github_ssh", GithubSshIntegrationConfig(github_ssh_private_key=EncryptedSecretStr("key")), {}),
        ("git_public", GitPublicIntegrationConfig(), {}),
    ],
)
def test_git_credentials_per_provider(provider: IntegrationProviderType, configuration: Any, expected: dict[str, str]):
    assert git_credentials(git_provider(source_code(provider, configuration), LOGGER)) == expected


def test_git_credentials_without_integration():
    no_integration: Any = SimpleNamespace(integration=None)
    provider = git_provider(no_integration, LOGGER)
    assert isinstance(provider, PublicProvider)
    assert git_credentials(provider) == {}


def test_build_args_pass_the_token_as_a_secret_file():
    args = build_args(make_request({"GITHUB_TOKEN": "t"}))

    assert f"id=GITHUB_TOKEN,src={BUILD_SECRETS_DIR}/GITHUB_TOKEN" in args


def test_build_args_without_secrets():
    assert "--secret" not in build_args(make_request({}))


def test_secret_data_holds_the_token():
    assert secret_data(SOURCE, make_request({"GITHUB_TOKEN": "ghp"}))["build-secret.GITHUB_TOKEN"] == "ghp"


def test_token_is_mounted_only_in_the_build_container():
    manifest = job_manifest(Settings(), "build-1", uuid4(), SOURCE, make_request({"GITHUB_TOKEN": "ghp"}))
    by_name = containers(manifest)

    def mounts(container: str) -> set[str]:
        return {m["mountPath"] for m in by_name[container]["volumeMounts"]}

    assert BUILD_SECRETS_DIR in mounts(BUILD_CONTAINER)
    assert BUILD_SECRETS_DIR not in mounts(CLONE_CONTAINER)
    assert BUILD_SECRETS_DIR not in mounts(PUSH_CONTAINER)
    volume = next(v for v in manifest["spec"]["template"]["spec"]["volumes"] if v["name"] == "build-secrets")
    assert volume["secret"]["items"] == [{"key": "build-secret.GITHUB_TOKEN", "path": "GITHUB_TOKEN"}]


def test_no_build_secrets_volume_without_a_token():
    manifest = job_manifest(Settings(), "build-1", uuid4(), SOURCE, make_request({}))

    assert all(v["name"] != "build-secrets" for v in manifest["spec"]["template"]["spec"]["volumes"])
    assert all(m["name"] != "build-secrets" for m in containers(manifest)[BUILD_CONTAINER]["volumeMounts"])


def test_mask_hides_the_token():
    assert mask("//npm.pkg.github.com/:_authToken=ghp_secret", ["ghp_secret"]) == "//npm.pkg.github.com/:_authToken=***"
