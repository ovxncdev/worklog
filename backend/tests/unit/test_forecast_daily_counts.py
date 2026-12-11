"""The forecast split into "count the days" and "apply the method".

M5 lets PostgreSQL do the counting. These tests pin down the pieces that
make that safe: the training window, and that the method gives the same
answer whichever way the counts were obtained.
"""

from datetime import date, timedelta

import pytest

from tests.unit.factories import TORONTO, at, done_task, open_task
from worklog.modules.analytics.calculations import DailyCount, completions_by_day
from worklog.modules.forecasting.forecast import (
    HISTORY_WINDOW_DAYS,
    ForecastMethod,
    forecast_completions,
    forecast_from_daily_counts,
    training_window,
)

TODAY = date(2026, 12, 7)
YESTERDAY = TODAY - timedelta(days=1)


def test_window_is_eight_weeks_ending_yesterday_for_a_long_standing_user():
    first, last = training_window(date(2025, 1, 1), TODAY)

    assert last == YESTERDAY
    assert first == TODAY - timedelta(days=HISTORY_WINDOW_DAYS)
    assert (last - first).days + 1 == HISTORY_WINDOW_DAYS


def test_window_starts_on_the_first_task_day_for_a_new_user():
    assert training_window(date(2026, 12, 1), TODAY) == (date(2026, 12, 1), YESTERDAY)


@pytest.mark.parametrize("first_task_day", [None, TODAY, TODAY + timedelta(days=3)])
def test_window_is_empty_without_a_complete_day_of_history(first_task_day):
    first, last = training_window(first_task_day, TODAY)

    assert first > last


def test_insufficient_history_is_reported_from_counts():
    history = [DailyCount(TODAY - timedelta(days=offset), 3) for offset in (3, 2, 1)]

    forecast = forecast_from_daily_counts(history, DailyCount(TODAY, 1), today=TODAY)

    assert forecast.method is ForecastMethod.INSUFFICIENT_HISTORY
    assert forecast.history == history
    assert forecast.today == DailyCount(TODAY, 1)
    assert forecast.predictions == []
    assert forecast.predicted_total is None


def test_today_is_reported_but_never_used():
    history = [
        DailyCount(TODAY - timedelta(days=offset), 2) for offset in range(28, 0, -1)
    ]

    quiet = forecast_from_daily_counts(history, DailyCount(TODAY, 0), today=TODAY)
    busy = forecast_from_daily_counts(history, DailyCount(TODAY, 500), today=TODAY)

    assert quiet.predictions == busy.predictions
    assert busy.today.count == 500


@pytest.mark.parametrize("days_of_history", [0, 1, 6, 7, 13, 14, 30, 56, 200])
def test_counting_first_gives_the_same_forecast_as_the_original_entry_point(
    days_of_history: int,
):
    # A user whose first task was created ``days_of_history`` days ago, with
    # an irregular but fixed completion pattern, plus open tasks and one
    # completion today.
    first_day = TODAY - timedelta(days=days_of_history)
    tasks = [
        open_task(at(first_day.year, first_day.month, first_day.day, 9, tz=TORONTO))
    ]
    for offset in range(days_of_history, -1, -1):
        day = TODAY - timedelta(days=offset)
        for number in range((offset * 7 + day.weekday() * 3) % 5):
            completed = at(day.year, day.month, day.day, 10 + number, tz=TORONTO)
            tasks.append(done_task(completed))

    original = forecast_completions(tasks, timezone=TORONTO, today=TODAY)

    first, last = training_window(first_day, TODAY)
    history = completions_by_day(tasks, TORONTO, first, last)
    today_count = completions_by_day(tasks, TORONTO, TODAY, TODAY)[0]
    from_counts = forecast_from_daily_counts(history, today_count, today=TODAY)

    assert from_counts == original
