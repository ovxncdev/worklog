"""Task CRUD, validation, authentication and completion rules over HTTP."""

import uuid
from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tests.integration.auth_helpers import api_client
from tests.integration.task_helpers import (
    TASK_FIELDS,
    TASKS,
    Account,
    create,
    created,
    listing,
    make_account,
    task_url,
)
from worklog.core.config import Settings
from worklog.models import Task

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with api_client(settings) as client:
        yield client


@pytest.fixture
def account(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    # Depends on clean_state so the tables are emptied before, never after,
    # this account is created.
    return make_account(migrated_engine, settings)


def stored(engine: Engine, task_id: str) -> Task | None:
    with Session(engine) as session:
        return session.scalar(select(Task).where(Task.id == uuid.UUID(task_id)))


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


# --- create ------------------------------------------------------------------


def test_create_with_only_a_title_uses_defaults(
    client: TestClient, account: Account, migrated_engine: Engine
):
    response = create(client, account, title="Write the report")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == TASK_FIELDS
    assert body["title"] == "Write the report"
    assert body["description"] is None
    assert body["status"] == "todo"
    assert body["priority"] == "medium"
    assert body["completed_at"] is None
    assert body["created_at"] == body["updated_at"]
    assert body["created_at"].endswith("Z")
    assert response.headers["location"] == f"/api/tasks/{body['id']}"


def test_create_assigns_the_authenticated_user_as_owner(
    client: TestClient, account: Account, migrated_engine: Engine
):
    body = created(client, account)

    assert stored(migrated_engine, body["id"]).owner_id == account.id
    assert "owner_id" not in body


def test_create_with_every_field(client: TestClient, account: Account):
    body = created(
        client,
        account,
        title="  Plan the sprint ",
        description="Agenda and estimates.",
        status="in-progress",
        priority="high",
    )

    assert body["title"] == "Plan the sprint"
    assert body["description"] == "Agenda and estimates."
    assert body["status"] == "in-progress"
    assert body["priority"] == "high"
    assert body["completed_at"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": None},
        {"title": 123},
        {"title": "T", "status": "in_progress"},
        {"title": "T", "status": "finished"},
        {"title": "T", "priority": "urgent"},
        {"title": "T", "description": "d" * 10_001},
        {"title": "T", "description": 5},
        {"title": "bad\u0000title"},
        {"title": "T", "description": "bad\u0000"},
        ["not", "an", "object"],
    ],
)
def test_create_rejects_invalid_input(client: TestClient, account: Account, body):
    response = client.post(TASKS, json=body, headers=account.headers)

    assert response.status_code == 422
    for issue in response.json()["detail"]:
        assert set(issue) == {"loc", "type", "msg"}
    assert listing(client, account)["total"] == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", str(uuid.uuid4())),
        ("owner_id", str(uuid.uuid4())),
        ("created_at", "2020-01-01T00:00:00Z"),
        ("updated_at", "2020-01-01T00:00:00Z"),
        ("completed_at", "2020-01-01T00:00:00Z"),
        ("unknown", "value"),
    ],
)
def test_create_rejects_server_managed_and_unknown_fields(
    client: TestClient, account: Account, field: str, value: str
):
    response = create(client, account, **{field: value})

    assert response.status_code == 422
    (issue,) = response.json()["detail"]
    assert issue["loc"] == ["body", field]
    assert issue["type"] == "extra_forbidden"
    assert listing(client, account)["total"] == 0


def test_create_title_boundaries(client: TestClient, account: Account):
    assert len(created(client, account, title="x" * 200)["title"]) == 200
    assert created(client, account, title="x")["title"] == "x"


def test_blank_description_is_stored_as_null(client: TestClient, account: Account):
    assert created(client, account, description="   ")["description"] is None


# --- read --------------------------------------------------------------------


def test_get_returns_the_task(client: TestClient, account: Account):
    task = created(client, account, description="Details", priority="low")

    response = client.get(task_url(task["id"]), headers=account.headers)

    assert response.status_code == 200
    assert response.json() == task


def assert_task_not_found(response) -> None:
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found."}


def test_get_unknown_task_is_404(client: TestClient, account: Account):
    assert_task_not_found(client.get(task_url(uuid.uuid4()), headers=account.headers))


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_malformed_task_id_is_422(client: TestClient, account: Account, method: str):
    kwargs = {"json": {"title": "T"}} if method == "patch" else {}

    response = client.request(
        method, task_url("not-a-uuid"), headers=account.headers, **kwargs
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "task_id"]


# --- update ------------------------------------------------------------------


def patch(client: TestClient, account: Account, task_id: str, **fields):
    return client.patch(task_url(task_id), json=fields, headers=account.headers)


