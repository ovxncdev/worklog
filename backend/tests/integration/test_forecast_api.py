"""GET /api/forecast against the real database."""

from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.integration.analytics_helpers import (
    FORECAST,
    NOW,
    add_done,
    add_task,
    client_at,
    utc,
)
from tests.integration.task_helpers import Account, created, make_account
from worklog.core.config import Settings

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]

TORONTO = "America/Toronto"
TODAY = date(2026, 12, 7)  # a Monday; see analytics_helpers.NOW

RESPONSE_FIELDS = {
    "timezone",
    "method",
    "history_days",
    "min_history_days",
    "max_history_days",
    "history",
    "today",
    "predictions",
    "predicted_total",
    "daily_average",
}


@pytest.fixture(params=["sql", "python"])
def forecast_settings(settings: Settings, request: pytest.FixtureRequest) -> Settings:
    """Every test in this file runs twice: once counting completions in
    PostgreSQL (the default) and once with the original Python counting.
    Both must satisfy the same expectations."""
    return settings.model_copy(update={"forecast_aggregation": request.param})


@pytest.fixture
def client(forecast_settings: Settings) -> Iterator[TestClient]:
    with client_at(forecast_settings) as client:
        yield client


@pytest.fixture
def account(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    return make_account(migrated_engine, settings)


@pytest.fixture
def other(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    return make_account(migrated_engine, settings)


def forecast(client: TestClient, account: Account, **params) -> dict:
    response = client.get(FORECAST, params=params, headers=account.headers)
    assert response.status_code == 200, response.text
    return response.json()


def noon(day: date):
    return utc(day.year, day.month, day.day, 12)


def start_history(engine: Engine, account: Account, days: int) -> None:
    """An unfinished task created ``days`` days ago: that much history."""
    add_task(engine, account.id, created=noon(TODAY - timedelta(days=days)))


# --- no forecast -------------------------------------------------------------


def test_user_with_no_tasks_gets_an_explicit_no_forecast(
    client: TestClient, account: Account
):
    assert forecast(client, account) == {
        "timezone": "UTC",
        "method": "insufficient_history",
        "history_days": 0,
        "min_history_days": 7,
        "max_history_days": 56,
        "history": [],
        "today": {"date": "2026-12-07", "count": 0},
        "predictions": [],
        "predicted_total": None,
        "daily_average": None,
    }


def test_less_than_a_week_of_history_gives_no_forecast(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 6)
    add_done(migrated_engine, account.id, noon(TODAY - timedelta(days=2)))

    body = forecast(client, account)

    assert body["method"] == "insufficient_history"
    assert body["history_days"] == 6 < body["min_history_days"]
    assert len(body["history"]) == 6
    assert body["predictions"] == []
    assert body["predicted_total"] is None
    assert body["daily_average"] is None


def test_tasks_created_only_today_give_no_history(client: TestClient, account: Account):
    created(client, account, status="done")  # created "now" by the real clock

    # The API clock is pinned, the database clock is not, so only the shape
    # is asserted here: whatever today is, a task created today or later
    # can never produce a complete day of history on the pinned date.
    body = forecast(client, account)

    assert body["method"] == "insufficient_history"
    assert body["predictions"] == []


# --- forecasts ---------------------------------------------------------------


def test_weekday_average_forecast(
    client: TestClient, account: Account, migrated_engine: Engine
):
    # Four full weeks of history: 9 Nov (Mon) to 6 Dec (Sun).
    start_history(migrated_engine, account, 28)
    for monday, count in ((9, 4), (16, 2), (30, 2)):  # Mondays: 4, 2, 0, 2
        for _ in range(count):
            add_done(migrated_engine, account.id, utc(2026, 11, monday))
    add_done(migrated_engine, account.id, utc(2026, 11, 10))  # one Tuesday of four
    for friday in (utc(2026, 11, 13), utc(2026, 12, 4)):
        for _ in range(3):
            add_done(migrated_engine, account.id, friday)

    body = forecast(client, account)

    assert set(body) == RESPONSE_FIELDS
    assert body["method"] == "weekday_average"
    assert body["history_days"] == len(body["history"]) == 28
    assert (body["history"][0]["date"], body["history"][-1]["date"]) == (
        "2026-11-09",
        "2026-12-06",
    )
    assert [(p["date"], p["weekday"]) for p in body["predictions"]] == [
        ("2026-12-08", "Tuesday"),
        ("2026-12-09", "Wednesday"),
        ("2026-12-10", "Thursday"),
        ("2026-12-11", "Friday"),
        ("2026-12-12", "Saturday"),
        ("2026-12-13", "Sunday"),
        ("2026-12-14", "Monday"),
    ]
    assert [p["predicted"] for p in body["predictions"]] == pytest.approx(
        [0.25, 0.0, 0.0, 1.5, 0.0, 0.0, 2.0]
    )
    assert body["predicted_total"] == pytest.approx(3.75)
    assert body["daily_average"] == pytest.approx(3.75 / 7)


def test_overall_average_fallback(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 10)
    for offset in (1, 1, 4, 9, 9):
        add_done(migrated_engine, account.id, noon(TODAY - timedelta(days=offset)))

    body = forecast(client, account)

    assert body["method"] == "overall_average"
    assert body["history_days"] == 10
    assert [p["predicted"] for p in body["predictions"]] == pytest.approx([0.5] * 7)
    assert body["predicted_total"] == pytest.approx(3.5)
    assert body["daily_average"] == pytest.approx(0.5)


def test_history_lists_every_day_including_zero_days(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 8)
    add_done(migrated_engine, account.id, noon(TODAY - timedelta(days=3)))

    history = forecast(client, account)["history"]

    assert [day["date"] for day in history] == [
        (TODAY - timedelta(days=offset)).isoformat() for offset in range(8, 0, -1)
    ]
    assert [day["count"] for day in history] == [0, 0, 0, 0, 0, 1, 0, 0]


def test_completions_today_are_reported_but_not_used(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 21)
    add_done(migrated_engine, account.id, utc(2026, 11, 30))  # a Monday
    before = forecast(client, account)

    for _ in range(6):  # six completions today, also a Monday
        add_done(migrated_engine, account.id, utc(2026, 12, 7, 9))
    after = forecast(client, account)

    assert after["today"] == {"date": "2026-12-07", "count": 6}
    assert after["predictions"] == before["predictions"]
    assert after["history"] == before["history"]
    assert after["predicted_total"] == before["predicted_total"]


def test_history_is_capped_at_eight_weeks(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 120)
    add_done(migrated_engine, account.id, noon(TODAY - timedelta(days=57)))  # outside
    add_done(migrated_engine, account.id, noon(TODAY - timedelta(days=56)))  # inside

    body = forecast(client, account)

    assert body["history_days"] == body["max_history_days"] == 56
    assert body["history"][0] == {"date": "2026-10-12", "count": 1}
    assert sum(day["count"] for day in body["history"]) == 1


# --- time zones --------------------------------------------------------------


def test_time_zone_decides_what_is_today_and_what_is_history(
    client: TestClient, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 20)
    # 03:30 UTC on 7 Dec: today in UTC, yesterday evening in Toronto.
    add_done(migrated_engine, account.id, utc(2026, 12, 7, 3, 30))

    in_utc = forecast(client, account, tz="UTC")
    in_toronto = forecast(client, account, tz=TORONTO)

    assert in_utc["today"] == {"date": "2026-12-07", "count": 1}
    assert in_utc["history"][-1] == {"date": "2026-12-06", "count": 0}
    assert in_toronto["timezone"] == TORONTO
    assert in_toronto["today"] == {"date": "2026-12-07", "count": 0}
    assert in_toronto["history"][-1] == {"date": "2026-12-06", "count": 1}
    # Used for training in Toronto (a Sunday there), ignored in UTC.
    assert in_toronto["predicted_total"] > in_utc["predicted_total"] == 0


def test_prediction_dates_follow_the_callers_today(
    forecast_settings: Settings, account: Account, migrated_engine: Engine
):
    start_history(migrated_engine, account, 20)

    # 02:00 UTC on 7 Dec is still 6 Dec in Toronto.
    with client_at(forecast_settings, utc(2026, 12, 7, 2, 0)) as early:
        in_utc = forecast(early, account, tz="UTC")
        in_toronto = forecast(early, account, tz=TORONTO)

    assert in_utc["today"]["date"] == "2026-12-07"
    assert in_utc["predictions"][0]["date"] == "2026-12-08"
    assert in_toronto["today"]["date"] == "2026-12-06"
    assert in_toronto["predictions"][0] == {
        "date": "2026-12-07",
        "weekday": "Monday",
        "predicted": 0.0,
    }
    assert in_toronto["history"][-1]["date"] == "2026-12-05"


# --- validation, authentication, isolation -----------------------------------


@pytest.mark.parametrize(
    "params",
    [{"tz": "Not/AZone"}, {"tz": ""}, {"days": 7}, {"horizon": 14}, {"owner_id": "x"}],
)
def test_invalid_forecast_parameters_are_rejected(
    client: TestClient, account: Account, params: dict
):
    response = client.get(FORECAST, params=params, headers=account.headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", next(iter(params))]


def test_authentication_is_required(
    client: TestClient, migrated_engine: Engine, settings: Settings
):
    inactive = make_account(migrated_engine, settings, is_active=False)

    for headers in ({}, {"Authorization": "Bearer not-a-token"}, inactive.headers):
        response = client.get(FORECAST, headers=headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Not authenticated."}
    assert client.get(FORECAST, params={"tz": "Not/AZone"}).status_code == 401


def test_another_users_history_never_influences_a_forecast(
    client: TestClient, account: Account, other: Account, migrated_engine: Engine
):
    # The other user has months of busy history.
    start_history(migrated_engine, other, 100)
    for offset in range(1, 40):
        add_done(migrated_engine, other.id, noon(TODAY - timedelta(days=offset)))
    add_done(migrated_engine, other.id, utc(2026, 12, 7, 9))

    # This user has none: no forecast, no history, nothing today.
    mine = forecast(client, account)
    assert mine["method"] == "insufficient_history"
    assert (mine["history"], mine["today"]["count"]) == ([], 0)

    # With a little history of their own, only their own tasks count.
    start_history(migrated_engine, account, 8)
    mine = forecast(client, account)
    assert mine["method"] == "overall_average"
    assert mine["history_days"] == 8
    assert sum(day["count"] for day in mine["history"]) == 0
    assert mine["predicted_total"] == 0

    theirs = forecast(client, other)
    assert theirs["method"] == "weekday_average"
    assert theirs["history_days"] == 56
    # 39 completions spread over 56 days in which every weekday was seen
    # 8 times: the seven weekday means add up to 39 / 8.
    assert theirs["predicted_total"] == pytest.approx(39 / 8)


def test_pinned_clock_is_what_these_tests_think_it_is():
    assert NOW.date() == TODAY
    assert NOW.strftime("%A") == "Monday"
