from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from application.ai_assist.auth import tool_authorization_for
from core.config import Settings
from core.users.model import UserDTO


def _user(**kwargs) -> UserDTO:
    return UserDTO(id=uuid4(), identifier="alice", provider="local", **kwargs)


def test_personal_access_token_is_forwarded_unchanged():
    user = _user()
    assert tool_authorization_for(user, "Bearer ik_abc_secret", timedelta(minutes=5)) == "Bearer ik_abc_secret"


def test_session_token_is_replaced_by_a_fresh_one():
    user = _user()
    header = tool_authorization_for(user, "Bearer old.jwt.token", timedelta(minutes=16))
    scheme, token = header.split(" ")
    assert scheme == "Bearer" and token != "old.jwt.token"
    claims = jwt.decode(token, Settings().JWT_KEY, algorithms=["HS256"], options={"verify_aud": False})
    assert claims["sub"] == str(user.id)
    assert claims["pld"]["identifier"] == "alice"
    expires = datetime.fromtimestamp(claims["exp"], UTC)
    assert timedelta(minutes=15) < expires - datetime.now(UTC) <= timedelta(minutes=16)


def test_missing_header_mints_a_token():
    assert tool_authorization_for(_user(), None, timedelta(minutes=1)).startswith("Bearer ")


def test_deactivated_user_gets_no_token():
    with pytest.raises(ValueError):
        _ = tool_authorization_for(_user(deactivated=True), "Bearer x", timedelta(minutes=1))
