"""Statistics and analytics calculations. Pure functions.

No HTTP, no database and no clock: task snapshots, a time zone and "today"
go in, plain results come out. The same rules as the approved frontend's
``taskStats.ts``, so the pages show the same numbers once they switch from
sample data to the API.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from worklog.core.dates import count_by_local_date, date_range, local_date
from worklog.modules.tasks.models import TaskPriority, TaskStatus
from worklog.modules.tasks.service import TaskSnapshot

# --- statistics --------------------------------------------------------------


@dataclass(frozen=True)
class Summary:
    total: int
    completed: int
    # Every task that is not done: "todo" plus "in-progress".
    pending: int
    # Mean time from creation to completion, in seconds; None when no task
    # has been completed (an average of nothing is not zero).
    average_completion_seconds: float | None
    status_counts: dict[TaskStatus, int]


def count_by_status(tasks: list[TaskSnapshot]) -> dict[TaskStatus, int]:
    """Counts for every status, in workflow order, zeros included."""
    return {
        status: sum(1 for task in tasks if task.status is status)
        for status in TaskStatus
    }


def summarize(tasks: list[TaskSnapshot]) -> Summary:
    durations = [
        (task.completed_at - task.created_at).total_seconds()
        for task in tasks
        if task.status is TaskStatus.DONE and task.completed_at is not None
    ]
    completed = len(durations)
    return Summary(
        total=len(tasks),
        completed=completed,
        pending=len(tasks) - completed,
        average_completion_seconds=sum(durations) / completed if completed else None,
        status_counts=count_by_status(tasks),
    )


# --- analytics ---------------------------------------------------------------


@dataclass(frozen=True)
class DailyCount:
    date: date
    count: int


@dataclass(frozen=True)
class PriorityShare:
    priority: TaskPriority
    count: int
    # Share of the counted tasks, 0 to 100; 0 when there are none.
    percent: float


@dataclass(frozen=True)
class Analytics:
    start_date: date
    end_date: date
    completions: list[DailyCount]
    completed_count: int
    created_count: int
    status_counts: dict[TaskStatus, int]
    priority_shares: list[PriorityShare]


def completions_by_day(
    tasks: list[TaskSnapshot], timezone: ZoneInfo, first: date, last: date
) -> list[DailyCount]:
    """Tasks completed on each local date from ``first`` to ``last``.

    One entry per date, oldest first. Dates with no completions are present
    with a count of zero.
    """
    counts = count_by_local_date(
        (
            task.completed_at
            for task in tasks
            if task.status is TaskStatus.DONE and task.completed_at is not None
        ),
        timezone,
    )
    return [DailyCount(day, counts.get(day, 0)) for day in date_range(first, last)]


def analyze(
    tasks: list[TaskSnapshot], *, days: int, timezone: ZoneInfo, today: date
) -> Analytics:
    """Figures for the last ``days`` local calendar days, ending today.

    "Last N days" is today plus the N - 1 days before it, as whole calendar
    days in ``timezone``.

    - Completions are counted by completion date.
    - The status and priority breakdowns cover tasks *created* in the
      window, counted by their current status and priority.
    """
    start = today - timedelta(days=days - 1)

    completions = completions_by_day(tasks, timezone, start, today)
    created = [
        task
        for task in tasks
        if start <= local_date(task.created_at, timezone) <= today
    ]

    # Highest priority first, as the approved Analytics page lists them.
    shares = [
        PriorityShare(
            priority=priority,
            count=(count := sum(1 for task in created if task.priority is priority)),
            percent=count / len(created) * 100 if created else 0.0,
        )
        for priority in reversed(TaskPriority)
    ]

    return Analytics(
        start_date=start,
        end_date=today,
        completions=completions,
        completed_count=sum(day.count for day in completions),
        created_count=len(created),
        status_counts=count_by_status(created),
        priority_shares=shares,
    )
