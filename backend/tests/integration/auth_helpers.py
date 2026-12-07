"""Helpers for the authentication API tests."""

import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from httpx2 import Response

from worklog.core.config import Settings
from worklog.main import create_app

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
ME = "/api/auth/me"

# Documentation-only address ranges (RFC 5737), never real hosts.
CLIENT_IP = "198.51.100.10"
OTHER_CLIENT_IP = "203.0.113.20"


def new_email() -> str:
    return f"user-{uuid.uuid4().hex}@example.com"


def new_password() -> str:
    """A random valid password; nothing here is a real credential."""
    return secrets.token_urlsafe(12)


@contextmanager
def api_client(
    settings: Settings, *, client_ip: str = CLIENT_IP
) -> Iterator[TestClient]:
    """An HTTP client whose requests arrive from ``client_ip``."""
    with TestClient(create_app(settings), client=(client_ip, 50000)) as client:
        yield client


def register(client: TestClient, email: str, password: str) -> Response:
    return client.post(REGISTER, json={"email": email, "password": password})


def login(client: TestClient, email: str, password: str, **kwargs) -> Response:
    return client.post(LOGIN, json={"email": email, "password": password}, **kwargs)


def registered_user(client: TestClient) -> tuple[str, str]:
    email, password = new_email(), new_password()
    assert register(client, email, password).status_code == 201
    return email, password


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