def test_patch_changes_only_the_fields_sent(client: TestClient, account: Account):
    task = created(client, account, title="Old", description="Keep me", priority="low")

    response = patch(client, account, task["id"], title="  New title ")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "New title"
    assert body["description"] == "Keep me"
    assert body["priority"] == "low"
    assert body["status"] == "todo"
    assert body["id"] == task["id"]


def test_patch_every_editable_field(client: TestClient, account: Account):
    task = created(client, account)

    body = patch(
        client,
        account,
        task["id"],
        title="Renamed",
        description="Now described",
        status="in-progress",
        priority="high",
    ).json()

    assert (body["title"], body["description"]) == ("Renamed", "Now described")
    assert (body["status"], body["priority"]) == ("in-progress", "high")
    assert client.get(task_url(task["id"]), headers=account.headers).json() == body


def test_patch_updates_updated_at_and_keeps_created_at(
    client: TestClient, account: Account
):
    task = created(client, account)

    body = patch(client, account, task["id"], title="Changed").json()

    assert body["created_at"] == task["created_at"]
    assert timestamp(body["updated_at"]) > timestamp(task["updated_at"])


@pytest.mark.parametrize("value", [None, "", "   "])
def test_patch_can_clear_the_description(client: TestClient, account: Account, value):
    task = created(client, account, description="Remove me")

    body = patch(client, account, task["id"], description=value).json()

    assert body["description"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"status": None},
        {"priority": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"status": "in_progress"},
        {"priority": "urgent"},
        {"description": "d" * 10_001},
        {"title": "bad\u0000"},
    ],
)
def test_patch_rejects_invalid_input_and_changes_nothing(
    client: TestClient, account: Account, body: dict
):
    task = created(client, account, description="Original")

    response = client.patch(task_url(task["id"]), json=body, headers=account.headers)

    assert response.status_code == 422
    assert client.get(task_url(task["id"]), headers=account.headers).json() == task


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", str(uuid.uuid4())),
        ("owner_id", str(uuid.uuid4())),
        ("created_at", "2020-01-01T00:00:00Z"),
        ("updated_at", "2020-01-01T00:00:00Z"),
        ("completed_at", "2020-01-01T00:00:00Z"),
        ("completed_at", None),
    ],
)
def test_patch_rejects_ownership_and_timestamp_changes(
    client: TestClient,
    account: Account,
    migrated_engine: Engine,
    field: str,
    value,
):
    task = created(client, account, status="done")

    # Sent together with a valid change: the whole request must be refused.
    response = client.patch(
        task_url(task["id"]),
        json={"title": "Sneaky", field: value},
        headers=account.headers,
    )

    assert response.status_code == 422
    (issue,) = response.json()["detail"]
    assert issue["loc"] == ["body", field]
    assert issue["type"] == "extra_forbidden"
    assert client.get(task_url(task["id"]), headers=account.headers).json() == task
    assert stored(migrated_engine, task["id"]).owner_id == account.id


def test_patch_unknown_task_is_404(client: TestClient, account: Account):
    assert_task_not_found(patch(client, account, str(uuid.uuid4()), title="T"))


# --- delete ------------------------------------------------------------------


def test_delete_removes_the_task(
    client: TestClient, account: Account, migrated_engine: Engine
):
    task = created(client, account)
    other = created(client, account, title="Stays")

    response = client.delete(task_url(task["id"]), headers=account.headers)

    assert response.status_code == 204
    assert response.content == b""
    assert stored(migrated_engine, task["id"]) is None
    assert_task_not_found(client.get(task_url(task["id"]), headers=account.headers))
    assert [t["id"] for t in listing(client, account)["items"]] == [other["id"]]


def test_delete_twice_is_404_the_second_time(client: TestClient, account: Account):
    task = created(client, account)
    client.delete(task_url(task["id"]), headers=account.headers)

    assert_task_not_found(client.delete(task_url(task["id"]), headers=account.headers))


def test_delete_unknown_task_is_404(client: TestClient, account: Account):
    assert_task_not_found(
        client.delete(task_url(uuid.uuid4()), headers=account.headers)
    )


# --- authentication ----------------------------------------------------------

ENDPOINTS = [
    ("post", TASKS),
    ("get", TASKS),
    ("get", task_url(uuid.uuid4())),
    ("patch", task_url(uuid.uuid4())),
    ("delete", task_url(uuid.uuid4())),
]


def call(client: TestClient, method: str, url: str, headers: dict | None = None):
    kwargs = {"json": {"title": "T"}} if method in ("post", "patch") else {}
    return client.request(method, url, headers=headers or {}, **kwargs)


