"""Registration, login and /me through the real HTTP API and database."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from tests.integration.auth_helpers import (
    LOGIN,
    ME,
    REGISTER,
    api_client,
    bearer,
    login,
    new_email,
    new_password,
    register,
    registered_user,
)
from worklog.core.config import Settings
from worklog.models import User
from worklog.modules.auth.security import JWT_ALGORITHM, create_access_token

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with api_client(settings) as client:
        yield client


def stored_user(engine: Engine, email: str) -> User:
    with Session(engine) as session:
        return session.scalars(select(User).where(User.email == email)).one()


# --- registration ------------------------------------------------------------


def test_register_creates_an_account(client: TestClient, migrated_engine: Engine):
    email, password = new_email(), new_password()

    response = register(client, email, password)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "is_active", "created_at"}
    assert body["email"] == email
    assert body["is_active"] is True
    assert uuid.UUID(body["id"]) == stored_user(migrated_engine, email).id


def test_register_stores_an_argon2id_hash_never_the_password(
    client: TestClient, migrated_engine: Engine
):
    email, password = new_email(), new_password()

    response = register(client, email, password)

    user = stored_user(migrated_engine, email)
    assert user.password_hash.startswith("$argon2id$")
    assert password not in user.password_hash
    assert password not in response.text
    assert user.password_hash not in response.text
    assert "password" not in response.text


def test_register_normalizes_the_email(client: TestClient):
    local = uuid.uuid4().hex

    response = register(client, f"  {local.upper()}@Example.COM ", new_password())

    assert response.status_code == 201
    assert response.json()["email"] == f"{local}@example.com"


def test_register_rejects_a_duplicate_account(client: TestClient):
    email, _ = registered_user(client)

    response = register(client, email, new_password())

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An account with this email address already exists."
    }


def test_register_treats_a_different_case_as_the_same_account(client: TestClient):
    email, _ = registered_user(client)

    assert register(client, email.upper(), new_password()).status_code == 409
    assert register(client, f" {email} ", new_password()).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": "long-enough-1"},
        {"email": "a@example.com", "password": "Zq7!kP2"},
        {"email": "a@example.com", "password": "Zq7!" * 33},
        {"email": "a@example.com"},
        {"password": "long-enough-1"},
        {},
    ],
)
def test_register_rejects_invalid_input(client: TestClient, body: dict):
    response = client.post(REGISTER, json=body)

    assert response.status_code == 422
    if "password" in body:
        assert body["password"] not in response.text


# --- login -------------------------------------------------------------------


def test_login_returns_a_bearer_token(client: TestClient, settings: Settings):
    email, password = registered_user(client)

    response = login(client, email, password)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60

    claims = jwt.decode(
        body["access_token"],
        settings.jwt_secret.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )
    assert claims["exp"] - claims["iat"] == 30 * 60


def test_login_accepts_the_email_in_any_case_and_with_surrounding_space(
    client: TestClient,
):
    email, password = registered_user(client)

    assert login(client, email.upper(), password).status_code == 200
    assert login(client, f"  {email} ", password).status_code == 200


def test_wrong_password_unknown_email_and_inactive_account_look_identical(
    client: TestClient, migrated_engine: Engine
):
    email, password = registered_user(client)
    inactive_email, inactive_password = registered_user(client)
    with Session(migrated_engine) as session:
        session.execute(
            update(User).where(User.email == inactive_email).values(is_active=False)
        )
        session.commit()

    wrong_password = login(client, email, password + "x")
    unknown_email = login(client, new_email(), password)
    inactive = login(client, inactive_email, inactive_password)
    malformed = login(client, "not-an-email", password)

    for response in (wrong_password, unknown_email, inactive, malformed):
        assert response.status_code == 401
        assert response.json() == {"detail": "Incorrect email address or password."}
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.headers.keys() == wrong_password.headers.keys()


def test_login_rejects_a_body_with_missing_fields(client: TestClient):
    assert client.post(LOGIN, json={"email": "a@example.com"}).status_code == 422
    assert client.post(LOGIN, json={}).status_code == 422


# --- /me ---------------------------------------------------------------------


def test_me_returns_the_signed_in_user_without_any_password_data(
    client: TestClient, migrated_engine: Engine
):
    email, password = registered_user(client)
    token = login(client, email, password).json()["access_token"]

    response = client.get(ME, headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "email", "is_active", "created_at"}
    assert body["email"] == email
    assert stored_user(migrated_engine, email).password_hash not in response.text


def assert_not_authenticated(response) -> None:
    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated."}
    assert response.headers["www-authenticate"] == "Bearer"


def test_me_requires_a_token(client: TestClient):
    assert_not_authenticated(client.get(ME))


@pytest.mark.parametrize(
    "header", ["Bearer not-a-token", "Bearer ", "Basic dXNlcjpwYXNz", "token"]
)
def test_me_rejects_a_malformed_authorization_header(client: TestClient, header: str):
    assert_not_authenticated(client.get(ME, headers={"Authorization": header}))


def user_id_of(client: TestClient) -> uuid.UUID:
    email, password = registered_user(client)
    token = login(client, email, password).json()["access_token"]
    return uuid.UUID(client.get(ME, headers=bearer(token)).json()["id"])


def test_me_rejects_an_expired_token(client: TestClient, settings: Settings):
    issued = datetime.now(UTC) - timedelta(minutes=31)
    token = create_access_token(user_id_of(client), settings, now=issued)

    assert_not_authenticated(client.get(ME, headers=bearer(token)))


@pytest.mark.parametrize(
    "override",
    [
        {"jwt_issuer": "someone-else"},
        {"jwt_audience": "another-api"},
        {"jwt_secret": "x" * 64},
    ],
)
def test_me_rejects_a_token_with_the_wrong_issuer_audience_or_signature(
    client: TestClient, settings: Settings, override: dict
):
    # A token minted by a party whose issuer, audience or key differs.
    foreign = settings.model_copy(update=override)
    if "jwt_secret" in override:
        foreign = Settings.model_validate({**settings.model_dump(), **override})
    token = create_access_token(user_id_of(client), foreign)

    assert_not_authenticated(client.get(ME, headers=bearer(token)))


def test_me_rejects_a_valid_token_for_a_user_that_does_not_exist(
    client: TestClient, settings: Settings
):
    token = create_access_token(uuid.uuid4(), settings)

    assert_not_authenticated(client.get(ME, headers=bearer(token)))


def test_deactivating_an_account_invalidates_its_token_immediately(
    client: TestClient, migrated_engine: Engine
):
    email, password = registered_user(client)
    token = login(client, email, password).json()["access_token"]
    assert client.get(ME, headers=bearer(token)).status_code == 200

    with Session(migrated_engine) as session:
        session.execute(update(User).where(User.email == email).values(is_active=False))
        session.commit()

    assert_not_authenticated(client.get(ME, headers=bearer(token)))


def test_deleting_an_account_invalidates_its_token_immediately(
    client: TestClient, migrated_engine: Engine
):
    email, password = registered_user(client)
    token = login(client, email, password).json()["access_token"]

    with Session(migrated_engine) as session:
        session.delete(session.scalars(select(User).where(User.email == email)).one())
        session.commit()

    assert_not_authenticated(client.get(ME, headers=bearer(token)))


def test_login_upgrades_a_hash_made_with_weaker_parameters(
    client: TestClient, migrated_engine: Engine
):
    from argon2 import PasswordHasher

    email, password = registered_user(client)
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(password)
    with Session(migrated_engine) as session:
        session.execute(
            update(User).where(User.email == email).values(password_hash=weak_hash)
        )
        session.commit()

    assert login(client, email, password).status_code == 200

    upgraded = stored_user(migrated_engine, email).password_hash
    assert upgraded != weak_hash
    assert "m=65536,t=3,p=4" in upgraded
    assert login(client, email, password).status_code == 200
