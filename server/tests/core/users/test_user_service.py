from datetime import datetime
import pytest
from unittest.mock import AsyncMock, Mock

from pydantic import PydanticUserError
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from uuid import uuid4

from core.constants.model import ModelActions
from core.errors import DependencyError, EntityNotFound
from core.users.model import User
from core.users.schema import UserResponse, UserCreate, UserUpdate
from core.users.crud import ACCESS_CATEGORIES, UserCRUD
from core.users.functions import get_user_actions
from core.users.service import UserService
from core import UserDTO

USER_ID = "abc123"


@pytest.fixture
def mock_user_service(
    mock_user_crud,
    mock_audit_log_handler,
):
    return UserService(
        crud=mock_user_crud,
        audit_log_handler=mock_audit_log_handler,
    )


class TestGetById:
    @pytest.mark.asyncio
    async def test_get_by_id_not_found(self, mock_user_service, mock_user_crud):
        mock_user_crud.get_by_id.return_value = None

        result = await mock_user_service.get_by_id("invalid_id")

        assert result is None
        mock_user_crud.get_by_id.assert_awaited_once_with("invalid_id")

    @pytest.mark.asyncio
    async def test_get_by_id_success(
        self, mock_user_service, mock_user_crud, monkeypatch, mocked_user, mocked_user_response
    ):
        mock_user_crud.get_by_id.return_value = mocked_user
        mocked_validate = Mock(return_value=mocked_user_response)
        monkeypatch.setattr(UserResponse, "model_validate", mocked_validate)

        result = await mock_user_service.get_by_id(USER_ID)

        assert result.identifier == mocked_user.identifier

        mock_user_crud.get_by_id.assert_awaited_once_with(USER_ID)
        mocked_validate.assert_called_once_with(mocked_user)

    @pytest.mark.asyncio
    async def test_get_by_id_error(self, mock_user_service, mock_user_crud, monkeypatch, mocked_user):
        mock_user_crud.get_by_id.return_value = mocked_user

        error = PydanticUserError(message="Error message", code="validate-by-alias-and-name-false")
        monkeypatch.setattr(UserResponse, "model_validate", Mock(side_effect=error))

        with pytest.raises(PydanticUserError) as exc:
            await mock_user_service.get_by_id(USER_ID)

        assert exc.value is error
        mock_user_crud.get_by_id.assert_awaited_once_with(USER_ID)


class TestGetAll:
    @pytest.mark.asyncio
    async def test_get_all_empty(self, mock_user_service, mock_user_crud):
        mock_user_crud.get_all.return_value = []

        result = await mock_user_service.get_all(limit=10)

        assert result == []
        mock_user_crud.get_all.assert_awaited_once_with(limit=10)

    @pytest.mark.asyncio
    async def test_get_all_success(
        self,
        mock_user_service,
        mock_user_crud,
        monkeypatch,
        mocked_user,
    ):
        user1 = mocked_user
        user2 = mocked_user
        user2.id = uuid4()
        users = [user1, user2]
        mock_user_crud.get_all.return_value = users

        user_response_1 = UserResponse(
            id=user1.id,
            identifier=user1.identifier,
            provider=user1.provider,
        )
        user_response_2 = UserResponse(
            id=user2.id,
            identifier=user2.identifier,
            provider=user2.provider,
        )

        def mock_model_validate_validate(arg):
            return user_response_1 if arg.id == user1.id else user_response_2

        monkeypatch.setattr(UserResponse, "model_validate", mock_model_validate_validate)

        result = await mock_user_service.get_all(limit=10, offset=0)

        assert result[0].identifier == user1.identifier
        assert result[1].identifier == user2.identifier
        mock_user_crud.get_all.assert_awaited_once_with(limit=10, offset=0)

    @pytest.mark.asyncio
    async def test_get_all_error(self, mock_user_service, mock_user_crud, monkeypatch, mocked_user):
        mock_user_crud.get_all.return_value = [mocked_user]

        error = PydanticUserError(message="Error message", code="validate-by-alias-and-name-false")
        monkeypatch.setattr(UserResponse, "model_validate", Mock(side_effect=error))

        with pytest.raises(PydanticUserError) as exc:
            await mock_user_service.get_all(limit=10)

        assert exc.value is error
        mock_user_crud.get_all.assert_awaited_once_with(limit=10)


