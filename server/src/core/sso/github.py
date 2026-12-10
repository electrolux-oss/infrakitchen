import datetime

import httpx
from oauthlib.oauth2.rfc6749.errors import CustomOAuth2Error, InvalidGrantError
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from core.sso.return_to import RETURN_TO_COOKIE, post_login_url
from fastapi_sso.sso.github import GithubSSO

from core.config import Settings
from core.errors import AccessUnauthorized, EntityExistsError
from core.sso.service import SSOService
from core.users.schema import UserCreateWithProvider


from .functions import create_user_token, login_audit_metadata

from ..auth_providers import GithubProviderConfig
from .dependencies import get_sso_service

router = APIRouter()


async def get_github_sso(service: SSOService) -> GithubSSO:
    github_providers = await service.auth_provider_service.get_all(filter={"auth_provider": "github"})
    if len(github_providers) == 0 or not github_providers[0].enabled:
        raise AccessUnauthorized("Github login is disabled")

    github_provider = github_providers[0]

    if not isinstance(github_provider.configuration, GithubProviderConfig):
        raise ValueError("Invalid Github provider configuration")

    GITHUB_CLIENT_ID = github_provider.configuration.client_id
    GITHUB_CLIENT_SECRET = github_provider.configuration.client_secret.get_decrypted_value()
    GITHUB_REDIRECT_URI = github_provider.configuration.redirect_uri

    if not (GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET and GITHUB_REDIRECT_URI):
        raise ValueError("Github SSO not configured")

    return GithubSSO(
        client_id=GITHUB_CLIENT_ID,
        client_secret=GITHUB_CLIENT_SECRET,
        redirect_uri=GITHUB_REDIRECT_URI,
        scope=["user:email", "read:user", "repo", "read:org"],
    )


@router.get("/github/login")
async def github_login(service: SSOService = Depends(get_sso_service)):
    github_sso = await get_github_sso(service)
    async with github_sso:
        return await github_sso.get_login_redirect()


async def github_refresh_token(
    service: SSOService,
    request: Request,
    response: Response,
    cookie: str | None = None,
):
    async def get_user_email(access_token):
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.github.com/user/emails",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            assert resp.status_code == 200, "Failed to fetch user emails, grant access to Github App"
            emails = resp.json()
            for email in emails:
                if email["primary"]:
                    return email["email"]

    github_sso = await get_github_sso(service)

    token_endpoint = await github_sso.token_endpoint
    if not token_endpoint:
        raise Exception("token_endpoint is not defined")

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            token_endpoint,
            data={
                "grant_type": "refresh_token",
                "client_id": github_sso.client_id,
                "client_secret": github_sso.client_secret,
                "refresh_token": cookie,
            },
            headers={"Accept": "application/json"},
        )

        resp_json = resp.json()

    if resp_json.get("error"):
        raise AccessUnauthorized(resp_json.get("error_description") or "Authentication failed")

    if "access_token" not in resp_json:
        raise AccessUnauthorized("Authentication failed")

    # email is identifier for github auth
    email = await get_user_email(resp_json["access_token"])
    if not email:
        raise AccessUnauthorized("Authentication failed")

    expiration = datetime.datetime.now(datetime.UTC) + datetime.timedelta(seconds=int(Settings().SESSION_EXPIRATION))

    user = await service.user_service.get_user_by_identifier(email)

    if not user:
        raise AccessUnauthorized("Authentication failed")

    token = create_user_token(user, expiration)

    if "refresh_token" in resp_json:
        response.set_cookie(
            key="github-refresh-token",
            value=resp_json["refresh_token"],
            httponly=True,
            secure=True,
            expires=datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=30),
        )

    return {"token": token, "expiration": expiration}


@router.get("/github/callback")
async def github_callback(request: Request, service: SSOService = Depends(get_sso_service)):
    github_sso = await get_github_sso(service)
    try:
        async with github_sso:
            openid = await github_sso.verify_and_process(request)
            refresh_token = github_sso.refresh_token
    except InvalidGrantError as e:
        raise AccessUnauthorized(f"Authentication failed. {e}") from e
    except CustomOAuth2Error as e:
        raise AccessUnauthorized(f"Authentication failed. {e}") from e

    if not openid:
        raise AccessUnauthorized("Authentication failed")

    github_providers = await service.auth_provider_service.get_all(filter={"auth_provider": "github"})
    if len(github_providers) == 0 or not github_providers[0].enabled:
        raise AccessUnauthorized("Github login is disabled")

    github_provider = github_providers[0]

    user_from_provider = openid.model_dump()
    if user_from_provider.get("id"):
        del user_from_provider["id"]

    if not user_from_provider.get("email"):
        raise AccessUnauthorized("Authentication failed. Email attribute is required")

    user_from_provider["email"] = user_from_provider["email"].lower()
    user_from_provider["identifier"] = user_from_provider["email"]
    if len(github_provider.filter_by_domain) > 0:
        if not any(user_from_provider["email"].endswith(f"@{domain}") for domain in github_provider.filter_by_domain):
            raise AccessUnauthorized("Authentication failed")

    if not refresh_token:
        raise Exception("Refresh token is required. Check your app configuration.")

    user = await service.user_service.create_user_if_not_exists(
        UserCreateWithProvider.model_validate(user_from_provider)
    )

    existing_roles = await service.casbin_enforcer.get_user_roles(user.id)
    reload_permission = False
    try:
        if "default" not in existing_roles:
            reload_permission = True
            _ = await service.permission_service.assign_user_to_role("default", user.id, reload_permission=False)
    except EntityExistsError:
        pass  # User is already assigned to the role

    response = RedirectResponse(url=post_login_url(request))
    response.delete_cookie(RETURN_TO_COOKIE)
    response.set_cookie(
        key="github-refresh-token",
        value=refresh_token,
        httponly=True,
        secure=True,
        expires=datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=30),
    )  # This cookie will make sure the user is authenticated
    await service.audit_log_handler.create_log(
        entity_id=user.id,
        requester_id=user.id,
        action="login",
        action_metadata=login_audit_metadata(request),
    )

    if reload_permission:
        await service.casbin_enforcer.send_reload_event()
    return response
