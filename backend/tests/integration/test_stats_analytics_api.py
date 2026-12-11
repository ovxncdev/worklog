"""GET /api/stats and GET /api/analytics against the real database."""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.integration.analytics_helpers import (
    ANALYTICS,
    STATS,
    add_done,
    add_task,
    client_at,
    utc,
)
from tests.integration.task_helpers import Account, created, make_account, task_url
from worklog.core.config import Settings
from worklog.modules.tasks.models import TaskPriority, TaskStatus

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]

TORONTO = "America/Toronto"


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with client_at(settings) as client:
        yield client


@pytest.fixture
def account(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    return make_account(migrated_engine, settings)


@pytest.fixture
def other(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    return make_account(migrated_engine, settings)


def stats(client: TestClient, account: Account) -> dict:
    response = client.get(STATS, headers=account.headers)
    assert response.status_code == 200, response.text
    return response.json()


def analytics(client: TestClient, account: Account, **params) -> dict:
    response = client.get(ANALYTICS, params=params, headers=account.headers)
    assert response.status_code == 200, response.text
    return response.json()


def by_date(completions: list[dict]) -> dict[str, int]:
    return {day["date"]: day["count"] for day in completions}


# --- /stats ------------------------------------------------------------------


def test_stats_for_a_user_with_no_tasks(client: TestClient, account: Account):
    assert stats(client, account) == {
        "total_tasks": 0,
        "completed_tasks": 0,
        "pending_tasks": 0,
        "average_completion_seconds": None,
        "status_distribution": [
            {"status": "todo", "count": 0},
            {"status": "in-progress", "count": 0},
            {"status": "done", "count": 0},
        ],
    }


def test_stats_are_calculated_from_the_stored_tasks(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start = utc(2026, 12, 1, 9)
    add_task(migrated_engine, account.id, created=start)
    add_task(migrated_engine, account.id, created=start)
    add_task(migrated_engine, account.id, created=start, status=TaskStatus.IN_PROGRESS)
    add_done(migrated_engine, account.id, start + timedelta(hours=2), created=start)
    add_done(migrated_engine, account.id, start + timedelta(hours=6), created=start)

    body = stats(client, account)

    assert body["total_tasks"] == 5
    assert body["completed_tasks"] == 2
    assert body["pending_tasks"] == 3
    assert body["average_completion_seconds"] == 4 * 3600
    assert body["status_distribution"] == [
        {"status": "todo", "count": 2},
        {"status": "in-progress", "count": 1},
        {"status": "done", "count": 2},
    ]


def test_stats_follow_changes_made_through_the_tasks_api(
    client: TestClient, account: Account
):
    first = created(client, account)
    created(client, account, status="in-progress")
    assert (
        stats(client, account)["completed_tasks"],
        stats(client, account)["pending_tasks"],
    ) == (0, 2)

    client.patch(
        task_url(first["id"]), json={"status": "done"}, headers=account.headers
    )
    completed = stats(client, account)
    assert (
        completed["total_tasks"],
        completed["completed_tasks"],
        completed["pending_tasks"],
    ) == (2, 1, 1)
    assert completed["average_completion_seconds"] >= 0

    client.patch(
        task_url(first["id"]), json={"status": "todo"}, headers=account.headers
    )
    reopened = stats(client, account)
    assert (reopened["completed_tasks"], reopened["average_completion_seconds"]) == (
        0,
        None,
    )

    client.delete(task_url(first["id"]), headers=account.headers)
    assert stats(client, account)["total_tasks"] == 1


# --- /analytics: shape and window --------------------------------------------


def test_analytics_for_a_user_with_no_tasks(client: TestClient, account: Account):
    body = analytics(client, account, days=7)

    assert body["timezone"] == "UTC"
    assert (body["days"], body["start_date"], body["end_date"]) == (
        7,
        "2026-12-01",
        "2026-12-07",
    )
    assert [day["count"] for day in body["completions"]] == [0] * 7
    assert [day["date"] for day in body["completions"]] == [
        f"2026-12-0{d}" for d in range(1, 8)
    ]
    assert (body["completed_count"], body["created_count"]) == (0, 0)
    assert body["status_distribution"] == [
        {"status": "todo", "count": 0},
        {"status": "in-progress", "count": 0},
        {"status": "done", "count": 0},
    ]
    assert body["priority_distribution"] == [
        {"priority": "high", "count": 0, "percent": 0.0},
        {"priority": "medium", "count": 0, "percent": 0.0},
        {"priority": "low", "count": 0, "percent": 0.0},
    ]


def test_default_window_is_30_days_in_utc(client: TestClient, account: Account):
    body = analytics(client, account)

    assert (body["days"], body["timezone"]) == (30, "UTC")
    assert (body["start_date"], body["end_date"]) == ("2026-11-08", "2026-12-07")
    assert len(body["completions"]) == 30


@pytest.mark.parametrize(
    ("days", "start_date"), [(7, "2026-12-01"), (30, "2026-11-08"), (90, "2026-09-09")]
)
def test_each_window_has_exactly_that_many_days(
    client: TestClient, account: Account, days: int, start_date: str
):
    body = analytics(client, account, days=days)

    assert len(body["completions"]) == days
    assert body["completions"][0]["date"] == body["start_date"] == start_date
    assert body["completions"][-1]["date"] == body["end_date"] == "2026-12-07"


def test_date_filtering_across_the_three_windows(
    client: TestClient, account: Account, migrated_engine: Engine
):
    for completed in (
        utc(2026, 12, 7, 9),  # today: in all three
        utc(2026, 12, 1, 0, 0),  # first instant of the 7-day window
        utc(2026, 11, 30, 23, 59),  # one minute before it: 30 and 90 only
        utc(2026, 11, 8, 0, 0),  # first instant of the 30-day window
        utc(2026, 11, 7, 23, 59),  # one minute before it: 90 only
        utc(2026, 9, 9, 0, 0),  # first instant of the 90-day window
        utc(2026, 9, 8, 23, 59),  # one minute before it: in none
    ):
        add_done(migrated_engine, account.id, completed)

    assert analytics(client, account, days=7)["completed_count"] == 2
    assert analytics(client, account, days=30)["completed_count"] == 4
    assert analytics(client, account, days=90)["completed_count"] == 6


def test_completions_are_placed_on_their_days(
    client: TestClient, account: Account, migrated_engine: Engine
):
    add_done(migrated_engine, account.id, utc(2026, 12, 5, 8))
    add_done(migrated_engine, account.id, utc(2026, 12, 5, 20))
    add_done(migrated_engine, account.id, utc(2026, 12, 7, 1))

    body = analytics(client, account, days=7)

    assert by_date(body["completions"]) == {
        "2026-12-01": 0,
        "2026-12-02": 0,
        "2026-12-03": 0,
        "2026-12-04": 0,
        "2026-12-05": 2,
        "2026-12-06": 0,
        "2026-12-07": 1,
    }
    assert body["completed_count"] == 3


def test_distributions_use_tasks_created_in_the_window(
    client: TestClient, account: Account, migrated_engine: Engine
):
    inside, outside = utc(2026, 12, 3), utc(2026, 11, 1)
    add_task(migrated_engine, account.id, created=inside, priority=TaskPriority.HIGH)
    add_task(
        migrated_engine,
        account.id,
        created=inside,
        status=TaskStatus.IN_PROGRESS,
        priority=TaskPriority.HIGH,
    )
    add_done(
        migrated_engine,
        account.id,
        utc(2026, 12, 4),
        created=inside,
        priority=TaskPriority.LOW,
    )
    add_task(migrated_engine, account.id, created=inside)
    # Created before the window but completed inside it.
    add_done(migrated_engine, account.id, utc(2026, 12, 5), created=outside)

    week = analytics(client, account, days=7)
    quarter = analytics(client, account, days=90)

    assert (week["created_count"], week["completed_count"]) == (4, 2)
    assert week["status_distribution"] == [
        {"status": "todo", "count": 2},
        {"status": "in-progress", "count": 1},
        {"status": "done", "count": 1},
    ]
    assert week["priority_distribution"] == [
        {"priority": "high", "count": 2, "percent": 50.0},
        {"priority": "medium", "count": 1, "percent": 25.0},
        {"priority": "low", "count": 1, "percent": 25.0},
    ]
    assert (quarter["created_count"], quarter["completed_count"]) == (5, 2)


# --- /analytics: time zones --------------------------------------------------


def test_the_time_zone_decides_which_day_a_completion_belongs_to(
    client: TestClient, account: Account, migrated_engine: Engine
):
    # 03:30 UTC on 7 Dec is 22:30 on 6 Dec in Toronto.
    add_done(migrated_engine, account.id, utc(2026, 12, 7, 3, 30))

    in_utc = analytics(client, account, days=7, tz="UTC")
    in_toronto = analytics(client, account, days=7, tz=TORONTO)

    assert in_toronto["timezone"] == TORONTO
    assert by_date(in_utc["completions"])["2026-12-07"] == 1
    assert by_date(in_toronto["completions"])["2026-12-06"] == 1
    assert by_date(in_toronto["completions"])["2026-12-07"] == 0


def test_today_itself_depends_on_the_time_zone(settings: Settings, account: Account):
    # At 02:00 UTC on 7 Dec it is already the 7th in UTC and Auckland, but
    # still the 6th in Toronto.
    with client_at(settings, utc(2026, 12, 7, 2, 0)) as early:
        assert analytics(early, account, days=7, tz="UTC")["end_date"] == "2026-12-07"
        assert analytics(early, account, days=7, tz=TORONTO)["end_date"] == "2026-12-06"
        assert (
            analytics(early, account, days=7, tz=TORONTO)["start_date"] == "2026-11-30"
        )
        auckland = analytics(early, account, days=7, tz="Pacific/Auckland")
        assert auckland["end_date"] == "2026-12-07"


def test_window_edge_is_local_midnight(
    client: TestClient, account: Account, migrated_engine: Engine
):
    # Toronto is UTC-5 in December, so its 1 Dec starts at 05:00 UTC.
    add_done(migrated_engine, account.id, utc(2026, 12, 1, 4, 59))  # 30 Nov 23:59 local
    add_done(migrated_engine, account.id, utc(2026, 12, 1, 5, 0))  # 1 Dec 00:00 local

    body = analytics(client, account, days=7, tz=TORONTO)

    assert body["start_date"] == "2026-12-01"
    assert body["completed_count"] == 1
    assert by_date(body["completions"])["2026-12-01"] == 1


def test_week_containing_a_clock_change_still_has_seven_distinct_days(
    settings: Settings, account: Account, migrated_engine: Engine
):
    # Toronto's clocks go back at 06:00 UTC on 1 November 2026.
    add_done(migrated_engine, account.id, utc(2026, 11, 1, 5, 30))  # 01:30 EDT
    add_done(migrated_engine, account.id, utc(2026, 11, 1, 6, 30))  # 01:30 EST
    add_done(migrated_engine, account.id, utc(2026, 11, 2, 4, 30))  # 23:30 EST, 1 Nov

    with client_at(settings, utc(2026, 11, 3, 15, 0)) as client:
        body = analytics(client, account, days=7, tz=TORONTO)

    dates = [day["date"] for day in body["completions"]]
    assert len(dates) == len(set(dates)) == 7
    assert by_date(body["completions"])["2026-11-01"] == 3


# --- validation --------------------------------------------------------------


@pytest.mark.parametrize(
    "params",
    [
        {"days": 14},
        {"days": 0},
        {"days": 365},
        {"days": "month"},
        {"days": -7},
        {"tz": "Mars/Olympus"},
        {"tz": "EST5"},
        {"tz": "../../etc/passwd"},
        {"tz": ""},
        {"owner_id": "00000000-0000-0000-0000-000000000000"},
        {"start_date": "2020-01-01"},
    ],
)
def test_invalid_analytics_parameters_are_rejected(
    client: TestClient, account: Account, params: dict
):
    response = client.get(ANALYTICS, params=params, headers=account.headers)

    assert response.status_code == 422
    (issue,) = response.json()["detail"]
    assert issue["loc"] == ["query", next(iter(params))]
    assert set(issue) == {"loc", "type", "msg"}


# --- authentication and isolation --------------------------------------------


@pytest.mark.parametrize("url", [STATS, ANALYTICS])
def test_authentication_is_required(client: TestClient, url: str):
    for headers in ({}, {"Authorization": "Bearer not-a-token"}):
        response = client.get(url, headers=headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Not authenticated."}


@pytest.mark.parametrize("url", [STATS, ANALYTICS])
def test_deactivated_account_is_refused(
    client: TestClient, migrated_engine: Engine, settings: Settings, url: str
):
    inactive = make_account(migrated_engine, settings, is_active=False)

    assert client.get(url, headers=inactive.headers).status_code == 401


def test_authentication_is_checked_before_validation(client: TestClient):
    assert client.get(ANALYTICS, params={"days": 14}).status_code == 401


def test_another_users_tasks_never_appear_in_stats_or_analytics(
    client: TestClient, account: Account, other: Account, migrated_engine: Engine
):
    for day in (1, 3, 5, 7):
        add_done(
            migrated_engine, other.id, utc(2026, 12, day, 9), priority=TaskPriority.HIGH
        )
    add_task(migrated_engine, other.id, created=utc(2026, 12, 2))
    empty_stats = stats(client, account)
    empty_analytics = analytics(client, account, days=90)

    assert empty_stats["total_tasks"] == 0
    assert empty_stats["average_completion_seconds"] is None
    assert (empty_analytics["completed_count"], empty_analytics["created_count"]) == (
        0,
        0,
    )
    assert sum(day["count"] for day in empty_analytics["completions"]) == 0

    # And the other way: one user's own data is unaffected by the other's.
    add_done(migrated_engine, account.id, utc(2026, 12, 6, 9))
    assert stats(client, account)["total_tasks"] == 1
    assert stats(client, other)["total_tasks"] == 5
    assert analytics(client, account, days=7)["completed_count"] == 1
    assert analytics(client, other, days=7)["completed_count"] == 4
