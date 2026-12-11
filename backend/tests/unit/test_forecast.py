"""The forecasting method, on in-memory task snapshots."""

from datetime import date, datetime, timedelta

import pytest

from tests.unit.factories import TORONTO, UTC_ZONE, at, done_task, open_task
from worklog.modules.forecasting.forecast import (
    HISTORY_WINDOW_DAYS,
    HORIZON_DAYS,
    MIN_HISTORY_DAYS,
    Forecast,
    ForecastMethod,
    forecast_completions,
)
from worklog.modules.tasks.service import TaskSnapshot

# A Monday. Yesterday (6 Dec) is a Sunday; tomorrow (8 Dec) is a Tuesday.
TODAY = date(2026, 12, 7)


def noon(day: date) -> datetime:
    return at(day.year, day.month, day.day, 12)


def first_task(days_of_history: int) -> TaskSnapshot:
    """An unfinished task created so that history is exactly that many days."""
    return open_task(noon(TODAY - timedelta(days=days_of_history)))


def completed_on(day: date, count: int = 1) -> list[TaskSnapshot]:
    return [done_task(noon(day)) for _ in range(count)]


def run(
    tasks: list[TaskSnapshot], *, today: date = TODAY, timezone=UTC_ZONE
) -> Forecast:
    return forecast_completions(tasks, timezone=timezone, today=today)


# --- shape -------------------------------------------------------------------


def test_predictions_are_the_seven_days_starting_tomorrow():
    forecast = run([first_task(28)])

    dates = [prediction.date for prediction in forecast.predictions]
    assert len(dates) == HORIZON_DAYS == 7
    assert dates[0] == TODAY + timedelta(days=1)
    assert dates[-1] == TODAY + timedelta(days=7)
    assert [d.strftime("%a") for d in dates] == [
        "Tue",
        "Wed",
        "Thu",
        "Fri",
        "Sat",
        "Sun",
        "Mon",
    ]


def test_history_ends_yesterday_and_never_includes_today():
    forecast = run([first_task(28), *completed_on(TODAY, 5)])

    assert forecast.history[-1].date == TODAY - timedelta(days=1)
    assert TODAY not in [day.date for day in forecast.history]
    assert len(forecast.history) == 28


def test_history_includes_days_with_zero_completions():
    forecast = run([first_task(10), *completed_on(TODAY - timedelta(days=3), 2)])

    counts = [day.count for day in forecast.history]
    assert len(counts) == 10
    assert sorted(counts) == [0] * 9 + [2]


# --- weekday average ---------------------------------------------------------


def test_each_day_is_the_mean_for_its_weekday():
    # Four full weeks: 9 Nov (Mon) to 6 Dec (Sun).
    tasks = [first_task(28)]
    mondays = [
        date(2026, 11, 9),
        date(2026, 11, 16),
        date(2026, 11, 23),
        date(2026, 11, 30),
    ]
    for monday, count in zip(mondays, [4, 2, 0, 2], strict=True):
        tasks += completed_on(monday, count)  # Mondays: mean 2.0
    tasks += completed_on(date(2026, 11, 10), 1)  # one Tuesday of four: mean 0.25
    tasks += completed_on(date(2026, 11, 13), 3)  # Fridays: 3, 0, 0, 3 -> 1.5
    tasks += completed_on(date(2026, 12, 4), 3)

    forecast = run(tasks)

    assert forecast.method is ForecastMethod.WEEKDAY_AVERAGE
    by_weekday = {p.date.strftime("%a"): p.predicted for p in forecast.predictions}
    assert by_weekday == pytest.approx(
        {
            "Tue": 0.25,
            "Wed": 0.0,
            "Thu": 0.0,
            "Fri": 1.5,
            "Sat": 0.0,
            "Sun": 0.0,
            "Mon": 2.0,
        }
    )
    assert forecast.predicted_total == pytest.approx(3.75)
    assert forecast.daily_average == pytest.approx(3.75 / 7)


def test_weekday_with_an_extra_observation_divides_by_its_own_count():
    # 15 days of history: 22 Nov (Sun) to 6 Dec (Sun) has three Sundays and
    # two of every other weekday.
    tasks = [first_task(15), *completed_on(date(2026, 11, 22), 3)]
    tasks += completed_on(date(2026, 11, 23), 3)  # a Monday, two observed

    forecast = run(tasks)

    by_weekday = {p.date.strftime("%a"): p.predicted for p in forecast.predictions}
    assert by_weekday["Sun"] == pytest.approx(3 / 3)
    assert by_weekday["Mon"] == pytest.approx(3 / 2)


