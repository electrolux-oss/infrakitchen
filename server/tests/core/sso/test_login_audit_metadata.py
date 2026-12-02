"""SSO login audit rows record where the login came from."""

from starlette.requests import Request

from core.request_context import client_ip
from core.sso.functions import login_audit_metadata


def _request(client: tuple[str, int] | None, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/auth/google/callback",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "client": client,
    }
    return Request(scope)


def test_login_audit_metadata_has_source_ip_and_user_agent():
    request = _request(("203.0.113.7", 51234), {"User-Agent": "Mozilla/5.0"})
    assert login_audit_metadata(request) == {"source_ip": "203.0.113.7", "user_agent": "Mozilla/5.0"}


def test_login_audit_metadata_is_none_when_nothing_is_known():
    assert login_audit_metadata(_request(None)) is None


def test_client_ip_without_client_is_none():
    assert client_ip(_request(None)) is None
