from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest

from application.service_builds.task import ServiceBuildTask
from application.services.model import ServiceSecretScope
from core.constants.model import ModelStatus
from core.errors import CannotProceed
from core.models.encrypted_secret import encrypt_secret


class FakeSecretManager:
    def __init__(self, values: dict[str, str]) -> None:
        self.values = values
        self.calls = 0

    async def get_values(self, secret: Any) -> dict[str, str]:
        self.calls += 1
        return self.values


def make_task(secrets: list[Any], secret_manager: FakeSecretManager) -> ServiceBuildTask:
    return ServiceBuildTask(
        session=cast(Any, None),
        crud=cast(Any, None),
        service_build_instance=cast(Any, None),
        service=cast(Any, SimpleNamespace(secrets=secrets)),
        logger=cast(Any, None),
        user=cast(Any, None),
        event_sender=cast(Any, None),
        action=cast(Any, None),
        builder=cast(Any, None),
        secret_manager=cast(Any, secret_manager),
    )


def linked(name: str, secret: Any, key: str, scope: Any = ServiceSecretScope.BUILD) -> Any:
    return SimpleNamespace(scope=scope, name=name, value=None, secret=secret, secret_key=key)


@pytest.fixture(autouse=True)
def plain_secret_dto(monkeypatch):
    monkeypatch.setattr("application.service_builds.task.SecretDTO.model_validate", lambda secret: secret)


@pytest.mark.asyncio
async def test_inline_and_linked_secrets_are_resolved():
    secret = SimpleNamespace(id=uuid4(), name="tokens", status=ModelStatus.ENABLED)
    manager = FakeSecretManager({"GH": "ghp_1", "NPM": "npm_1"})
    task = make_task(
        [
            SimpleNamespace(
                scope=ServiceSecretScope.BUILD,
                name="INLINE",
                value=encrypt_secret("inline_value"),
                secret=None,
                secret_key=None,
            ),
            linked("GITHUB_TOKEN", secret, "GH"),
            linked("NPM_TOKEN", secret, "NPM"),
        ],
        manager,
    )

    assert await task.resolve_build_secrets() == {
        "INLINE": "inline_value",
        "GITHUB_TOKEN": "ghp_1",
        "NPM_TOKEN": "npm_1",
    }
    assert manager.calls == 1


@pytest.mark.asyncio
async def test_missing_key_fails_the_build():
    secret = SimpleNamespace(id=uuid4(), name="tokens", status=ModelStatus.ENABLED)
    task = make_task([linked("GITHUB_TOKEN", secret, "MISSING")], FakeSecretManager({"GH": "ghp_1"}))

    with pytest.raises(CannotProceed, match="has no key MISSING"):
        await task.resolve_build_secrets()


@pytest.mark.asyncio
async def test_disabled_secret_fails_the_build():
    secret = SimpleNamespace(id=uuid4(), name="tokens", status=ModelStatus.DISABLED)
    task = make_task([linked("GITHUB_TOKEN", secret, "GH")], FakeSecretManager({"GH": "ghp_1"}))

    with pytest.raises(CannotProceed, match="disabled"):
        await task.resolve_build_secrets()


@pytest.mark.asyncio
async def test_other_scopes_are_not_passed_to_the_build():
    secret = SimpleNamespace(id=uuid4(), name="tokens", status=ModelStatus.ENABLED)
    task = make_task(
        [linked("GITHUB_TOKEN", secret, "GH"), linked("DB_PASSWORD", secret, "DB", scope="deployment")],
        FakeSecretManager({"GH": "ghp_1", "DB": "db_1"}),
    )

    assert await task.resolve_build_secrets() == {"GITHUB_TOKEN": "ghp_1"}