def assert_not_authenticated(response) -> None:
    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated."}
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(("method", "url"), ENDPOINTS)
def test_every_endpoint_requires_a_token(client: TestClient, method: str, url: str):
    assert_not_authenticated(call(client, method, url))


@pytest.mark.parametrize(("method", "url"), ENDPOINTS)
def test_every_endpoint_rejects_an_invalid_token(
    client: TestClient, method: str, url: str
):
    headers = {"Authorization": "Bearer not-a-real-token"}

    assert_not_authenticated(call(client, method, url, headers))


@pytest.mark.parametrize(("method", "url"), ENDPOINTS)
def test_every_endpoint_rejects_a_deactivated_account(
    client: TestClient,
    migrated_engine: Engine,
    settings: Settings,
    method: str,
    url: str,
):
    inactive = make_account(migrated_engine, settings, is_active=False)

    assert_not_authenticated(call(client, method, url, inactive.headers))


def test_authentication_is_checked_before_validation(client: TestClient):
    # An anonymous caller learns nothing about what a valid body looks like.
    assert_not_authenticated(client.post(TASKS, json={"nonsense": True}))
    assert_not_authenticated(client.get(TASKS, params={"page_size": 100000}))


def test_unauthenticated_requests_create_nothing(
    client: TestClient, migrated_engine: Engine
):
    client.post(TASKS, json={"title": "Anonymous"})

    with Session(migrated_engine) as session:
        assert session.scalars(select(Task)).all() == []


# --- completion timestamp ----------------------------------------------------


def test_new_done_task_gets_a_completion_time(client: TestClient, account: Account):
    task = created(client, account, status="done")

    assert task["completed_at"] is not None
    assert timestamp(task["completed_at"]) >= timestamp(task["created_at"])
    assert task["completed_at"].endswith("Z")


@pytest.mark.parametrize("status", ["todo", "in-progress"])
def test_new_unfinished_task_has_no_completion_time(
    client: TestClient, account: Account, status: str
):
    assert created(client, account, status=status)["completed_at"] is None


@pytest.mark.parametrize("start", ["todo", "in-progress"])
def test_completing_a_task_sets_the_completion_time(
    client: TestClient, account: Account, start: str
):
    task = created(client, account, status=start)

    body = patch(client, account, task["id"], status="done").json()

    assert body["status"] == "done"
    assert timestamp(body["completed_at"]) > timestamp(task["created_at"])
    assert body["completed_at"] == body["updated_at"]


def test_editing_a_completed_task_preserves_the_completion_time(
    client: TestClient, account: Account
):
    task = created(client, account)
    done = patch(client, account, task["id"], status="done").json()

    edited = patch(
        client,
        account,
        task["id"],
        title="Reworded",
        description="More",
        priority="low",
    ).json()

    assert edited["status"] == "done"
    assert edited["completed_at"] == done["completed_at"]
    assert timestamp(edited["updated_at"]) > timestamp(done["updated_at"])


def test_sending_done_again_does_not_move_the_completion_time(
    client: TestClient, account: Account
):
    task = created(client, account, status="done")

    again = patch(client, account, task["id"], status="done").json()
    with_edit = patch(
        client, account, task["id"], status="done", title="Renamed"
    ).json()

    assert again["completed_at"] == task["completed_at"]
    assert with_edit["completed_at"] == task["completed_at"]


@pytest.mark.parametrize("reopened_as", ["todo", "in-progress"])
def test_reopening_a_task_clears_the_completion_time(
    client: TestClient, account: Account, reopened_as: str
):
    task = created(client, account, status="done")

    body = patch(client, account, task["id"], status=reopened_as).json()

    assert body["status"] == reopened_as
    assert body["completed_at"] is None


def test_completing_again_after_reopening_sets_a_new_later_time(
    client: TestClient, account: Account
):
    task = created(client, account, status="done")
    patch(client, account, task["id"], status="todo")

    again = patch(client, account, task["id"], status="done").json()

    assert timestamp(again["completed_at"]) > timestamp(task["completed_at"])


def test_moving_between_unfinished_statuses_leaves_no_completion_time(
    client: TestClient, account: Account
):
    task = created(client, account)

    body = patch(client, account, task["id"], status="in-progress").json()
    back = patch(client, account, task["id"], status="todo").json()

    assert body["completed_at"] is None
    assert back["completed_at"] is None


def test_completion_time_in_the_database_matches_the_response(
    client: TestClient, account: Account, migrated_engine: Engine
):
    task = created(client, account)
    body = patch(client, account, task["id"], status="done").json()

    row = stored(migrated_engine, task["id"])

    assert row.completed_at == timestamp(body["completed_at"])
    assert row.completed_at.utcoffset().total_seconds() == 0
