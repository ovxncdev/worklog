"""Statistics and analytics rules, on in-memory task snapshots."""

from datetime import date, datetime, timedelta

import pytest

from tests.unit.factories import TORONTO, UTC_ZONE, at, done_task, open_task
from worklog.modules.analytics.calculations import analyze, summarize
from worklog.modules.tasks.models import TaskPriority, TaskStatus

TODAY = date(2026, 12, 7)

# --- statistics --------------------------------------------------------------


def test_summary_of_no_tasks():
    summary = summarize([])

    assert (summary.total, summary.completed, summary.pending) == (0, 0, 0)
    assert summary.average_completion_seconds is None
    assert summary.status_counts == {
        TaskStatus.TODO: 0,
        TaskStatus.IN_PROGRESS: 0,
        TaskStatus.DONE: 0,
    }


def test_summary_counts():
    created = at(2026, 12, 1)
    tasks = [
        open_task(created),
        open_task(created),
        open_task(created, status=TaskStatus.IN_PROGRESS),
        done_task(at(2026, 12, 2)),
        done_task(at(2026, 12, 3)),
    ]

    summary = summarize(tasks)

    assert summary.total == 5
    assert summary.completed == 2
    assert summary.pending == 3  # todo and in-progress together
    assert summary.completed + summary.pending == summary.total
    assert list(summary.status_counts.items()) == [
        (TaskStatus.TODO, 2),
        (TaskStatus.IN_PROGRESS, 1),
        (TaskStatus.DONE, 2),
    ]


def test_average_completion_time_is_the_mean_of_completed_tasks_only():
    created = at(2026, 12, 1, 9)
    tasks = [
        done_task(created + timedelta(hours=1), created=created),
        done_task(created + timedelta(hours=3), created=created),
        done_task(created + timedelta(days=2), created=created),
        open_task(at(2020, 1, 1)),  # very old but unfinished: must not count
    ]

    average = summarize(tasks).average_completion_seconds

    assert average == pytest.approx((1 * 3600 + 3 * 3600 + 48 * 3600) / 3)


def test_average_is_none_not_zero_when_nothing_is_completed():
    assert summarize([open_task(at(2026, 12, 1))]).average_completion_seconds is None


def test_average_of_an_instantly_completed_task_is_zero_seconds():
    moment = at(2026, 12, 1)

    assert (
        summarize([done_task(moment, created=moment)]).average_completion_seconds == 0
    )


def test_average_does_not_depend_on_the_offset_timestamps_are_written_in():
    created_utc = at(2026, 12, 1, 14)
    completed_local = datetime(2026, 12, 1, 11, 30, tzinfo=TORONTO)  # 16:30 UTC

    average = summarize([done_task(completed_local, created=created_utc)])

    assert average.average_completion_seconds == 2.5 * 3600


# --- analytics: the window ---------------------------------------------------


@pytest.mark.parametrize("days", [7, 30, 90])
def test_window_is_exactly_n_consecutive_days_ending_today(days: int):
    result = analyze([], days=days, timezone=UTC_ZONE, today=TODAY)

    dates = [day.date for day in result.completions]
    assert len(dates) == days
    assert dates[-1] == result.end_date == TODAY
    assert dates[0] == result.start_date == TODAY - timedelta(days=days - 1)
    assert all(
        b - a == timedelta(days=1) for a, b in zip(dates, dates[1:], strict=False)
    )


def test_empty_dataset_gives_zeros_everywhere():
    result = analyze([], days=7, timezone=TORONTO, today=TODAY)

    assert [day.count for day in result.completions] == [0] * 7
    assert (result.completed_count, result.created_count) == (0, 0)
    assert set(result.status_counts.values()) == {0}
    assert [(s.count, s.percent) for s in result.priority_shares] == [(0, 0.0)] * 3


def test_completions_are_counted_on_their_completion_date():
    tasks = [
        done_task(at(2026, 12, 7, 10)),
        done_task(at(2026, 12, 5, 9)),
        done_task(at(2026, 12, 5, 18)),
        open_task(at(2026, 12, 6)),
    ]

    result = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)

    counts = {day.date.day: day.count for day in result.completions}
    assert counts == {1: 0, 2: 0, 3: 0, 4: 0, 5: 2, 6: 0, 7: 1}
    assert result.completed_count == 3


def test_window_edges_first_day_included_day_before_excluded():
    first_day = TODAY - timedelta(days=6)  # 1 December for a 7-day window
    tasks = [
        done_task(at(first_day.year, first_day.month, first_day.day, 0, 0)),
        done_task(at(2026, 11, 30, 23, 59)),  # one minute before the window
        done_task(at(2026, 12, 7, 23, 59)),  # last minute of today
        done_task(at(2026, 12, 8, 0, 0)),  # tomorrow (clock skew): excluded
    ]

    result = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)

    assert result.completions[0].count == 1
    assert result.completions[-1].count == 1
    assert result.completed_count == 2


