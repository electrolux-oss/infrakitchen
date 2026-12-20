from datetime import datetime
import json
import logging
import re
import time
from typing import Any

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from jwt.algorithms import ECAlgorithm
from sqlalchemy.exc import IntegrityError

from core.casbin.enforcer import CasbinEnforcer
from core.config import Settings
from core.dependencies import get_async_session
from core.errors import AccessUnauthorized, EntityExistsError
from core.audit_logs.functions import audit_permission_denial
from core.personal_access_tokens.model import PAT_PREFIX
from core.personal_access_tokens.scopes import (
    get_current_token_scopes,
    set_current_token_identity,
    set_current_token_scopes,
)
from core.request_context import client_ip, set_current_client_ip, set_current_user_agent
from core.permissions.dependencies import get_permission_service
from core.sso.dependencies import get_sso_service
from core.sso.service import SSOService
from core.users.dependencies import get_user_service
from core.users.functions import user_has_access_to_api
from core.users.schema import UserCreateWithProvider, UserResponse
from core.utils.json_encoder import JsonEncoder

from ..auth_providers import BackstageProviderConfig
from ..users import UserDTO

logger = logging.getLogger(__name__)

request_action_mapping = {
    "GET": ["read", "write", "admin"],
    "POST": ["write", "admin"],
    "PUT": ["write", "admin"],
    "PATCH": ["write", "admin"],
    "DELETE": ["write", "admin"],
}


async def check_api_permission(request: Request):
    if request.url.path == "/auth/me":
        return

    casbin_enforcer = CasbinEnforcer()
    if casbin_enforcer.enforcer is None:
        _ = await casbin_enforcer.get_enforcer()
    if casbin_enforcer.enforcer is None:
        raise HTTPException(status_code=500, detail="Casbin enforcer is not initialized")

    user: UserDTO | None = request.state.user
    if user is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    if user.deactivated is True:
        raise HTTPException(status_code=403, detail="Forbidden. User is deactivated")

    match = re.search(r"/api/([^/?]+)", request.url.path)
    if match:
        entity = match.group(1).removesuffix("s")  # singular form
    else:
        raise HTTPException(status_code=403, detail="Forbidden")

    if entity == "provider":
        if "kubernetes" in request.url.path:
            entity = "provider_kubernetes"

    if entity in (
        "resource",
        "resource_temp_state",
        "executor",
        "favorite",
        "provider_kubernetes",
        "integration",
        "workspace",
    ):
        # Some entities have their own permission control system using the `user_has_access_to_entity` function
        if await user_has_access_to_api(user, "resource", "read"):
            return

        if await user_has_access_to_api(user, "executor", "read"):
            return

        if await user_has_access_to_api(user, "favorite", "read"):
            return

        if await user_has_access_to_api(user, "integration", "read"):
            return

        if await user_has_access_to_api(user, "workspace", "read"):
            return

    token_scopes = get_current_token_scopes()
    limited_by = "token_scopes" if token_scopes is not None else "user_permissions"

    if request.method not in request_action_mapping:
        await audit_permission_denial(
            None,
            user.id,
            entity_name=entity,
            policies=[request.method.lower()],
            limited_by=limited_by,
        )
        raise HTTPException(status_code=403, detail=f"{request.method} method is forbidden for {entity}")

    for method in request_action_mapping[request.method]:
        if await user_has_access_to_api(user, entity, method):
            return

    await audit_permission_denial(
        None,
        user.id,
        entity_name=entity,
        policies=request_action_mapping[request.method],
        limited_by=limited_by,
    )
    raise HTTPException(status_code=403, detail=f"{request.method} method is forbidden")


INFRAKITCHEN_TOKEN_TYPE = "infrakitchen.auth.token"
INFRAKITCHEN_TOKEN_ALG = "HS256"
INFRAKITCHEN_TOKEN_AUDIENCE = "infrakitchen"
BACKSTAGE_TOKEN_TYPE = "vnd.backstage.user"
BACKSTAGE_TOKEN_ALG = "ES256"
BACKSTAGE_TOKEN_AUDIENCE = "backstage"

JWKS_CACHE_TTL_SECONDS = 300
# An unknown kid triggers a refetch (key rotation), but not more often than this,
# so tokens with made-up kids cannot turn every request into an outbound call.
JWKS_MIN_REFETCH_SECONDS = 30
JWKS_FETCH_TIMEOUT_SECONDS = 5

# jwks_url -> (fetched_at, {kid: public key})
_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}