def test_total_is_the_sum_and_average_is_total_over_seven():
    tasks = [first_task(21)]
    for offset in range(1, 22):
        tasks += completed_on(TODAY - timedelta(days=offset), offset % 3)

    forecast = run(tasks)

    total = sum(prediction.predicted for prediction in forecast.predictions)
    assert forecast.predicted_total == pytest.approx(total)
    assert forecast.daily_average == pytest.approx(total / 7)


def test_enough_history_with_no_completions_predicts_zero_not_nothing():
    forecast = run([first_task(20)])

    assert forecast.method is ForecastMethod.WEEKDAY_AVERAGE
    assert [prediction.predicted for prediction in forecast.predictions] == [0.0] * 7
    assert forecast.predicted_total == 0.0
    assert forecast.daily_average == 0.0


# --- today is excluded -------------------------------------------------------


def test_completions_today_do_not_change_the_forecast():
    base = [first_task(28), *completed_on(date(2026, 11, 30), 2)]

    without_today = run(base)
    with_today = run([*base, *completed_on(TODAY, 9)])

    assert with_today.predictions == without_today.predictions
    assert with_today.history == without_today.history
    assert with_today.predicted_total == without_today.predicted_total


def test_today_is_reported_separately():
    forecast = run([first_task(28), *completed_on(TODAY, 3)])

    assert (forecast.today.date, forecast.today.count) == (TODAY, 3)


def test_todays_completions_enter_the_history_once_the_day_is_over():
    tasks = [first_task(28), *completed_on(TODAY, 4)]

    tomorrow = run(tasks, today=TODAY + timedelta(days=1))

    assert tomorrow.history[-1].date == TODAY
    assert tomorrow.history[-1].count == 4
    assert tomorrow.today.count == 0


# --- fallback and insufficient history ---------------------------------------


@pytest.mark.parametrize("days", [7, 10, 13])
def test_under_two_weeks_uses_the_overall_daily_average(days: int):
    tasks = [first_task(days), *completed_on(TODAY - timedelta(days=1), 3)]
    tasks += completed_on(TODAY - timedelta(days=4), 1)

    forecast = run(tasks)

    assert forecast.method is ForecastMethod.OVERALL_AVERAGE
    assert len(forecast.history) == days
    expected = 4 / days  # zero days are in the denominator
    assert [p.predicted for p in forecast.predictions] == pytest.approx([expected] * 7)
    assert forecast.predicted_total == pytest.approx(expected * 7)
    assert forecast.daily_average == pytest.approx(expected)


def test_fourteen_days_is_the_first_weekday_average():
    assert run([first_task(13)]).method is ForecastMethod.OVERALL_AVERAGE
    assert run([first_task(14)]).method is ForecastMethod.WEEKDAY_AVERAGE


@pytest.mark.parametrize("days", [0, 1, 6])
def test_under_one_week_gives_no_forecast(days: int):
    tasks = [first_task(days)] if days else [open_task(noon(TODAY))]
    tasks += completed_on(TODAY, 2)

    forecast = run(tasks)

    assert forecast.method is ForecastMethod.INSUFFICIENT_HISTORY
    assert len(forecast.history) == days < MIN_HISTORY_DAYS
    assert forecast.predictions == []
    # Explicitly absent, not zero: zero would read as "we expect nothing".
    assert forecast.predicted_total is None
    assert forecast.daily_average is None
    assert forecast.today.count == 2


def test_seven_days_is_the_first_forecast():
    assert run([first_task(6)]).method is ForecastMethod.INSUFFICIENT_HISTORY
    assert run([first_task(7)]).method is ForecastMethod.OVERALL_AVERAGE


def test_no_tasks_at_all():
    forecast = run([])

    assert forecast.method is ForecastMethod.INSUFFICIENT_HISTORY
    assert forecast.history == []
    assert forecast.predictions == []
    assert (forecast.today.date, forecast.today.count) == (TODAY, 0)


# --- history window ----------------------------------------------------------


