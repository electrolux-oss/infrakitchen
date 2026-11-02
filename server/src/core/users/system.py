"""Users that own work started by the platform itself, e.g. scheduled drift checks or cost syncs."""

from sqlalchemy.ext.asyncio import AsyncSession

from core.users.crud import UserCRUD
from core.users.model import UserDTO
from core.users.schema import UserCreateWithProvider
from core.utils.model_tools import model_db_dump

# not an auth provider, so nobody can log in as a system user
SYSTEM_USER_PROVIDER = "system"


async def get_or_create_system_user(
    session: AsyncSession,
    identifier: str,
    first_name: str,
    last_name: str,
    display_name: str,
    description: str,
) -> UserDTO:
    """The system user ``identifier``, created when missing; the caller commits.

    Looked up with its provider: a user of a real provider may have the same identifier.
    """
    crud = UserCRUD(session=session)
    user = await crud.get_one(filter={"identifier": identifier, "provider": SYSTEM_USER_PROVIDER})
    if user is None:
        created = await crud.create(
            model_db_dump(
                UserCreateWithProvider(
                    identifier=identifier,
                    email=None,
                    first_name=first_name,
                    last_name=last_name,
                    display_name=display_name,
                    description=description,
                    provider=SYSTEM_USER_PROVIDER,
                )
            )
        )
        user = await crud.get_by_id(created.id)
    if user is None:
        raise RuntimeError(f"The system user {identifier} was not created")
    return UserDTO.model_validate(user)