async def get_jwks(jwks_url) -> list[dict[str, Any]]:
    """
    Fetch JWT keys from public endpoint
    """
    if jwks_url:
        async with httpx.AsyncClient(timeout=JWKS_FETCH_TIMEOUT_SECONDS) as client:
            response = await client.get(jwks_url)
            if response.status_code != 200:
                return []
            return response.json().get("keys", [])
    else:
        return []


async def get_jwks_key(jwks_url: str, kid: str) -> Any:
    now = time.monotonic()
    fetched_at, keys = _jwks_cache.get(jwks_url, (0.0, {}))
    age = now - fetched_at
    if age >= JWKS_CACHE_TTL_SECONDS or (kid not in keys and age >= JWKS_MIN_REFETCH_SECONDS):
        keys = {}
        for jwk in await get_jwks(jwks_url):
            if jwk.get("kid"):
                keys[jwk["kid"]] = ECAlgorithm(ECAlgorithm.SHA256).from_jwk(jwk)
        _jwks_cache[jwks_url] = (now, keys)

    key = keys.get(kid)
    if key is None:
        raise AccessUnauthorized("Invalid authentication credentials")
    return key


def validate_token(token: str) -> dict[str, Any]:
    JWT_KEY = Settings().JWT_KEY
    assert JWT_KEY is not None, "JWT_KEY is not set"
    try:
        return jwt.decode(token, key=JWT_KEY, algorithms=[INFRAKITCHEN_TOKEN_ALG], audience=INFRAKITCHEN_TOKEN_AUDIENCE)
    except Exception as error:
        logger.error(f"Error decoding token: {error}")
        raise AccessUnauthorized("Invalid authentication credentials") from error


async def get_decoded_token(service: SSOService, token: str, token_type: str) -> dict[str, Any]:
    """
    Decodes and validates a JWT token based on its type.

    The algorithm and audience are fixed per token type rather than taken from
    the token, so a token cannot choose how it gets verified.

    Args:
        token (str): The JWT token to decode
        token_type (str): Type of token - either 'infrakitchen.auth.token' or 'vnd.backstage.user'

    Returns:
        dict: Decoded token claims

    Raises:
        AccessUnauthorized: if the token fails validation
        NotImplementedError: If token_type is not supported

    Notes:
        - For 'infrakitchen.auth.token': Validates signature using JWT_KEY
        - For 'vnd.backstage.user': Validates signature against the provider's JWKS
    """
    if token_type == INFRAKITCHEN_TOKEN_TYPE:
        return validate_token(token)

    elif token_type == BACKSTAGE_TOKEN_TYPE:
        backstage_providers = await service.auth_provider_service.get_all(filter={"auth_provider": "backstage"})
        if len(backstage_providers) == 0 or backstage_providers[0].enabled is False:
            raise AccessUnauthorized("Backstage authentication provider is not enabled")
        backstage_provider = backstage_providers[0]

        if not isinstance(backstage_provider.configuration, BackstageProviderConfig):
            raise AccessUnauthorized("Backstage authentication provider configuration is invalid")
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if not kid:
            raise jwt.exceptions.InvalidKeyError("JWKS can not be applied while key does not have kid")

        key = await get_jwks_key(backstage_provider.configuration.backstage_jwks_url, kid)
        try:
            return jwt.decode(token, algorithms=[BACKSTAGE_TOKEN_ALG], key=key, audience=BACKSTAGE_TOKEN_AUDIENCE)
        except Exception as error:
            logger.error(f"Error decoding token: {error}")
            raise AccessUnauthorized("Invalid authentication credentials") from error
    else:
        raise NotImplementedError(f"Invalid token type: {token_type}")