def test_history_starts_on_the_day_the_first_task_was_created():
    forecast = run([first_task(9)])

    assert forecast.history[0].date == TODAY - timedelta(days=9)
    assert len(forecast.history) == 9


def test_history_is_capped_at_eight_weeks():
    old = TODAY - timedelta(days=200)
    tasks = [open_task(noon(old)), *completed_on(TODAY - timedelta(days=57), 50)]
    tasks += completed_on(TODAY - timedelta(days=56), 7)

    forecast = run(tasks)

    assert len(forecast.history) == HISTORY_WINDOW_DAYS == 56
    assert forecast.history[0].date == TODAY - timedelta(days=56)
    assert forecast.history[0].count == 7
    # The 50 completions one day earlier are outside the window.
    assert sum(day.count for day in forecast.history) == 7


def test_days_before_the_first_task_are_not_counted_as_zero_days():
    # With 7 days of use and 7 completions the daily mean is 1.0. Padding
    # history back to 56 days would wrongly give 0.125.
    tasks = [first_task(7)]
    for offset in range(1, 8):
        tasks += completed_on(TODAY - timedelta(days=offset), 1)

    assert run(tasks).daily_average == pytest.approx(1.0)


# --- time zones --------------------------------------------------------------


def test_what_counts_as_today_depends_on_the_zone():
    # 03:30 UTC on 7 Dec: "today" in UTC, but still yesterday (a complete
    # day, so training data) in Toronto.
    late_evening = at(2026, 12, 7, 3, 30)
    tasks = [open_task(at(2026, 11, 1)), done_task(late_evening)]

    in_utc = run(tasks, timezone=UTC_ZONE)
    in_toronto = run(tasks, timezone=TORONTO)

    assert in_utc.today.count == 1
    assert in_utc.history[-1].count == 0
    assert in_toronto.today.count == 0
    assert in_toronto.history[-1].date == date(2026, 12, 6)
    assert in_toronto.history[-1].count == 1


def test_local_midnight_separates_training_data_from_today():
    tasks = [
        open_task(at(2026, 11, 1)),
        done_task(datetime(2026, 12, 6, 23, 59, tzinfo=TORONTO)),
        done_task(datetime(2026, 12, 7, 0, 0, tzinfo=TORONTO)),
    ]

    forecast = run(tasks, timezone=TORONTO)

    assert forecast.history[-1].count == 1
    assert forecast.today.count == 1


def test_weekday_is_the_local_weekday():
    # 02:00 UTC on Tuesday 1 Dec is Monday evening in Toronto.
    tasks = [open_task(at(2026, 11, 1)), done_task(at(2026, 12, 1, 2, 0))]
    tasks += [done_task(at(2026, 11, 24, 2, 0))]

    in_toronto = {
        p.date.strftime("%a"): p.predicted
        for p in run(tasks, timezone=TORONTO).predictions
    }
    in_utc = {
        p.date.strftime("%a"): p.predicted
        for p in run(tasks, timezone=UTC_ZONE).predictions
    }

    assert in_toronto["Mon"] > 0
    assert in_toronto["Tue"] == 0
    assert in_utc["Tue"] > 0
    assert in_utc["Mon"] == 0


def test_history_across_a_clock_change_has_one_entry_per_calendar_day():
    # Toronto's clocks go back on 1 November 2026 (a 25-hour day).
    today = date(2026, 11, 10)
    tasks = [open_task(datetime(2026, 10, 20, 12, tzinfo=TORONTO))]
    tasks.append(done_task(datetime(2026, 11, 1, 23, 30, tzinfo=TORONTO)))

    forecast = run(tasks, today=today, timezone=TORONTO)

    dates = [day.date for day in forecast.history]
    assert len(dates) == len(set(dates)) == 21
    assert dates[0] == date(2026, 10, 20)
    assert dates[-1] == date(2026, 11, 9)
    assert {d.date: d.count for d in forecast.history}[date(2026, 11, 1)] == 1


# --- no invented certainty ---------------------------------------------------


def test_forecast_carries_no_confidence_or_accuracy_fields():
    fields = set(Forecast.__dataclass_fields__)

    assert fields == {
        "method",
        "history",
        "today",
        "predictions",
        "predicted_total",
        "daily_average",
    }
