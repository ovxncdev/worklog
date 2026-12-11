"""Regression tests from the M5.3 security audit (docs/security-audit.md).

Each test pins one finding or one property the audit relied on and that no
earlier test covered.
"""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from tests.integration.auth_helpers import (
    CLIENT_IP,
    api_client,
    bearer,
    login,
    new_email,
    new_password,
    register,
    registered_user,
)
from worklog.core.config import Settings
from worklog.modules.auth.rate_limit import account_key, ip_key

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]

INVALID_CREDENTIALS = {"detail": "Incorrect email address or password."}
NUL = "\x00"


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with api_client(settings) as client:
        yield client


def token_for(client: TestClient) -> str:
    email, password = registered_user(client)
    return login(client, email, password).json()["access_token"]


# --- finding 1: a null character in the login email crashed the request -------


@pytest.mark.parametrize(
    "email", [f"a{NUL}b@example.com", NUL, f"{NUL}@{NUL}", f"user@example.com{NUL}"]
)
def test_login_with_a_null_character_in_the_email_is_an_ordinary_failure(
    client: TestClient, email: str
):
    """Was HTTP 500: PostgreSQL refuses text containing U+0000."""
    wrong_password = login(client, new_email(), "wrong-password")

    response = login(client, email, "any-password")

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS == wrong_password.json()


def test_login_with_a_null_character_is_rate_limited_like_any_other_attempt(
    client: TestClient, redis_client: Redis
):
    email = f"a{NUL}b@example.com"

    statuses = [login(client, email, "x").status_code for _ in range(6)]

    assert statuses == [401] * 5 + [429]
    assert redis_client.get(account_key(email)) == "5"
    assert redis_client.get(ip_key(CLIENT_IP)) == "5"


def test_a_null_character_in_the_password_is_an_ordinary_failure(client: TestClient):
    email, _ = registered_user(client)

    response = login(client, email, f"wrong{NUL}password")

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS


# --- finding 2: database errors quoted their parameters -----------------------


def test_database_error_messages_do_not_contain_parameter_values(
    migrated_engine: Engine,
):
    """Parameters can be emails, task text or password hashes, and
    unhandled errors are logged."""
    marker = f"secret-marker-{uuid.uuid4().hex}"

    with migrated_engine.connect() as connection, pytest.raises(DBAPIError) as raised:
        # Fails in PostgreSQL: the text is not a UUID.
        connection.execute(
            text("SELECT id FROM users WHERE id = CAST(:value AS uuid)"),
            {"value": marker},
        )

    message = str(raised.value)
    assert "SELECT id FROM users" in message
    assert "hidden" in message.lower()
    # PostgreSQL's own message may quote the bad value; SQLAlchemy's
    # appended parameter list must not be there.
    assert "[parameters:" not in message


# --- properties the audit relied on --------------------------------------------


def test_registration_cannot_set_server_managed_fields(
    client: TestClient, migrated_engine: Engine
):
    chosen_id = str(uuid.uuid4())
    email = new_email()

    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": new_password(),
            "id": chosen_id,
            "is_active": False,
            "password_hash": "x",
            "created_at": "2000-01-01T00:00:00Z",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] != chosen_id
    assert body["is_active"] is True
    assert not body["created_at"].startswith("2000")
    with migrated_engine.connect() as connection:
        stored = connection.execute(
            text("SELECT password_hash FROM users WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    assert stored.startswith("$argon2id$")


@pytest.mark.parametrize(
    "path",
    ["/api/auth/me", "/api/tasks", "/api/stats", "/api/analytics", "/api/forecast"],
)
def test_a_token_is_accepted_only_in_the_authorization_header(
    client: TestClient, path: str
):
    token = token_for(client)

    in_query = client.get(path, params={"access_token": token, "token": token})
    in_cookie = client.get(path, headers={"Cookie": f"access_token={token}"})

    assert in_query.status_code == 401
    assert in_cookie.status_code == 401
    assert client.get(path, headers=bearer(token)).status_code == 200


def test_markup_in_task_text_is_stored_and_returned_as_plain_json(client: TestClient):
    """The API neither interprets nor rewrites text. Escaping is the
    frontend's job (React escapes by default); this pins the contract."""
    token = token_for(client)
    title = "<script>alert(1)</script>"
    description = '"><img src=x onerror=alert(1)>'

    response = client.post(
        "/api/tasks",
        json={"title": title, "description": description},
        headers=bearer(token),
    )

    assert response.status_code == 201
    assert response.headers["content-type"] == "application/json"
    assert response.json()["title"] == title
    assert response.json()["description"] == description


@pytest.mark.parametrize(
    "search", ["'; DROP TABLE tasks; --", "%", "_", "\\", "' OR '1'='1"]
)
def test_search_text_is_never_interpreted_as_sql_or_as_a_pattern(
    client: TestClient, search: str
):
    token = token_for(client)
    client.post("/api/tasks", json={"title": "Plain title"}, headers=bearer(token))

    response = client.get(
        "/api/tasks", params={"search": search}, headers=bearer(token)
    )

    assert response.status_code == 200
    # None of these appear in "Plain title", so nothing may match: a
    # wildcard or an injected condition would return the task.
    assert response.json()["total"] == 0
    assert client.get("/api/tasks", headers=bearer(token)).json()["total"] == 1


def test_no_response_ever_contains_a_password_or_its_hash(client: TestClient):
    email, password = new_email(), new_password()

    responses = [
        register(client, email, password),
        register(client, email, password),  # duplicate: 409
        login(client, email, password),
        login(client, email, "wrong-password"),
        client.post("/api/auth/register", json={"email": "bad", "password": password}),
    ]
    token = responses[2].json()["access_token"]
    responses.append(client.get("/api/auth/me", headers=bearer(token)))

    for response in responses:
        assert password not in response.text
        assert "argon2" not in response.text
        assert "password_hash" not in response.text