class TestCount:
    @pytest.mark.asyncio
    async def test_count_success(self, mock_user_service, mock_user_crud):
        mock_user_crud.count.return_value = 1

        result = await mock_user_service.count(filter={"key": "value"})

        assert result == 1

        mock_user_crud.count.assert_awaited_once_with(filter={"key": "value"})

    @pytest.mark.asyncio
    async def test_count_error(self, mock_user_service, mock_user_crud):
        error = RuntimeError("db failure")
        mock_user_crud.count.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_user_service.count(filter={"key": "value"})

        assert exc.value is error
        mock_user_crud.count.assert_awaited_once_with(filter={"key": "value"})


class TestGetUserByIdentifier:
    @pytest.mark.asyncio
    async def test_get_user_by_identifier_not_found(self, mock_user_service, mock_user_crud):
        mock_user_crud.get_by_identifier.return_value = None

        result = await mock_user_service.get_user_by_identifier("John.Doe@example.com")

        assert result is None
        mock_user_crud.get_by_identifier.assert_awaited_once_with("John.Doe@example.com")

    @pytest.mark.asyncio
    async def test_get_user_by_identifier_success(self, mock_user_service, mock_user_crud, monkeypatch, mocked_user):
        mock_user_crud.get_by_identifier.return_value = mocked_user
        mocked_dto = Mock()
        monkeypatch.setattr(UserDTO, "model_validate", Mock(return_value=mocked_dto))

        result = await mock_user_service.get_user_by_identifier("John.Doe@example.com")

        assert result is mocked_dto
        mock_user_crud.get_by_identifier.assert_awaited_once_with("John.Doe@example.com")


class TestUserCRUDGetByIdentifier:
    @pytest.mark.asyncio
    async def test_get_by_identifier_is_case_insensitive(self):
        session = Mock()
        session.execute = AsyncMock(return_value=Mock())
        crud = UserCRUD(session)

        await crud.get_by_identifier("John.Doe@Example.com")

        statement = session.execute.await_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
        assert "lower(users.identifier) = 'john.doe@example.com'" in str(compiled)


class TestCreate:
    @pytest.mark.asyncio
    async def test_create_success(
        self,
        mock_user_service,
        mock_user_crud,
        mock_audit_log_handler,
    ):
        # Only ik_service_account provider is allowed to be created
        user_body = {
            "identifier": "test_user",
            "password": "password123",
        }
        user_create = UserCreate.model_validate(user_body)
        expected_user_body = user_create.model_dump(exclude_unset=True)
        expected_user_body["created_by"] = "user1"

        requester = Mock(spec=UserDTO)
        requester.id = "user1"

        new_user = User(
            id=uuid4(),
            identifier="test_user",
            provider="ik_service_account",
            created_at=datetime.now(),
            updated_at=datetime.now(),
            deactivated=False,
        )
        mock_user_crud.create.return_value = new_user
        mock_user_crud.get_by_id.return_value = new_user

        # monkeypatch.setattr(UserResponse, "model_validate", Mock(return_value=mocked_user_response))

        result = await mock_user_service.create_user(user_create, requester)

        # mock_user_crud.create.assert_awaited_once_with(expected_user_body)

        mock_audit_log_handler.create_log.assert_awaited_once_with(new_user.id, requester.id, "create")

        assert result.id == new_user.id
        assert result.identifier == new_user.identifier
        assert result.provider == "ik_service_account"

    @pytest.mark.asyncio
    async def test_create_error(self, mock_user_service, mock_user_crud):
        user_body = {
            "identifier": "test_user",
            "password": "password123",
        }

        user_create = UserCreate.model_validate(user_body)

        requester = Mock(spec=UserDTO)
        requester.id = "user1"

        error = RuntimeError("create fail")
        mock_user_crud.create.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_user_service.create_user(user_create, requester)

        assert exc.value is error
        mock_user_crud.create.assert_awaited_once()


