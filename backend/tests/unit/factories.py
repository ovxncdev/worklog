"""Builders for task snapshots used by the calculation tests."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from worklog.modules.tasks.models import TaskPriority, TaskStatus
from worklog.modules.tasks.service import TaskSnapshot

TORONTO = ZoneInfo("America/Toronto")
UTC_ZONE = ZoneInfo("UTC")


def at(
    year: int, month: int, day: int, hour: int = 12, minute: int = 0, tz=UTC
) -> datetime:
    """An aware instant, given as wall-clock time in ``tz`` (UTC by default)."""
    return datetime(year, month, day, hour, minute, tzinfo=tz)


def open_task(
    created: datetime,
    *,
    status: TaskStatus = TaskStatus.TODO,
    priority: TaskPriority = TaskPriority.MEDIUM,
) -> TaskSnapshot:
    return TaskSnapshot(status, priority, created, None)


def done_task(
    completed: datetime,
    *,
    created: datetime | None = None,
    priority: TaskPriority = TaskPriority.MEDIUM,
) -> TaskSnapshot:
    """A completed task; created one hour before completion unless given."""
    return TaskSnapshot(
        TaskStatus.DONE, priority, created or completed - timedelta(hours=1), completed
    )
