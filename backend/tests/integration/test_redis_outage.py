"""What happens to authentication while Redis is unreachable.

Policy: login fails closed. See ``modules/auth/rate_limit.py``.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.integration.auth_helpers import (
    ME,
    api_client,
    bearer,
    login,
    new_email,
    new_password,
    register,
    registered_user,
)
from worklog.core.config import Settings

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]

# Nothing listens on port 1: the real database, but no reachable Redis.
UNREACHABLE_PORT = 1


@pytest.fixture
def outage_client(settings: Settings) -> Iterator[TestClient]:
    without_redis = settings.model_copy(update={"redis_port": UNREACHABLE_PORT})
    with api_client(without_redis) as client:
        yield client


def assert_login_unavailable(response) -> None:
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Sign-in is temporarily unavailable. Try again shortly."
    }
    assert int(response.headers["retry-after"]) > 0


def test_login_is_refused_even_with_correct_credentials(
    settings: Settings, outage_client: TestClient
):
    with api_client(settings) as healthy:
        email, password = registered_user(healthy)

    assert_login_unavailable(login(outage_client, email, password))


def test_login_with_wrong_credentials_gets_the_same_response(
    outage_client: TestClient,
):
    # 503 either way, so an outage cannot be used to test passwords freely.
    assert_login_unavailable(login(outage_client, new_email(), "wrong-password"))


def test_registration_still_works(outage_client: TestClient):
    assert register(outage_client, new_email(), new_password()).status_code == 201


def test_tokens_issued_before_the_outage_still_work(
    settings: Settings, outage_client: TestClient
):
    with api_client(settings) as healthy:
        email, password = registered_user(healthy)
        token = login(healthy, email, password).json()["access_token"]

    response = outage_client.get(ME, headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["email"] == email


def test_readiness_reports_the_outage(outage_client: TestClient):
    response = outage_client.get("/api/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "unavailable"}


def test_login_recovers_when_redis_returns(
    settings: Settings, outage_client: TestClient
):
    with api_client(settings) as healthy:
        email, password = registered_user(healthy)
        assert_login_unavailable(login(outage_client, email, password))

        # The outage recorded nothing against the account.
        assert login(healthy, email, password).status_code == 200