class TestUpdate:
    @pytest.mark.asyncio
    async def test_update_success(
        self,
        mock_user_service,
        mock_user_crud,
        mock_audit_log_handler,
        mocked_user,
    ):
        user_update = UserUpdate(description="User description Updated")
        existing_user = mocked_user

        updated_user = User(
            id=existing_user.id,
            identifier="test_user",
            description="User description Updated",
        )

        mock_user_crud.get_by_id.return_value = existing_user
        mock_user_crud.update.return_value = updated_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        result = await mock_user_service.update_user(user_id=USER_ID, user=user_update, requester=requester)

        mock_user_crud.get_by_id.assert_awaited_once_with(USER_ID)
        mock_user_crud.update.assert_awaited_once_with(existing_user, user_update.model_dump(exclude_unset=True))

        mock_audit_log_handler.create_log.assert_awaited_once_with(updated_user.id, requester.id, ModelActions.UPDATE)

        assert result.id == updated_user.id

    @pytest.mark.asyncio
    async def test_update_user_does_not_exist(self, mock_user_service, mock_user_crud):
        user_update = Mock(spec=UserUpdate)
        requester = Mock(spec=UserDTO)

        mock_user_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound) as exc:
            await mock_user_service.update_user(user_id=USER_ID, user=user_update, requester=requester)

        assert str(exc.value) == "User not found"

    @pytest.mark.asyncio
    async def test_update_error(self, mock_user_service, mock_user_crud):
        user_update = Mock(spec=UserUpdate)
        user_update.password = None
        requester = Mock(spec=UserDTO)
        existing_user = User(id=uuid4(), identifier="Test User")
        mock_user_crud.get_by_id.return_value = existing_user

        error = RuntimeError("update fail")
        mock_user_crud.update.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_user_service.update_user(user_id=USER_ID, user=user_update, requester=requester)

        assert exc.value is error


class TestDeleteUser:
    @pytest.fixture(autouse=True)
    def mock_casbin(self, monkeypatch):
        enforcer = Mock()
        enforcer.send_reload_event = AsyncMock()
        monkeypatch.setattr("core.users.service.CasbinEnforcer", Mock(return_value=enforcer))
        return enforcer

    @pytest.mark.asyncio
    async def test_delete_service_account_success(
        self, mock_user_service, mock_user_crud, mock_audit_log_handler, mocked_user, mock_casbin
    ):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        await mock_user_service.delete_user(user_id=mocked_user.id, requester=requester)

        mock_user_crud.delete_user_references.assert_awaited_once_with(mocked_user.id)
        mock_user_crud.delete.assert_awaited_once_with(mocked_user)
        mock_audit_log_handler.create_log.assert_awaited_once_with(mocked_user.id, requester.id, ModelActions.DELETE)
        mock_casbin.send_reload_event.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_delete_regular_user_rejected(self, mock_user_service, mock_user_crud, mocked_user):
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        with pytest.raises(ValueError, match="Only service accounts can be deleted"):
            await mock_user_service.delete_user(user_id=mocked_user.id, requester=requester)

        mock_user_crud.delete.assert_not_awaited()
        mock_user_crud.delete_user_references.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_self_rejected(self, mock_user_service, mock_user_crud, mocked_user):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = mocked_user.id

        with pytest.raises(ValueError, match="cannot delete your own account"):
            await mock_user_service.delete_user(user_id=mocked_user.id, requester=requester)

        mock_user_crud.delete.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_user_not_found(self, mock_user_service, mock_user_crud):
        mock_user_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound):
            await mock_user_service.delete_user(user_id=uuid4(), requester=Mock(spec=UserDTO))

    @pytest.mark.asyncio
    async def test_delete_referenced_service_account(
        self, mock_user_service, mock_user_crud, mock_audit_log_handler, mocked_user
    ):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.delete.side_effect = IntegrityError("stmt", {}, Exception("fk violation"))
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        with pytest.raises(DependencyError):
            await mock_user_service.delete_user(user_id=mocked_user.id, requester=requester)

        mock_audit_log_handler.create_log.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_blocked_by_created_entities(self, mock_user_service, mock_user_crud, mocked_user):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_deletion_impact.return_value = {
            "delete": {"audit_logs": 3},
            "clear": {},
            "block": {"resources": 2},
        }
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        with pytest.raises(DependencyError, match="2 resources"):
            await mock_user_service.delete_user(user_id=mocked_user.id, requester=requester)

        mock_user_crud.delete_user_references.assert_not_awaited()
        mock_user_crud.delete.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_get_deletion_impact(self, mock_user_service, mock_user_crud, mocked_user):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_deletion_impact.return_value = {
            "delete": {"tasks": 1, "audit_logs": 3},
            "clear": {"task_queue": 4},
            "block": {},
        }
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        impact = await mock_user_service.get_deletion_impact(mocked_user.id, requester)

        assert [(i.table, i.count) for i in impact.deleted] == [("audit_logs", 3), ("tasks", 1)]
        assert [(i.table, i.count) for i in impact.cleared] == [("task_queue", 4)]
        assert impact.blocking == []


