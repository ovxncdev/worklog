"""Fixtures for unit tests, which need no running services."""

import secrets
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from worklog.core.config import Settings
from worklog.main import create_app

# Nothing listens on port 1, so connections are refused immediately.
UNREACHABLE_PORT = 1


@pytest.fixture
def offline_settings() -> Settings:
    """Valid settings that point at services which do not exist.

    Passwords are random per test run; nothing here is a real credential.
    """
    return Settings(
        environment="test",
        postgres_host="127.0.0.1",
        postgres_port=UNREACHABLE_PORT,
        postgres_db="unit_test",
        postgres_user="unit",
        postgres_password=secrets.token_hex(16),
        redis_host="127.0.0.1",
        redis_port=UNREACHABLE_PORT,
        redis_password=secrets.token_hex(16),
        jwt_secret=secrets.token_hex(32),
    )


@pytest.fixture
def offline_client(offline_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(offline_settings)) as client:
        yield client
