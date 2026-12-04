from typing import Any
from uuid import uuid4

import pytest

from application.service_builds.builder import (
    BUILD_CONTAINER,
    BUILD_SECRETS_DIR,
    CLONE_CONTAINER,
    PUSH_CONTAINER,
    GitSource,
    ImageBuildRequest,
    build_args,
    check_secret_size,
    job_manifest,
    mask,
    masked_values,
    secret_data,
)
from application.services.schema import validate_secret_name
from core.config import Settings
from core.errors import CannotProceed

SOURCE = GitSource(url="https://example.com/org/repo.git", commit_sha="a" * 40)


def make_request(secrets: dict[str, str]) -> ImageBuildRequest:
    return ImageBuildRequest(
        context_dir="/workspace",
        dockerfile="/workspace/Dockerfile",
        images=("registry.example.com/team/api:1",),
        logins=(),
        secrets=secrets,
    )


def containers(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    spec = manifest["spec"]["template"]["spec"]
    return {c["name"]: c for c in [*spec["initContainers"], *spec["containers"]]}


def test_build_args_pass_each_secret_as_a_file():
    args = build_args(make_request({"GITHUB_TOKEN": "t", "NPM_TOKEN": "n"}))

    assert "--secret" in args
    assert f"id=GITHUB_TOKEN,src={BUILD_SECRETS_DIR}/GITHUB_TOKEN" in args
    assert f"id=NPM_TOKEN,src={BUILD_SECRETS_DIR}/NPM_TOKEN" in args


def test_build_args_without_secrets():
    assert "--secret" not in build_args(make_request({}))


def test_secret_data_holds_build_secrets():
    data = secret_data(SOURCE, make_request({"GITHUB_TOKEN": "ghp_value"}))

    assert data["build-secret.GITHUB_TOKEN"] == "ghp_value"


def test_build_secrets_are_mounted_only_in_the_build_container():
    manifest = job_manifest(Settings(), "ik-build-x", uuid4(), SOURCE, make_request({"GITHUB_TOKEN": "t"}))
    by_name = containers(manifest)

    def mounts(container: str) -> set[str]:
        return {m["name"] for m in by_name[container]["volumeMounts"]}

    assert "build-secrets" in mounts(BUILD_CONTAINER)
    assert "build-secrets" not in mounts(CLONE_CONTAINER)
    assert "build-secrets" not in mounts(PUSH_CONTAINER)

    volumes = {v["name"]: v for v in manifest["spec"]["template"]["spec"]["volumes"]}
    assert volumes["build-secrets"]["secret"]["items"] == [{"key": "build-secret.GITHUB_TOKEN", "path": "GITHUB_TOKEN"}]


def test_no_build_secret_volume_without_secrets():
    manifest = job_manifest(Settings(), "ik-build-x", uuid4(), SOURCE, make_request({}))

    volumes = {v["name"] for v in manifest["spec"]["template"]["spec"]["volumes"]}
    assert "build-secrets" not in volumes
    assert "build-secrets" not in {m["name"] for m in containers(manifest)[BUILD_CONTAINER]["volumeMounts"]}


def test_secret_size_limit():
    check_secret_size({"build-secret.A": "x" * 1024})
    with pytest.raises(CannotProceed):
        check_secret_size({"build-secret.A": "x" * (1024 * 1024)})


def test_mask_replaces_values_and_lines_of_multiline_values():
    masks = masked_values(["ghp_secret", "-----BEGIN KEY-----\nabcdef\n-----END KEY-----", "ab"])

    assert mask("token=ghp_secret done", masks) == "token=*** done"
    assert mask("abcdef", masks) == "***"
    assert mask("ab stays", masks) == "ab stays"


def test_mask_prefers_the_longest_value():
    masks = masked_values(["secret", "secret-longer"])

    assert mask("x secret-longer y", masks) == "x *** y"


@pytest.mark.parametrize("name", ["GITHUB_TOKEN", "_x", "npm_token1"])
def test_valid_build_secret_names(name: str):
    assert validate_secret_name(f" {name} ") == name


@pytest.mark.parametrize("name", ["", "1TOKEN", "GITHUB-TOKEN", "a.b", "x" * 129])
def test_invalid_build_secret_names(name: str):
    with pytest.raises(ValueError):
        validate_secret_name(name)
