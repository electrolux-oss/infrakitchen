import logging
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core.audit_logs.handler import AuditLogHandler
from core.constants import ModelActions
from core.database import FieldSpec
from core.casbin.enforcer import CasbinEnforcer
from core.errors import DependencyError, EntityNotFound
from core.models.encrypted_secret import EncryptedSecretStr
from core.users.functions import get_user_actions
from core.utils.model_tools import model_db_dump
from core.utils.password_manager import hash_new_password
from .accounts import primary_user_id
from .crud import ACCESS_CATEGORIES, UserCRUD
from core.users.model import User, UserDTO
from .schema import (
    UserAccessRemoval,
    UserAccessRemovalItem,
    UserCreate,
    UserCreateWithProvider,
    UserDeletionImpact,
    UserDeletionImpactItem,
    UserMetadata,
    UserResponse,
    UserUpdate,
)


logger = logging.getLogger(__name__)

SERVICE_ACCOUNT_PROVIDER = "ik_service_account"


class UserService:
    """
    UserService implements all required business-logic. It uses additional services and utils as helpers
    e.g. UserCRUD for crud operations, RevisionHandler for handling revisions, EventSender to send an event, etc
    """

    def __init__(
        self,
        crud: UserCRUD,
        audit_log_handler: AuditLogHandler | None = None,
    ):
        self.crud: UserCRUD = crud
        self.audit_log_handler: AuditLogHandler | None = audit_log_handler

    async def get_dto_by_id(self, user_id: str | UUID) -> UserDTO | None:
        user = await self.crud.get_by_id(user_id)
        if user is None:
            return None
        return UserDTO.model_validate(user)

    async def get_by_id(self, user_id: str | UUID) -> UserResponse | None:
        user = await self.crud.get_by_id(user_id)
        if user is None:
            return None
        return UserResponse.model_validate(user)

    async def get_all(self, **kwargs) -> list[UserResponse]:
        users = await self.crud.get_all(**kwargs)
        return [UserResponse.model_validate(user) for user in users]

    async def count(self, filter: dict[str, Any] | None = None) -> int:
        return await self.crud.count(filter=filter)

    async def query_by_id(self, user_id: str | UUID, fields: FieldSpec | None = None) -> User | None:
        """Return the ORM model directly, with optimized loading based on requested fields."""
        return await self.crud.get_by_id(user_id, fields=fields)

    async def query_all(
        self,
        filter: dict[str, Any] | None = None,
        range: tuple[int, int] | None = None,
        sort: tuple[str, str] | None = None,
        fields: FieldSpec | None = None,
    ) -> list[User]:
        """Return ORM models directly, with optimized loading based on requested fields."""
        return await self.crud.get_all(filter=filter, range=range, sort=sort, fields=fields)

    async def get_user_by_identifier(self, identifier: str) -> UserDTO | None:
        result = await self.crud.get_by_identifier(identifier)
        if result:
            return UserDTO.model_validate(result)
        return None

    async def create_user_if_not_exists(self, user: UserCreateWithProvider) -> UserDTO:
        result = await self.get_user_by_identifier(user.identifier)
        if not result:
            query = await self.crud.create(model_db_dump(user))
            if not query:
                raise ValueError("User could not be created")
            created_user = await self.crud.get_by_id(query.id)
            result = UserDTO.model_validate(created_user)

        return UserDTO.model_validate(result)

    async def create_user(self, user: UserCreate, requester: UserDTO) -> User:
        """
        Create a new user.
        Only ik_service_account provider is allowed.
        :param user: UserCreate to create
        :param requester: User who creates the user
        :return: ORM user entity
        """
        assert user.password, "Password is required"
        user_password = user.password.get_decrypted_value()

        if not user_password:
            raise ValueError("Password is required")

        if len(user_password) < 8:
            raise ValueError("Password must be at least 8 characters long")

        salt, password = hash_new_password(user_password)

        user.password = EncryptedSecretStr(f"{salt}${password}")

        body = model_db_dump(user)
        body["provider"] = "ik_service_account"
        new_user = await self.crud.create(body)
        result = await self.crud.get_by_id(new_user.id)

        if not result:
            raise ValueError("User could not be created")

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(new_user.id, requester.id, ModelActions.CREATE)
        return result

    async def update_user(self, user_id: UUID | str, user: UserUpdate, requester: UserDTO) -> User:
        """
        Update an existing user.
        :param user_id: ID of the user to update
        :param user: User to update
        :param requester: User who updates the user
        :return: Updated ORM user entity
        """
        existing_user = await self.crud.get_by_id(user_id)

        if not existing_user:
            raise EntityNotFound("User not found")

        # Only allow password update for ik_service_account provider and if password is provided in the request
        if existing_user.provider != "ik_service_account" and user.password is not None:
            raise ValueError("Password can only be updated for 'ik_service_account' users")

        if existing_user.provider == "ik_service_account" and user.password and user.password.get_decrypted_value():
            salt, password = hash_new_password(user.password.get_decrypted_value())
            user.password = EncryptedSecretStr(f"{salt}${password}")
            body = model_db_dump(user, exclude_defaults=True, exclude_none=True)
        else:
            body = model_db_dump(user, exclude_fields={"password"}, exclude_defaults=True, exclude_none=True)

        await self.crud.update(existing_user, body)

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(existing_user.id, requester.id, ModelActions.UPDATE)

        await self.crud.refresh(existing_user)
        return existing_user

    async def update_user_meta(self, user_id: UUID, meta: UserMetadata) -> User:
        """
        Update user meta information.
        :param user_id: ID of the user to update
        :param meta: Meta information to update
        :return: Updated user
        """
        existing_user = await self.crud.get_by_id(user_id)

        if not existing_user:
            raise EntityNotFound("User not found")

        existing_meta = existing_user.meta or {}
        body = UserMetadata.model_dump(meta, exclude_none=True)

        existing_meta.update(body)
        UserMetadata.model_validate(existing_meta)  # validate the updated meta

        await self.crud.update(existing_user, {"meta": existing_meta})
        return existing_user

    async def _get_deletable_user(self, user_id: str | UUID, requester: UserDTO) -> User:
        existing_user = await self.crud.get_by_id(user_id)
        if not existing_user:
            raise EntityNotFound("User not found")

        if existing_user.provider != SERVICE_ACCOUNT_PROVIDER:
            raise ValueError("Only service accounts can be deleted, other users can only be deactivated")

        if str(existing_user.id) == str(requester.id):
            raise ValueError("You cannot delete your own account")
        return existing_user

    async def get_deletion_impact(self, user_id: str | UUID, requester: UserDTO) -> UserDeletionImpact:
        """
        Preview what deleting a service account does: which rows are deleted, which references are cleared
        and which created entities block the deletion.
        """
        existing_user = await self._get_deletable_user(user_id, requester)
        impact = await self.crud.get_deletion_impact(existing_user.id)
        return UserDeletionImpact(
            deleted=[UserDeletionImpactItem(table=t, count=c) for t, c in sorted(impact["delete"].items())],
            cleared=[UserDeletionImpactItem(table=t, count=c) for t, c in sorted(impact["clear"].items())],
            blocking=[UserDeletionImpactItem(table=t, count=c) for t, c in sorted(impact["block"].items())],
        )

    async def delete_user(self, user_id: str | UUID, requester: UserDTO) -> None:
        """
        Delete a service account together with its personal data and activity history.
        Regular users can only be deactivated.
        :param user_id: ID of the user to delete
        :param requester: User who deletes the user
        """
        impact = await self.get_deletion_impact(user_id, requester)
        if impact.blocking:
            raise DependencyError(
                message="Cannot delete service account, it created entities that still exist: "
                + ", ".join(f"{item.count} {item.table}" for item in impact.blocking),
                metadata=[{"entityName": item.table, "count": item.count} for item in impact.blocking],
            )

        existing_user = await self._get_deletable_user(user_id, requester)
        await self.crud.delete_user_references(existing_user.id)
        try:
            await self.crud.delete(existing_user)
        except IntegrityError as e:
            raise DependencyError("Service account is still referenced by other entities") from e

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(existing_user.id, requester.id, ModelActions.DELETE)

        await CasbinEnforcer().send_reload_event()

    async def get_actions(self, user_id: str | UUID, requester: UserDTO) -> list[str]:
        user = await self.crud.get_by_id(user_id)
        if not user:
            raise EntityNotFound("User not found")
        actions = await get_user_actions(requester)
        is_self = str(user.id) == str(requester.id)
        if user.provider != SERVICE_ACCOUNT_PROVIDER or is_self:
            actions = [action for action in actions if action != ModelActions.DELETE]
        if is_self:
            actions = [action for action in actions if action != ModelActions.REMOVE_ACCESS]
        return actions

    async def remove_access(self, user_id: str | UUID, requester: UserDTO) -> UserAccessRemoval:
        """
        Remove everything that grants the user access or keeps it involved: policies and role assignments,
        project and service ownerships, notification subscriptions and personal access tokens.
        Linked accounts share their access, so the whole account group (primary and secondaries) is cleared.
        The account itself, its activity history and created entities are kept.
        :param user_id: ID of the user
        :param requester: Admin who removes the access
        :return: What was removed, per category
        """
        existing_user = await self.crud.get_by_id(user_id)
        if not existing_user:
            raise EntityNotFound("User not found")

        account_ids = await self.crud.get_account_group_ids(existing_user.id)
        requester_ids = {str(requester.id), str(primary_user_id(requester))}
        if requester_ids & {str(account_id) for account_id in account_ids}:
            raise ValueError("You cannot remove your own access")

        removed = await self.crud.delete_user_access(account_ids)
        result = UserAccessRemoval(
            account_ids=account_ids,
            removed=[
                UserAccessRemovalItem(
                    category=category, count=len(removed.get(category, [])), ids=removed.get(category, [])
                )
                for category in ACCESS_CATEGORIES
            ],
        )

        summary = ", ".join(f"{item.count} {item.category}" for item in result.removed)
        logger.info(
            f"User {requester.id} removed access of user {existing_user.id} "
            f"(accounts: {', '.join(str(account_id) for account_id in account_ids)}): {summary}"
        )

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(
                existing_user.id,
                requester.id,
                ModelActions.REMOVE_ACCESS,
                action_metadata={
                    "account_ids": [str(account_id) for account_id in account_ids],
                    "removed": {item.category: {"count": item.count, "ids": item.ids} for item in result.removed},
                },
            )

        if removed.get("policies"):
            await CasbinEnforcer().send_reload_event()
        return result

    async def link_accounts(
        self, primary_user_id: str | UUID, secondary_user_id: str | UUID, requester: UserDTO
    ) -> User:
        """
        Link two user accounts together.
        :param primary_user_id: ID of the primary user
        :param secondary_user_id: ID of the secondary user
        :param requester: User who performs the linking
        :return: Updated primary user with linked secondary account
        """
        primary_user = await self.crud.get_by_id(primary_user_id)
        secondary_user = await self.crud.get_by_id(secondary_user_id)

        if not primary_user or not secondary_user:
            raise EntityNotFound("User not found")

        if primary_user.id == secondary_user.id:
            raise ValueError("Cannot link a user to themselves")

        if primary_user.provider == "ik_service_account" or secondary_user.provider == "ik_service_account":
            raise ValueError("Cannot link 'ik_service_account' users")

        if primary_user.deactivated or secondary_user.deactivated:
            raise ValueError("Cannot link deactivated accounts")

        if secondary_user.is_primary:
            raise ValueError("Cannot link a primary user as a secondary account")

        if secondary_user.primary_account:
            raise ValueError("Secondary user already has a primary account")

        if primary_user.primary_account:
            raise ValueError("Secondary user cannot be linked as primary")

        # Link accounts
        primary_user_dto = UserDTO.model_validate(primary_user)
        if secondary_user_id in [acc.id for acc in primary_user_dto.secondary_accounts]:
            raise ValueError("Accounts are already linked")

        body = {
            "secondary_accounts": [acc.id for acc in primary_user.secondary_accounts] + [secondary_user_id],
            "is_primary": True,
        }
        await self.crud.update(primary_user, body)
        await self.crud.refresh(primary_user)

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(primary_user.id, requester.id, "link_accounts")

        return primary_user

    async def unlink_accounts(
        self, primary_user_id: str | UUID, secondary_user_id: str | UUID, requester: UserDTO
    ) -> User:
        """
        Unlink two user accounts.
        :param primary_user_id: ID of the primary user
        :param secondary_user_id: ID of the secondary user
        :param requester: User who performs the unlinking
        :return: Updated primary user with unlinked secondary account
        """
        primary_user = await self.crud.get_by_id(primary_user_id)
        secondary_user = await self.crud.get_by_id(secondary_user_id)

        if not primary_user or not secondary_user:
            raise EntityNotFound("User not found")

        if primary_user.id == secondary_user.id:
            raise ValueError("Cannot unlink a user from themselves")

        if primary_user.is_primary is False:
            raise ValueError("Primary user must be a primary account")

        if any(str(acc.id) == str(secondary_user_id) for acc in primary_user.secondary_accounts) is False:
            raise ValueError("Secondary user is not linked to the primary user")

        # Unlink accounts
        body_secondary = {
            "primary_account": [],
            "is_primary": False,
        }

        secondary_accounts = [acc.id for acc in primary_user.secondary_accounts if acc.id != secondary_user_id]
        body_primary = {
            "secondary_accounts": secondary_accounts,
            "is_primary": True,
        }

        if len(secondary_accounts) == 0:
            body_primary["is_primary"] = False

        await self.crud.update(primary_user, body_primary)
        await self.crud.update(secondary_user, body_secondary)

        await self.crud.refresh(secondary_user)
        await self.crud.refresh(primary_user)

        if self.audit_log_handler:
            await self.audit_log_handler.create_log(primary_user.id, requester.id, "unlink_accounts")
            await self.audit_log_handler.create_log(secondary_user.id, requester.id, "unlink_accounts")

        return primary_user