async def get_user_from_token(service: SSOService, token: str | None = Security(APIKeyCookie(name="token"))) -> UserDTO:
    """
    Validates and decodes a JWT token to retrieve user information.

    Args:
        token (str | None): JWT token. Defaults to getting from 'token' cookie via Security.

    Returns:
        UserModel: User object containing user details

    Raises:
        HTTPException:
            - 401 if token is missing or invalid
            - 401 if token validation/decoding fails
            - 401 if user ID cannot be extracted from claims

    Flow:
        1. Validates token presence
        2. Extracts token headers (alg, type) and audience
        3. Decodes token based on type:
            - infrakitchen.auth.token: Validates signature and gets user from ID in payload
            - vnd.backstage.user: Creates/gets user based on subject claim
    """
    if token is None:
        raise AccessUnauthorized("Invalid authentication credentials")

    if token.startswith(PAT_PREFIX):
        personal_token = await service.personal_access_token_service.get_valid_token(token)
        if personal_token is None:
            raise AccessUnauthorized("Invalid authentication credentials")

        set_current_token_identity(personal_token.token_prefix, personal_token.name)

        user = await service.user_service.get_dto_by_id(personal_token.user_id)
        if user is None:
            raise AccessUnauthorized("Invalid authentication credentials")

        # Agent tokens (scoped) advertise their granted scopes for the rest of
        # the request; scope_allows() clamps at the permission-check layer.
        set_current_token_scopes(personal_token.scopes)

        return user

    # the token type only selects the validation path; it never sets its parameters
    try:
        token_type = jwt.get_unverified_header(token)["typ"]
    except Exception as error:
        logger.error(f"Error decoding token: {error}")
        raise AccessUnauthorized("Invalid authentication credentials") from error

    try:
        claims = await get_decoded_token(service, token, token_type)
        if token_type == INFRAKITCHEN_TOKEN_TYPE:
            user_id = claims.get("pld", {}).get("id")
            if user_id is None:
                raise AccessUnauthorized("User ID not found in token claims")
            # trusting JWT token, so no need to check if user exists in database
            user = UserDTO.model_validate(claims["pld"])
            # Tokens minted for scoped MCP OAuth grants carry their scopes in "scp".
            scp = claims.get("scp")
            if isinstance(scp, list):
                set_current_token_scopes([str(s) for s in scp])
            return user
        elif token_type == BACKSTAGE_TOKEN_TYPE:
            user_id = claims.get("sub")
            if not user_id:
                raise AccessUnauthorized("Invalid authentication credentials")

            return await provision_backstage_user(service, user_id)
    except Exception as error:
        logger.error(f"Error decoding token: {error}")
        raise AccessUnauthorized("Invalid authentication credentials") from error

    raise AccessUnauthorized("Invalid authentication credentials")


async def provision_backstage_user(service: SSOService, user_id: str) -> UserDTO:
    async with get_async_session() as session:
        user_service = get_user_service(session=session)
        permission_service = get_permission_service(session=session)
        permission_service.casbin_enforcer = service.casbin_enforcer

        try:
            user = await user_service.create_user_if_not_exists(
                UserCreateWithProvider(identifier=user_id, provider="backstage")
            )

            existing_roles = await service.casbin_enforcer.get_user_roles(user.id)
            reload_permission = False
            try:
                if "default" not in existing_roles:
                    reload_permission = True
                    _ = await permission_service.assign_user_to_role("default", user.id, reload_permission=False)

            except EntityExistsError:
                pass  # User is already assigned to the role

            await session.commit()

            if reload_permission:
                await service.casbin_enforcer.send_reload_event()

            return user
        except IntegrityError as e:
            if session.in_transaction():
                await session.rollback()
            raise AccessUnauthorized("Invalid authentication credentials") from e


async def get_logged_user(
    request: Request,
    token: HTTPAuthorizationCredentials | None = Security(HTTPBearer()),
    service: SSOService = Depends(get_sso_service),
) -> UserResponse | UserDTO:
    """Get user's JWT stored in cookie 'token', parse it and return the user's OpenID."""
    if not token:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")

    set_current_user_agent(request.headers.get("user-agent"))
    set_current_client_ip(client_ip(request))
    user = await get_user_from_token(service, token.credentials)
    request.state.user = user
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    return user


def login_audit_metadata(request: Request) -> dict[str, str] | None:
    """Audit metadata for an SSO login: the client's source IP and User-Agent, when known."""
    metadata: dict[str, str] = {}
    source_ip = client_ip(request)
    if source_ip is not None:
        metadata["source_ip"] = source_ip
    user_agent = request.headers.get("user-agent")
    if user_agent:
        metadata["user_agent"] = user_agent
    return metadata or None


def create_user_token(user: UserDTO, expiration: datetime, scopes: list[str] | None = None) -> str:
    JWT_KEY = Settings().JWT_KEY
    if not JWT_KEY:
        raise ValueError("JWT_KEY is not set")

    if user.deactivated is True:
        raise ValueError("User is deactivated")

    dumped_user = user.model_dump()
    dumped_user.pop("password", None)

    token = jwt.encode(
        {
            "pld": json.loads(json.dumps(dumped_user, cls=JsonEncoder)),
            "exp": expiration,
            "sub": str(user.id),
            "aud": INFRAKITCHEN_TOKEN_AUDIENCE,
            **({"scp": scopes} if scopes is not None else {}),
        },
        key=JWT_KEY,
        algorithm=INFRAKITCHEN_TOKEN_ALG,
        headers={"typ": INFRAKITCHEN_TOKEN_TYPE, "alg": INFRAKITCHEN_TOKEN_ALG},
    )
    return token