def test_a_task_completed_before_the_30_day_window_appears_only_in_90_days():
    tasks = [done_task(at(2026, 10, 1)), done_task(at(2026, 12, 6))]

    def completed(days: int) -> int:
        return analyze(tasks, days=days, timezone=UTC_ZONE, today=TODAY).completed_count

    assert (completed(7), completed(30), completed(90)) == (1, 1, 2)


def test_30_day_window_boundary_is_exact():
    # 30 days ending 7 Dec starts on 8 Nov.
    tasks = [done_task(at(2026, 11, 8, 0, 0)), done_task(at(2026, 11, 7, 23, 59))]

    result = analyze(tasks, days=30, timezone=UTC_ZONE, today=TODAY)

    assert result.start_date == date(2026, 11, 8)
    assert result.completed_count == 1
    assert result.completions[0].count == 1


# --- analytics: time zones ---------------------------------------------------


def test_the_same_data_lands_on_different_days_in_different_zones():
    # 03:30 UTC on 7 Dec is 22:30 on 6 Dec in Toronto.
    tasks = [done_task(at(2026, 12, 7, 3, 30))]

    in_utc = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)
    in_toronto = analyze(tasks, days=7, timezone=TORONTO, today=TODAY)

    assert {d.date.day: d.count for d in in_utc.completions}[7] == 1
    assert {d.date.day: d.count for d in in_toronto.completions}[6] == 1
    assert {d.date.day: d.count for d in in_toronto.completions}[7] == 0


def test_window_membership_is_decided_in_the_callers_zone():
    # 02:00 UTC on 1 Dec is still 30 Nov in Toronto: outside a 7-day window
    # ending 7 Dec there, inside it in UTC.
    tasks = [done_task(at(2026, 12, 1, 2, 0)), open_task(at(2026, 12, 1, 2, 0))]

    in_utc = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)
    in_toronto = analyze(tasks, days=7, timezone=TORONTO, today=TODAY)

    assert (in_utc.completed_count, in_toronto.completed_count) == (1, 0)
    # Both tasks were created at or just before that instant.
    assert (in_utc.created_count, in_toronto.created_count) == (2, 0)


@pytest.mark.parametrize(
    ("today", "short_or_long_day"),
    [(date(2026, 3, 10), date(2026, 3, 8)), (date(2026, 11, 3), date(2026, 11, 1))],
)
def test_clock_change_days_are_ordinary_days(today: date, short_or_long_day: date):
    # Toronto's 23-hour day (8 March 2026) and 25-hour day (1 November 2026).
    late = datetime.combine(short_or_long_day, datetime.min.time(), TORONTO).replace(
        hour=23, minute=30
    )
    early = datetime.combine(short_or_long_day, datetime.min.time(), TORONTO).replace(
        minute=15
    )

    result = analyze(
        [done_task(late), done_task(early)], days=7, timezone=TORONTO, today=today
    )

    dates = [day.date for day in result.completions]
    assert len(dates) == len(set(dates)) == 7
    assert {d.date: d.count for d in result.completions}[short_or_long_day] == 2
    assert result.completed_count == 2


# --- analytics: distributions ------------------------------------------------


def test_distributions_cover_tasks_created_in_the_window_by_current_state():
    inside = at(2026, 12, 3)
    outside = at(2026, 11, 1)
    tasks = [
        open_task(inside, priority=TaskPriority.HIGH),
        open_task(inside, status=TaskStatus.IN_PROGRESS, priority=TaskPriority.HIGH),
        done_task(at(2026, 12, 4), created=inside, priority=TaskPriority.LOW),
        open_task(inside, priority=TaskPriority.MEDIUM),
        # Created before the window, completed inside it: counts as a
        # completion, but is not part of the distributions.
        done_task(at(2026, 12, 5), created=outside, priority=TaskPriority.HIGH),
        open_task(outside, priority=TaskPriority.LOW),
    ]

    result = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)

    assert result.created_count == 4
    assert result.completed_count == 2
    assert list(result.status_counts.items()) == [
        (TaskStatus.TODO, 2),
        (TaskStatus.IN_PROGRESS, 1),
        (TaskStatus.DONE, 1),
    ]
    assert [(s.priority, s.count, s.percent) for s in result.priority_shares] == [
        (TaskPriority.HIGH, 2, 50.0),
        (TaskPriority.MEDIUM, 1, 25.0),
        (TaskPriority.LOW, 1, 25.0),
    ]


def test_priority_percentages_sum_to_100_when_there_are_tasks():
    created = at(2026, 12, 6)
    tasks = [open_task(created, priority=p) for p in list(TaskPriority) * 2]
    tasks.append(open_task(created, priority=TaskPriority.HIGH))

    result = analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY)

    assert sum(share.percent for share in result.priority_shares) == pytest.approx(100)
    assert sum(share.count for share in result.priority_shares) == result.created_count


def test_created_today_is_included_and_created_tomorrow_is_not():
    tasks = [open_task(at(2026, 12, 7, 23, 59)), open_task(at(2026, 12, 8, 0, 0))]

    assert analyze(tasks, days=7, timezone=UTC_ZONE, today=TODAY).created_count == 1