class TestGetActions:
    @pytest.fixture(autouse=True)
    def mock_actions(self, monkeypatch):
        monkeypatch.setattr(
            "core.users.service.get_user_actions",
            AsyncMock(return_value=[ModelActions.EDIT, ModelActions.DELETE, ModelActions.REMOVE_ACCESS]),
        )

    @pytest.mark.asyncio
    async def test_service_account_can_be_deleted(self, mock_user_service, mock_user_crud, mocked_user):
        mocked_user.provider = "ik_service_account"
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        actions = await mock_user_service.get_actions(mocked_user.id, requester)

        assert actions == [ModelActions.EDIT, ModelActions.DELETE, ModelActions.REMOVE_ACCESS]

    @pytest.mark.asyncio
    async def test_regular_user_cannot_be_deleted(self, mock_user_service, mock_user_crud, mocked_user):
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        actions = await mock_user_service.get_actions(mocked_user.id, requester)

        assert actions == [ModelActions.EDIT, ModelActions.REMOVE_ACCESS]

    @pytest.mark.asyncio
    async def test_own_access_cannot_be_removed(self, mock_user_service, mock_user_crud, mocked_user):
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = mocked_user.id

        actions = await mock_user_service.get_actions(mocked_user.id, requester)

        assert actions == [ModelActions.EDIT]

    @pytest.mark.asyncio
    async def test_non_admin_gets_no_actions(self, mock_user_service, mock_user_crud, mocked_user, monkeypatch):
        monkeypatch.setattr("core.users.service.get_user_actions", AsyncMock(return_value=[]))
        mock_user_crud.get_by_id.return_value = mocked_user
        requester = Mock(spec=UserDTO)
        requester.id = uuid4()

        assert await mock_user_service.get_actions(mocked_user.id, requester) == []


class TestGetUserActionsFunction:
    @pytest.mark.asyncio
    async def test_super_admin_can_remove_access(self, monkeypatch):
        monkeypatch.setattr("core.users.functions.user_is_super_admin", AsyncMock(return_value=True))

        assert ModelActions.REMOVE_ACCESS in await get_user_actions(Mock(spec=UserDTO))

    @pytest.mark.asyncio
    async def test_non_admin_cannot_remove_access(self, monkeypatch):
        monkeypatch.setattr("core.users.functions.user_is_super_admin", AsyncMock(return_value=False))

        assert await get_user_actions(Mock(spec=UserDTO)) == []


def _requester(user_id=None, primary_id=None):
    requester = Mock(spec=UserDTO)
    requester.id = user_id or uuid4()
    requester.primary_account = [Mock(id=primary_id)] if primary_id else []
    return requester


