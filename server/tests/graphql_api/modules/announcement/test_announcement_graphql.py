from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from uuid import uuid4

from application.announcements.model import AnnouncementDTO
from graphql_api.dataloaders.entity_loaders import _load_announcements
from graphql_api.schema import schema

NOW = datetime(2026, 12, 6, tzinfo=UTC)

GLOBAL_CONFIG_QUERY = """
    query { globalConfig { platformName announcements { id message color enabled } } }
"""

CREATE_ANNOUNCEMENT_MUTATION = """
    mutation Create($input: AnnouncementInput!) {
        createAnnouncement(input: $input) { message color enabled }
    }
"""


def make_context(user):
    request = Mock()
    request.state = SimpleNamespace(user=user)
    return {"session": AsyncMock(), "user": user, "request": request}


def make_dto(**fields) -> AnnouncementDTO:
    values = {
        "id": uuid4(),
        "message": "Maintenance tonight",
        "color": "orange",
        "enabled": True,
        "created_at": NOW,
        "updated_at": NOW,
        **fields,
    }
    return AnnouncementDTO.model_validate(values)


@patch("graphql_api.modules.config.queries.get_announcement_service")
@patch("graphql_api.modules.config.queries.get_general_settings_service")
async def test_global_config_has_the_platform_name_and_active_announcements(
    mock_settings_service, mock_announcement_service, mocked_user
):
    mock_settings_service.return_value = Mock(get=AsyncMock(return_value="Acme"))
    active = make_dto()
    mock_announcement_service.return_value = Mock(get_active=AsyncMock(return_value=[active]))

    result = await schema.execute(GLOBAL_CONFIG_QUERY, context_value=make_context(mocked_user))

    assert result.errors is None
    assert result.data == {
        "globalConfig": {
            "platformName": "InfraKitchen Acme",
            "announcements": [
                {"id": str(active.id), "message": "Maintenance tonight", "color": "orange", "enabled": True}
            ],
        }
    }


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
@patch("graphql_api.modules.announcement.mutations.get_announcement_service")
async def test_create_announcement_rejects_an_unknown_color(mock_get_service, mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = True
    service = Mock(create=AsyncMock())
    mock_get_service.return_value = service

    result = await schema.execute(
        CREATE_ANNOUNCEMENT_MUTATION,
        variable_values={"input": {"message": "Hello", "color": "pink", "enabled": True}},
        context_value=make_context(mocked_user),
    )

    assert result.errors is not None
    service.create.assert_not_awaited()


@patch("graphql_api.helpers.user_is_super_admin", new_callable=AsyncMock)
async def test_create_announcement_needs_a_super_admin(mock_is_super_admin, mocked_user):
    mock_is_super_admin.return_value = False

    result = await schema.execute(
        CREATE_ANNOUNCEMENT_MUTATION,
        variable_values={"input": {"message": "Hello", "color": "blue", "enabled": True}},
        context_value=make_context(mocked_user),
    )

    assert result.errors is not None


async def test_announcements_are_named_by_their_message_in_entity_links():
    short_id, long_id = uuid4(), uuid4()
    session = MagicMock()
    session.execute = AsyncMock(
        return_value=iter(
            [SimpleNamespace(id=short_id, message="Short"), SimpleNamespace(id=long_id, message="x" * 100)]
        )
    )

    resolved = await _load_announcements([str(short_id), str(long_id), str(uuid4())], session)

    assert resolved[0] == {"id": str(short_id), "name": "Short", "entityName": "announcement"}
    assert resolved[1] is not None and len(resolved[1]["name"]) == 60 and resolved[1]["name"].endswith("…")
    assert resolved[2] is None
