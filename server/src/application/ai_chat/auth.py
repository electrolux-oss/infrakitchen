"""The credentials AI chat tool calls run with."""

from datetime import UTC, datetime, timedelta

from core.sso.functions import create_user_token
from core.users.model import UserDTO

# personal access tokens look like ik_<id>_<secret>
PAT_PREFIX = "ik_"


def tool_authorization_for(requester: UserDTO, authorization_header: str | None, ttl: timedelta) -> str:
    """Authorization header for the tools of one AI chat response.

    A personal access token is passed on unchanged, so its scopes still limit what the AI can do.
    Otherwise a new short-lived token is minted for the user: the session token of the request may
    expire while the response is still running. The result is never stored or sent to the provider.
    """
    if authorization_header:
        scheme, _, token = authorization_header.partition(" ")
        if scheme.lower() == "bearer" and token.startswith(PAT_PREFIX):
            return f"Bearer {token}"
    return f"Bearer {create_user_token(requester, datetime.now(UTC) + ttl)}"