class TestRemoveAccess:
    @pytest.fixture(autouse=True)
    def mock_casbin(self, monkeypatch):
        enforcer = Mock()
        enforcer.send_reload_event = AsyncMock()
        monkeypatch.setattr("core.users.service.CasbinEnforcer", Mock(return_value=enforcer))
        return enforcer

    @pytest.mark.asyncio
    async def test_removes_access_of_linked_accounts_and_logs_it(
        self, mock_user_service, mock_user_crud, mock_audit_log_handler, mocked_user, mock_casbin
    ):
        secondary_id = uuid4()
        project_id, service_id, token_id = str(uuid4()), str(uuid4()), str(uuid4())
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_account_group_ids.return_value = [mocked_user.id, secondary_id]
        mock_user_crud.delete_user_access.return_value = {
            "policies": [f"g, user:{mocked_user.id}, admins", f"p, user:{mocked_user.id}, project:{project_id}, admin"],
            "project_owners": [project_id],
            "service_owners": [service_id],
            "subscriptions": ["resource:*"],
            "personal_access_tokens": [token_id],
        }
        requester = _requester()

        result = await mock_user_service.remove_access(mocked_user.id, requester)

        mock_user_crud.get_account_group_ids.assert_awaited_once_with(mocked_user.id)
        mock_user_crud.delete_user_access.assert_awaited_once_with([mocked_user.id, secondary_id])
        assert result.account_ids == [mocked_user.id, secondary_id]
        assert [(item.category, item.count) for item in result.removed] == [
            ("policies", 2),
            ("project_owners", 1),
            ("service_owners", 1),
            ("subscriptions", 1),
            ("personal_access_tokens", 1),
        ]

        mock_audit_log_handler.create_log.assert_awaited_once()
        args, kwargs = mock_audit_log_handler.create_log.await_args
        assert args == (mocked_user.id, requester.id, ModelActions.REMOVE_ACCESS)
        metadata = kwargs["action_metadata"]
        assert metadata["account_ids"] == [str(mocked_user.id), str(secondary_id)]
        assert metadata["removed"]["project_owners"] == {"count": 1, "ids": [project_id]}
        assert metadata["removed"]["service_owners"] == {"count": 1, "ids": [service_id]}
        assert metadata["removed"]["subscriptions"] == {"count": 1, "ids": ["resource:*"]}
        assert metadata["removed"]["personal_access_tokens"] == {"count": 1, "ids": [token_id]}
        assert metadata["removed"]["policies"]["count"] == 2
        mock_casbin.send_reload_event.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_is_idempotent(
        self, mock_user_service, mock_user_crud, mock_audit_log_handler, mocked_user, mock_casbin
    ):
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_account_group_ids.return_value = [mocked_user.id]
        mock_user_crud.delete_user_access.return_value = {category: [] for category in ACCESS_CATEGORIES}

        result = await mock_user_service.remove_access(mocked_user.id, _requester())

        assert all(item.count == 0 and item.ids == [] for item in result.removed)
        metadata = mock_audit_log_handler.create_log.await_args.kwargs["action_metadata"]
        assert all(entry == {"count": 0, "ids": []} for entry in metadata["removed"].values())
        mock_casbin.send_reload_event.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_own_access_rejected(self, mock_user_service, mock_user_crud, mocked_user):
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_account_group_ids.return_value = [mocked_user.id]

        with pytest.raises(ValueError, match="cannot remove your own access"):
            await mock_user_service.remove_access(mocked_user.id, _requester(user_id=mocked_user.id))

        mock_user_crud.delete_user_access.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_linked_account_of_requester_rejected(self, mock_user_service, mock_user_crud, mocked_user):
        """The requester can't remove the access of an account in its own account group."""
        mock_user_crud.get_by_id.return_value = mocked_user
        mock_user_crud.get_account_group_ids.return_value = [mocked_user.id]

        with pytest.raises(ValueError, match="cannot remove your own access"):
            await mock_user_service.remove_access(mocked_user.id, _requester(primary_id=mocked_user.id))

        mock_user_crud.delete_user_access.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_user_not_found(self, mock_user_service, mock_user_crud):
        mock_user_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound):
            await mock_user_service.remove_access(uuid4(), _requester())

        mock_user_crud.delete_user_access.assert_not_awaited()


