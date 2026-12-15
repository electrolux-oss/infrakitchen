import logging
from unittest.mock import AsyncMock

from application.init_app import load_api_policies
from core.utils.entities import DEFAULT_ENTITIES


async def test_load_api_policies_logs_each_added_policy(caplog):
    permission_service = AsyncMock()
    permission_service.get_role_api_permissions.return_value = []

    with caplog.at_level(logging.DEBUG, logger="application.init_app"):
        await load_api_policies(permission_service, "default")

    assert permission_service.create_api_policy.await_count == len(DEFAULT_ENTITIES)
    added = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Adding policy:")]
    assert len(added) == len(DEFAULT_ENTITIES)
    assert any(f"'api:{DEFAULT_ENTITIES[0]}'" in message for message in added)
