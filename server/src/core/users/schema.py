from datetime import datetime, UTC
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, model_validator

from ..models.encrypted_secret import EncryptedSecretStr


class UserMetadata(BaseModel):
    """
    ExtraUserInfo is a model for storing extra information about the user that is not included in the main User model.
    It can be used to store any additional information related to the user that doesn't fit into the predefined columns.
    """

    slack_id: str | None = Field(default=None, title="Slack ID")


class UserCreate(BaseModel):
    email: EmailStr | None = Field(default=None, title="Email")
    identifier: str = Field(..., title="Identifier", frozen=True)
    password: EncryptedSecretStr | None = Field(default=None, title="Password")
    first_name: str | None = Field(default=None, title="First name")
    last_name: str | None = Field(default=None, title="Last name")
    display_name: str | None = Field(default=None, title="Display name")
    deactivated: bool = Field(default=False, title="Deactivated")
    description: str | None = Field(default="", title="Description")


class UserCreateWithProvider(UserCreate):
    """
    UserCreateWithProvider is a request model for user creation with provider.
    It is used to create a new user with the specified provider by Auth provider.
    """

    provider: str = Field(..., title="Provider", frozen=True)


class UserResponse(BaseModel):
    """
    UserResponse is a response model for user.
    It is used to return user data to the client.
    """

    id: uuid.UUID = Field()
    email: EmailStr | None = Field(default=None, title="Email")
    identifier: str = Field(..., title="Identifier", frozen=True)
    first_name: str | None = Field(default=None, title="First name")
    last_name: str | None = Field(default=None, title="Last name")
    display_name: str | None = Field(default=None, title="Display name")
    provider: str = Field(..., title="Provider", frozen=True)
    is_primary: bool | None = Field(default=False, title="Is Primary")
    secondary_accounts: list["UserShort"] = Field(default_factory=list, title="Secondary accounts")
    primary_account: list["UserShort"] = Field(default_factory=list, title="Primary account for secondary users")
    deactivated: bool = Field(default=False, title="Deactivated")
    description: str | None = Field(default="", title="Description")
    meta: UserMetadata | None = Field(default=None, title="Extra user information")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), frozen=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "user"


class UserUpdate(BaseModel):
    password: EncryptedSecretStr | None = Field(default=None)
    deactivated: bool | None = Field(default=None)
    description: str | None = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def at_least_one_field_present(cls, values):
        if not isinstance(values, dict):
            return values
        if not any(values.get(field) not in (None, [], "") for field in UserUpdate.model_fields):
            raise ValueError("At least one field must be provided in User update.")
        return values


class UserShort(BaseModel):
    """
    UserShort is a response model for user with minimal information.
    It is used to return user data to the client in a compact form.
    """

    id: uuid.UUID = Field(...)
    identifier: str = Field(..., title="Identifier", frozen=True)
    deactivated: bool = Field(default=False, title="Deactivated")
    display_name: str | None = Field(default=None, title="Display name")
    provider: str = Field(..., title="Provider", frozen=True)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def _entity_name(self) -> str:
        return "user"


class UserDeletionImpactItem(BaseModel):
    table: str = Field(..., title="Table the rows belong to")
    count: int = Field(..., title="Number of rows")


class UserAccessRemovalItem(BaseModel):
    category: str = Field(..., title="What was removed, e.g. policies or project_owners")
    count: int = Field(..., title="Number of removed rows")
    ids: list[str] = Field(default_factory=list, title="Identifiers of the removed rows")


class UserAccessRemoval(BaseModel):
    account_ids: list[uuid.UUID] = Field(default_factory=list, title="The user and its linked accounts")
    removed: list[UserAccessRemovalItem] = Field(default_factory=list, title="Removed rows per category")


class UserDeletionImpact(BaseModel):
    deleted: list[UserDeletionImpactItem] = Field(default_factory=list, title="Rows deleted with the user")
    cleared: list[UserDeletionImpactItem] = Field(default_factory=list, title="Rows whose reference is cleared")
    blocking: list[UserDeletionImpactItem] = Field(
        default_factory=list, title="Entities created by the user that prevent deletion"
    )