class TestUserCRUDDeleteUserAccess:
    @staticmethod
    def _result(rows):
        result = Mock()
        result.all.return_value = rows
        result.scalars.return_value.all.return_value = rows
        return result

    @pytest.mark.asyncio
    async def test_deletes_access_rows_of_all_accounts(self):
        import graphql_api.schema  # noqa: F401  # registers every table on Base.metadata

        user_id, secondary_id = uuid4(), uuid4()
        project_id, service_id, token_id, entity_id = uuid4(), uuid4(), uuid4(), uuid4()
        session = Mock()
        session.execute = AsyncMock(
            side_effect=[
                self._result([("p", f"user:{user_id}", f"project:{project_id}", "admin", None, None, None)]),
                self._result([project_id, project_id]),
                self._result([service_id]),
                self._result([("resource", entity_id), ("project", None)]),
                self._result([token_id]),
            ]
        )

        removed = await UserCRUD(session).delete_user_access([user_id, secondary_id])

        assert removed == {
            "policies": [f"p, user:{user_id}, project:{project_id}, admin"],
            "project_owners": [str(project_id)],
            "service_owners": [str(service_id)],
            "subscriptions": sorted([f"resource:{entity_id}", "project:*"]),
            "personal_access_tokens": [str(token_id)],
        }

        statements = [
            str(call.args[0].compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
            for call in session.execute.await_args_list
        ]
        assert statements[0].startswith("DELETE FROM casbin_rules WHERE casbin_rules.v0 IN")
        assert f"'user:{user_id}'" in statements[0] and f"'user:{secondary_id}'" in statements[0]
        for statement, table in zip(
            statements[1:],
            ["project_owners", "service_owners", "subscriptions", "personal_access_tokens"],
            strict=True,
        ):
            assert statement.startswith(f"DELETE FROM {table} WHERE {table}.user_id IN")
            assert str(user_id) in statement and str(secondary_id) in statement
        # Only access is removed: the user row, history and created entities stay
        assert not any("DELETE FROM users" in s or "audit_logs" in s for s in statements)


class TestLinkUserAccount:
    @pytest.mark.asyncio
    async def test_link_user_account_success_new_link(
        self, mock_user_service, mock_user_crud, mock_audit_log_handler, mock_user_dto
    ):
        """Test successful linking of two users where no prior links exist."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(
            id=primary_id,
            identifier="primary_user",
            provider="test_provider",
            is_primary=False,
            primary_account=[],
            secondary_accounts=[],
            deactivated=False,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        mock_secondary_user = User(
            id=secondary_id,
            identifier="secondary_user",
            provider="test_provider",
            is_primary=False,
            primary_account=[],
            secondary_accounts=[],
            deactivated=False,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        result = await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)

        assert result.id == primary_id
        assert result.provider == "test_provider"

        assert mock_user_crud.get_by_id.await_count == 2

        mock_user_crud.update.assert_awaited_once_with(
            mock_primary_user,
            {"secondary_accounts": [secondary_id], "is_primary": True},
        )
        mock_user_crud.refresh.assert_awaited_once_with(mock_primary_user)
        mock_audit_log_handler.create_log.assert_awaited_once_with(primary_id, mock_user_dto.id, "link_accounts")

    @pytest.mark.asyncio
    async def test_link_user_account_success_existing_secondary(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test successful linking when primary user already has other secondary accounts."""
        primary_id = uuid4()
        existing_secondary_id = uuid4()
        new_secondary_id = uuid4()

        existing_secondary_user = User(
            id=existing_secondary_id,
            identifier="existing_sec",
            provider="p",
            deactivated=False,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        mock_primary_user = User(
            id=primary_id,
            identifier="primary",
            provider="p",
            secondary_accounts=[existing_secondary_user],
            is_primary=True,
            deactivated=False,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        mock_new_secondary_user = User(id=new_secondary_id, identifier="new_sec", provider="p")

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_new_secondary_user]

        result = await mock_user_service.link_accounts(primary_id, new_secondary_id, mock_user_dto)

        assert result.id == primary_id
        assert result.provider == "p"

        mock_user_crud.update.assert_awaited_once_with(
            mock_primary_user,
            {"secondary_accounts": [existing_secondary_id, new_secondary_id], "is_primary": True},
        )
        mock_user_crud.refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_link_user_account_primary_not_found(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if primary user is not found."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_user_crud.get_by_id.side_effect = [None, User(id=secondary_id)]  # Primary not found

        with pytest.raises(EntityNotFound) as exc_info:
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        assert str(exc_info.value) == "User not found"
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_secondary_not_found(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if secondary user is not found."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_user_crud.get_by_id.side_effect = [User(id=primary_id), None]  # Secondary not found

        with pytest.raises(EntityNotFound) as exc_info:
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        assert str(exc_info.value) == "User not found"
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_self_link(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if attempting to link a user to themselves."""
        user_id = uuid4()
        mock_user = User(id=user_id, identifier="self_user", provider="p")

        mock_user_crud.get_by_id.side_effect = [mock_user, mock_user]  # Both calls return same user

        with pytest.raises(ValueError, match="Cannot link a user to themselves"):
            await mock_user_service.link_accounts(user_id, user_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_primary_deactivated(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if primary user is deactivated."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id, deactivated=True)
        mock_secondary_user = User(id=secondary_id)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Cannot link deactivated accounts"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_secondary_deactivated(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if secondary user is deactivated."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id)
        mock_secondary_user = User(id=secondary_id, deactivated=True)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Cannot link deactivated accounts"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_secondary_is_primary(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if the secondary user is already marked as a primary."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id)
        mock_secondary_user = User(id=secondary_id, is_primary=True)  # Secondary is already primary

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Cannot link a primary user as a secondary account"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_secondary_already_has_primary(
        self, mock_user_service, mock_user_crud, mock_user_dto
    ):
        """Test linking fails if secondary user already has a primary account."""
        primary_id = uuid4()
        secondary_id = uuid4()
        existing_linked_primary_id = uuid4()

        mock_primary_user = User(id=primary_id)
        # Secondary user is already linked to another primary
        mock_secondary_user = User(id=secondary_id, primary_account=[User(id=existing_linked_primary_id)])

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Secondary user already has a primary account"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_primary_is_already_secondary(
        self, mock_user_service, mock_user_crud, mock_user_dto
    ):
        """Test linking fails if the primary user is already a secondary account for someone else."""
        primary_id = uuid4()
        secondary_id = uuid4()
        another_primary_id = uuid4()

        # Primary user is already linked as a secondary to another account
        mock_primary_user = User(id=primary_id, primary_account=[User(id=another_primary_id)])
        mock_secondary_user = User(id=secondary_id)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Secondary user cannot be linked as primary"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_user_account_already_linked(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if accounts are already linked."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_secondary_user = User(id=secondary_id, identifier="sec", provider="p")
        # Primary user already has this secondary account linked
        mock_primary_user = User(
            id=primary_id, identifier="prim", provider="p", secondary_accounts=[mock_secondary_user]
        )

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Secondary user already has a primary account"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_link_service_account(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test linking fails if primary user is deactivated."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id, deactivated=True, provider="ik_service_account")
        mock_secondary_user = User(id=secondary_id)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Cannot link 'ik_service_account' users"):
            await mock_user_service.link_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()


class TestUnlinkUserAccount:
    @pytest.mark.asyncio
    async def test_unlink_accounts_success_single_secondary(
        self,
        mock_user_service,
        mock_user_crud,
        mock_audit_log_handler,
        mock_user_dto,
        monkeypatch,
        mocked_user_response,
    ):
        """Test successful unlinking where primary user has only one secondary."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_secondary_user = User(id=secondary_id, is_primary=False, primary_account=[], secondary_accounts=[])
        mock_primary_user = User(id=primary_id, is_primary=True, secondary_accounts=[mock_secondary_user])
        mock_secondary_user.primary_account.append(mock_primary_user)  # Link back for secondary user

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]
        mocked_validate = Mock(return_value=mocked_user_response)
        monkeypatch.setattr(
            UserResponse,
            "model_validate",
            mocked_validate,
        )

        await mock_user_service.unlink_accounts(primary_id, secondary_id, mock_user_dto)

        mock_user_crud.get_by_id.assert_any_call(primary_id)
        mock_user_crud.get_by_id.assert_any_call(secondary_id)
        assert mock_user_crud.get_by_id.await_count == 2

        # Assert update for primary user
        mock_user_crud.update.assert_any_call(
            mock_primary_user,
            {"secondary_accounts": [], "is_primary": False},
        )
        # Assert update for secondary user
        mock_user_crud.update.assert_any_call(
            mock_secondary_user,
            {"primary_account": [], "is_primary": False},
        )
        assert mock_user_crud.update.await_count == 2

        mock_user_crud.refresh.assert_any_call(mock_primary_user)
        mock_user_crud.refresh.assert_any_call(mock_secondary_user)
        assert mock_user_crud.refresh.await_count == 2

        mock_audit_log_handler.create_log.assert_any_call(primary_id, mock_user_dto.id, "unlink_accounts")
        mock_audit_log_handler.create_log.assert_any_call(secondary_id, mock_user_dto.id, "unlink_accounts")
        assert mock_audit_log_handler.create_log.await_count == 2

    @pytest.mark.asyncio
    async def test_unlink_accounts_success_multiple_secondaries(
        self,
        mock_user_service,
        mock_user_crud,
        mock_audit_log_handler,
        mock_user_dto,
        monkeypatch,
        mocked_user_response,
    ):
        """Test successful unlinking where primary user has multiple secondaries."""
        primary_id = uuid4()
        secondary_id_to_unlink = uuid4()
        other_secondary_id = uuid4()

        mock_secondary_to_unlink = User(id=secondary_id_to_unlink)
        mock_other_secondary = User(id=other_secondary_id)

        mock_primary_user = User(
            id=primary_id, is_primary=True, secondary_accounts=[mock_secondary_to_unlink, mock_other_secondary]
        )
        mock_secondary_to_unlink.primary_account.append(mock_primary_user)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_to_unlink]
        mocked_validate = Mock(return_value=mocked_user_response)
        monkeypatch.setattr(
            UserResponse,
            "model_validate",
            mocked_validate,
        )

        await mock_user_service.unlink_accounts(primary_id, secondary_id_to_unlink, mock_user_dto)

        mock_user_crud.update.assert_any_call(
            mock_primary_user,
            {"secondary_accounts": [other_secondary_id], "is_primary": True},
        )
        mock_user_crud.update.assert_any_call(
            mock_secondary_to_unlink,
            {"primary_account": [], "is_primary": False},
        )
        assert mock_user_crud.update.await_count == 2

        mock_audit_log_handler.create_log.assert_any_call(primary_id, mock_user_dto.id, "unlink_accounts")
        mock_audit_log_handler.create_log.assert_any_call(secondary_id_to_unlink, mock_user_dto.id, "unlink_accounts")

    @pytest.mark.asyncio
    async def test_unlink_accounts_primary_not_found(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test unlinking fails if primary user is not found."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_user_crud.get_by_id.side_effect = [None, User(id=secondary_id)]

        with pytest.raises(EntityNotFound) as exc_info:
            await mock_user_service.unlink_accounts(primary_id, secondary_id, mock_user_dto)
        assert str(exc_info.value) == "User not found"
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unlink_accounts_secondary_not_found(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test unlinking fails if secondary user is not found."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_user_crud.get_by_id.side_effect = [User(id=primary_id), None]

        with pytest.raises(EntityNotFound) as exc_info:
            await mock_user_service.unlink_accounts(primary_id, secondary_id, mock_user_dto)
        assert str(exc_info.value) == "User not found"
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unlink_accounts_self_unlink(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test unlinking fails if attempting to unlink a user from themselves."""
        user_id = uuid4()
        mock_user = User(id=user_id)

        mock_user_crud.get_by_id.side_effect = [mock_user, mock_user]

        with pytest.raises(ValueError, match="Cannot unlink a user from themselves"):
            await mock_user_service.unlink_accounts(user_id, user_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unlink_accounts_primary_not_primary_account(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test unlinking fails if the primary user is not marked as a primary account."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id, is_primary=False)  # Not a primary
        mock_secondary_user = User(id=secondary_id)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Primary user must be a primary account"):
            await mock_user_service.unlink_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unlink_accounts_not_linked(self, mock_user_service, mock_user_crud, mock_user_dto):
        """Test unlinking fails if the accounts are not actually linked."""
        primary_id = uuid4()
        secondary_id = uuid4()

        mock_primary_user = User(id=primary_id, is_primary=True, secondary_accounts=[])  # No secondary accounts
        mock_secondary_user = User(id=secondary_id)

        mock_user_crud.get_by_id.side_effect = [mock_primary_user, mock_secondary_user]

        with pytest.raises(ValueError, match="Secondary user is not linked to the primary user"):
            await mock_user_service.unlink_accounts(primary_id, secondary_id, mock_user_dto)
        mock_user_crud.update.assert_not_awaited()
