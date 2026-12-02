"""Request-scoped User-Agent and client IP capture.

Authentication audits (PAT logins, permission denials) include the client's
User-Agent and source IP. The auth chain (``get_user_from_token``) has no
access to the FastAPI ``Request`` object, so the HTTP entry points place the
values here instead of threading a parameter through every signature. Reads
return ``None`` outside a request or when the value is unavailable.

The client IP is ``connection.client.host``: behind a reverse proxy it is the
real client only when uvicorn trusts the proxy (``--forwarded-allow-ips`` /
``FORWARDED_ALLOW_IPS``); ``X-Forwarded-For`` is never parsed here, since
clients can forge it.
"""

from contextvars import ContextVar

from starlette.requests import HTTPConnection

current_user_agent: ContextVar[str | None] = ContextVar("current_user_agent", default=None)
current_client_ip: ContextVar[str | None] = ContextVar("current_client_ip", default=None)


def set_current_user_agent(user_agent: str | None) -> None:
    current_user_agent.set(user_agent)


def get_current_user_agent() -> str | None:
    return current_user_agent.get()


def set_current_client_ip(client_ip: str | None) -> None:
    current_client_ip.set(client_ip)


def get_current_client_ip() -> str | None:
    return current_client_ip.get()


def client_ip(connection: HTTPConnection) -> str | None:
    """The connecting client's IP, or ``None`` when the server does not know it."""
    return connection.client.host if connection.client else None
