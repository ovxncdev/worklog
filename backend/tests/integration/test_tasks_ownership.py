"""One user can never see or change another user's tasks."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tests.integration.auth_helpers import api_client
from tests.integration.task_helpers import (
    Account,
    created,
    listing,
    make_account,
    task_url,
    titles,
)
from worklog.core.config import Settings
from worklog.models import Task

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with api_client(settings) as client:
        yield client


@pytest.fixture
def alice(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    # Depends on clean_state so the tables are emptied before, never after,
    # this account is created.
    return make_account(migrated_engine, settings)


@pytest.fixture
def mallory(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    # Depends on clean_state so the tables are emptied before, never after,
    # this account is created.
    return make_account(migrated_engine, settings)


def assert_task_not_found(response) -> None:
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found."}


def test_another_users_task_cannot_be_read(
    client: TestClient, alice: Account, mallory: Account
):
    task = created(client, alice, title="Alice's secret plan")

    response = client.get(task_url(task["id"]), headers=mallory.headers)

    assert_task_not_found(response)
    assert "secret" not in response.text


def test_another_users_task_cannot_be_updated(
    client: TestClient, alice: Account, mallory: Account
):
    task = created(client, alice, title="Alice's task")

    response = client.patch(
        task_url(task["id"]),
        json={"title": "Hijacked", "status": "done"},
        headers=mallory.headers,
    )

    assert_task_not_found(response)
    assert client.get(task_url(task["id"]), headers=alice.headers).json() == task


def test_another_users_task_cannot_be_deleted(
    client: TestClient, alice: Account, mallory: Account
):
    task = created(client, alice)

    assert_task_not_found(client.delete(task_url(task["id"]), headers=mallory.headers))
    assert client.get(task_url(task["id"]), headers=alice.headers).status_code == 200


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_someone_elses_task_looks_exactly_like_a_missing_one(
    client: TestClient, alice: Account, mallory: Account, method: str
):
    import uuid

    task = created(client, alice)
    kwargs = {"json": {"title": "T"}} if method == "patch" else {}

    foreign = client.request(
        method, task_url(task["id"]), headers=mallory.headers, **kwargs
    )
    missing = client.request(
        method, task_url(uuid.uuid4()), headers=mallory.headers, **kwargs
    )

    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
    assert foreign.headers.keys() == missing.headers.keys()


def test_list_contains_only_the_callers_tasks(
    client: TestClient, alice: Account, mallory: Account
):
    created(client, alice, title="Alice 1")
    created(client, alice, title="Alice 2")
    created(client, mallory, title="Mallory 1")

    assert set(titles(client, alice)) == {"Alice 1", "Alice 2"}
    assert titles(client, mallory) == ["Mallory 1"]
    assert listing(client, alice)["total"] == 2
    assert listing(client, mallory)["total"] == 1


def test_search_filters_and_paging_never_reach_other_users_tasks(
    client: TestClient, alice: Account, mallory: Account
):
    for number in range(5):
        created(
            client,
            alice,
            title=f"Budget review {number}",
            status="done",
            priority="high",
        )

    for params in (
        {"search": "budget"},
        {"status": "done"},
        {"priority": "high"},
        {"search": "%"},
        {"page_size": 100},
        {"page": 2, "page_size": 1},
        {"sort": "title", "order": "asc"},
    ):
        page = listing(client, mallory, **params)
        assert (page["items"], page["total"]) == ([], 0), params


def test_owner_cannot_be_chosen_or_changed_through_the_api(
    client: TestClient, alice: Account, mallory: Account, migrated_engine: Engine
):
    as_other = client.post(
        "/api/tasks",
        json={"title": "For Alice", "owner_id": str(alice.id)},
        headers=mallory.headers,
    )
    mine = created(client, mallory, title="Mallory's own")
    give_away = client.patch(
        task_url(mine["id"]),
        json={"owner_id": str(alice.id)},
        headers=mallory.headers,
    )

    assert as_other.status_code == 422
    assert give_away.status_code == 422
    with Session(migrated_engine) as session:
        owners = session.scalars(select(Task.owner_id)).all()
    assert owners == [mallory.id]
    assert listing(client, alice)["total"] == 0


def test_two_users_can_use_the_same_title_independently(
    client: TestClient, alice: Account, mallory: Account
):
    hers = created(client, alice, title="Shared name")
    his = created(client, mallory, title="Shared name")

    client.delete(task_url(his["id"]), headers=mallory.headers)

    assert hers["id"] != his["id"]
    assert titles(client, alice) == ["Shared name"]
    assert titles(client, mallory) == []


def test_deleting_a_user_removes_access_to_their_tasks(
    client: TestClient, alice: Account, migrated_engine: Engine
):
    from worklog.models import User

    task = created(client, alice)
    with Session(migrated_engine) as session:
        session.delete(session.get(User, alice.id))
        session.commit()

    response = client.get(task_url(task["id"]), headers=alice.headers)

    assert response.status_code == 401
    with Session(migrated_engine) as session:
        assert session.scalars(select(Task)).all() == []
