"""Search, filtering, sorting and pagination of GET /api/tasks."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.integration.auth_helpers import api_client
from tests.integration.task_helpers import (
    TASKS,
    Account,
    created,
    listing,
    make_account,
    task_url,
    titles,
)
from worklog.core.config import Settings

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


def make_many(client: TestClient, account: Account, count: int) -> list[str]:
    """Create ``count`` tasks; returns their titles, oldest first."""
    names = [f"Task {number:02d}" for number in range(1, count + 1)]
    for name in names:
        created(client, account, title=name)
    return names


# --- shape and defaults ------------------------------------------------------


def test_empty_list(client: TestClient, account: Account):
    assert listing(client, account) == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 10,
        "pages": 0,
    }


def test_default_order_is_newest_first(client: TestClient, account: Account):
    names = make_many(client, account, 3)

    assert titles(client, account) == list(reversed(names))


# --- pagination --------------------------------------------------------------


def test_default_page_holds_ten_tasks(client: TestClient, account: Account):
    make_many(client, account, 12)

    page = listing(client, account)

    assert len(page["items"]) == 10
    assert (page["total"], page["page"], page["page_size"], page["pages"]) == (
        12,
        1,
        10,
        2,
    )


def test_pages_partition_the_tasks_without_overlap_or_gaps(
    client: TestClient, account: Account
):
    names = make_many(client, account, 7)

    pages = [titles(client, account, page=number, page_size=3) for number in (1, 2, 3)]

    assert [len(page) for page in pages] == [3, 3, 1]
    assert [title for page in pages for title in page] == list(reversed(names))
    assert listing(client, account, page=3, page_size=3)["pages"] == 3


def test_page_past_the_end_is_empty_but_still_reports_the_total(
    client: TestClient, account: Account
):
    make_many(client, account, 2)

    page = listing(client, account, page=5)

    assert page["items"] == []
    assert (page["total"], page["page"], page["pages"]) == (2, 5, 1)


def test_page_size_bounds(client: TestClient, account: Account):
    make_many(client, account, 3)

    assert len(listing(client, account, page_size=1)["items"]) == 1
    assert listing(client, account, page_size=100)["page_size"] == 100


@pytest.mark.parametrize(
    "params",
    [
        {"page_size": 0},
        {"page_size": 101},
        {"page_size": 1_000_000},
        {"page_size": -5},
        {"page_size": "all"},
        {"page": 0},
        {"page": -1},
        {"page": 10_001},
        {"page": "first"},
        {"sort": "owner_id"},
        {"sort": "description"},
        {"order": "random"},
        {"status": "in_progress"},
        {"status": "closed"},
        {"priority": "urgent"},
        {"search": "x" * 201},
        {"owner_id": "00000000-0000-0000-0000-000000000000"},
        {"limit": 5},
        {"offset": 10},
    ],
)
def test_invalid_query_parameters_are_rejected(
    client: TestClient, account: Account, params: dict
):
    response = client.get(TASKS, params=params, headers=account.headers)

    assert response.status_code == 422
    (issue,) = response.json()["detail"]
    assert issue["loc"] == ["query", next(iter(params))]


# --- search ------------------------------------------------------------------


def test_search_matches_part_of_the_title_ignoring_case(
    client: TestClient, account: Account
):
    for title in ("Write REPORT", "Quarterly report draft", "Book flights"):
        created(client, account, title=title)

    assert set(titles(client, account, search="report")) == {
        "Write REPORT",
        "Quarterly report draft",
    }
    assert titles(client, account, search="FLIGHT") == ["Book flights"]
    assert titles(client, account, search="nothing-matches") == []


def test_search_looks_at_titles_only(client: TestClient, account: Account):
    created(client, account, title="Plain", description="mentions budget here")

    assert titles(client, account, search="budget") == []


def test_search_treats_wildcard_characters_literally(
    client: TestClient, account: Account
):
    for title in (
        "100% done",
        "100 percent",
        "snake_case",
        "snakeXcase",
        "back\\slash",
    ):
        created(client, account, title=title)

    assert titles(client, account, search="100%") == ["100% done"]
    assert titles(client, account, search="snake_case") == ["snake_case"]
    assert titles(client, account, search="%") == ["100% done"]
    assert titles(client, account, search="_") == ["snake_case"]
    assert titles(client, account, search="\\") == ["back\\slash"]


def test_search_text_cannot_inject_sql(client: TestClient, account: Account):
    created(client, account, title="Harmless")

    assert titles(client, account, search="' OR '1'='1") == []
    assert titles(client, account, search="'; DROP TABLE tasks; --") == []
    assert listing(client, account)["total"] == 1


def test_blank_search_is_ignored(client: TestClient, account: Account):
    make_many(client, account, 2)

    assert listing(client, account, search="   ")["total"] == 2


def test_total_counts_matches_not_everything(client: TestClient, account: Account):
    make_many(client, account, 5)
    created(client, account, title="Special one")
    created(client, account, title="Special two")

    page = listing(client, account, search="special", page_size=1)

    assert (page["total"], page["pages"], len(page["items"])) == (2, 2, 1)


# --- filters -----------------------------------------------------------------


@pytest.fixture
def mixed(client: TestClient, account: Account) -> None:
    for title, status, priority in [
        ("A", "todo", "low"),
        ("B", "todo", "high"),
        ("C", "in-progress", "medium"),
        ("D", "done", "high"),
        ("E", "done", "low"),
    ]:
        created(client, account, title=title, status=status, priority=priority)


@pytest.mark.usefixtures("mixed")
@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"status": "todo"}, {"A", "B"}),
        ({"status": "in-progress"}, {"C"}),
        ({"status": "done"}, {"D", "E"}),
        ({"priority": "high"}, {"B", "D"}),
        ({"priority": "medium"}, {"C"}),
        ({"priority": "low"}, {"A", "E"}),
        ({"status": "done", "priority": "high"}, {"D"}),
        ({"status": "todo", "priority": "medium"}, set()),
        ({"status": "done", "search": "e"}, {"E"}),
        ({"status": "done", "priority": "low", "search": "E"}, {"E"}),
    ],
)
def test_filters(client: TestClient, account: Account, params: dict, expected: set):
    page = listing(client, account, **params)

    assert {task["title"] for task in page["items"]} == expected
    assert page["total"] == len(expected)


# --- sorting -----------------------------------------------------------------


def test_sort_by_title_ignores_case(client: TestClient, account: Account):
    for title in ("banana", "Apple", "cherry", "apple pie"):
        created(client, account, title=title)

    ascending = titles(client, account, sort="title", order="asc")

    assert ascending == ["Apple", "apple pie", "banana", "cherry"]
    assert titles(client, account, sort="title", order="desc") == ascending[::-1]


@pytest.mark.usefixtures("mixed")
def test_sort_by_status_uses_workflow_order(client: TestClient, account: Account):
    def statuses(order: str) -> list[str]:
        items = listing(client, account, sort="status", order=order)["items"]
        return [task["status"] for task in items]

    # Alphabetical order would put "done" first.
    assert statuses("asc") == ["todo", "todo", "in-progress", "done", "done"]
    assert statuses("desc") == ["done", "done", "in-progress", "todo", "todo"]


@pytest.mark.usefixtures("mixed")
def test_sort_by_priority_uses_low_medium_high(client: TestClient, account: Account):
    def priorities(order: str) -> list[str]:
        items = listing(client, account, sort="priority", order=order)["items"]
        return [task["priority"] for task in items]

    # Alphabetical order would be high, low, medium.
    assert priorities("asc") == ["low", "low", "medium", "high", "high"]
    assert priorities("desc") == ["high", "high", "medium", "low", "low"]


def test_sort_by_created_at(client: TestClient, account: Account):
    names = make_many(client, account, 4)

    assert titles(client, account, sort="created_at", order="asc") == names
    assert titles(client, account, sort="created_at", order="desc") == names[::-1]


def test_sort_by_updated_at(client: TestClient, account: Account):
    tasks = [created(client, account, title=name) for name in ("A", "B", "C")]
    client.patch(
        task_url(tasks[0]["id"]), json={"priority": "high"}, headers=account.headers
    )

    assert titles(client, account, sort="updated_at", order="desc") == ["A", "C", "B"]
    assert titles(client, account, sort="updated_at", order="asc") == ["B", "C", "A"]


def test_sort_by_completed_at_keeps_unfinished_tasks_last_in_both_directions(
    client: TestClient, account: Account
):
    created(client, account, title="Open 1")
    created(client, account, title="Done first", status="done")
    created(client, account, title="Open 2", status="in-progress")
    created(client, account, title="Done second", status="done")

    ascending = titles(client, account, sort="completed_at", order="asc")
    descending = titles(client, account, sort="completed_at", order="desc")

    assert ascending[:2] == ["Done first", "Done second"]
    assert descending[:2] == ["Done second", "Done first"]
    assert set(ascending[2:]) == set(descending[2:]) == {"Open 1", "Open 2"}


def test_ties_are_broken_deterministically_so_paging_is_stable(
    client: TestClient, account: Account
):
    # Twelve tasks that are identical in every sortable field except id and
    # creation time. Sorting by priority alone would leave their order
    # undefined; the tie-breakers must make it total.
    ids = [created(client, account, title="Same")["id"] for _ in range(12)]

    def paged(sort: str) -> list[str]:
        collected: list[str] = []
        for page in (1, 2, 3):
            items = listing(client, account, sort=sort, page=page, page_size=5)["items"]
            collected += [task["id"] for task in items]
        return collected

    for sort in ("priority", "status", "title", "completed_at"):
        first, second = paged(sort), paged(sort)
        assert first == second, sort
        assert sorted(first) == sorted(ids), sort  # every task exactly once
        assert first == list(reversed(ids)), sort  # newest first within ties
