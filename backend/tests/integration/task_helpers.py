"""Helpers for the tasks API tests."""

import secrets
import uuid
from dataclasses import dataclass

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from worklog.core.config import Settings
from worklog.models import User
from worklog.modules.auth.security import create_access_token

TASKS = "/api/tasks"

TASK_FIELDS = {
    "id",
    "title",
    "description",
    "status",
    "priority",
    "created_at",
    "updated_at",
    "completed_at",
}


@dataclass(frozen=True)
class Account:
    id: uuid.UUID
    headers: dict[str, str]


def make_account(
    engine: Engine, settings: Settings, *, is_active: bool = True
) -> Account:
    """A committed user and a valid token for them.

    Inserted directly rather than through register and login: those are
    covered by the auth tests, and skipping two Argon2 operations per test
    keeps this suite fast. The password hash is a random placeholder.
    """
    with Session(engine) as session:
        user = User(
            email=f"user-{uuid.uuid4().hex}@example.com",
            password_hash=secrets.token_hex(32),
            is_active=is_active,
        )
        session.add(user)
        session.commit()
        user_id = user.id
    token = create_access_token(user_id, settings)
    return Account(id=user_id, headers={"Authorization": f"Bearer {token}"})


def create(client: TestClient, account: Account, **fields) -> Response:
    body = {"title": "Write the report", **fields}
    return client.post(TASKS, json=body, headers=account.headers)


def created(client: TestClient, account: Account, **fields) -> dict:
    response = create(client, account, **fields)
    assert response.status_code == 201, response.text
    return response.json()


def listing(client: TestClient, account: Account, **params) -> dict:
    response = client.get(TASKS, params=params, headers=account.headers)
    assert response.status_code == 200, response.text
    return response.json()


def titles(client: TestClient, account: Account, **params) -> list[str]:
    return [task["title"] for task in listing(client, account, **params)["items"]]


def task_url(task_id: object) -> str:
    return f"{TASKS}/{task_id}"
