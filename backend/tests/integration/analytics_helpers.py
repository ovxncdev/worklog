"""Helpers for the statistics, analytics and forecast API tests."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from tests.integration.auth_helpers import CLIENT_IP
from worklog.core.clock import get_now
from worklog.core.config import Settings
from worklog.main import create_app
from worklog.models import Task
from worklog.modules.tasks.models import TaskPriority, TaskStatus

STATS = "/api/stats"
ANALYTICS = "/api/analytics"
FORECAST = "/api/forecast"

# The pinned "now" for these tests: Monday 7 December 2026, 15:00 UTC,
# which is 10:00 the same day in Toronto.
NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


@contextmanager
def client_at(settings: Settings, now: datetime = NOW) -> Iterator[TestClient]:
    """An API client for an application whose clock is fixed at ``now``."""
    app = create_app(settings)
    app.dependency_overrides[get_now] = lambda: now
    with TestClient(app, client=(CLIENT_IP, 50000)) as client:
        yield client


def utc(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def add_task(
    engine: Engine,
    owner_id: uuid.UUID,
    *,
    created: datetime,
    completed: datetime | None = None,
    status: TaskStatus | None = None,
    priority: TaskPriority = TaskPriority.MEDIUM,
) -> None:
    """Insert a task with exact timestamps, which the API never allows.

    Passing ``completed`` makes the task done. The row still has to satisfy
    every database constraint.
    """
    if status is None:
        status = TaskStatus.DONE if completed else TaskStatus.TODO
    with Session(engine) as session:
        session.add(
            Task(
                owner_id=owner_id,
                title="Task",
                status=status,
                priority=priority,
                created_at=created,
                updated_at=completed or created,
                completed_at=completed,
            )
        )
        session.commit()


def add_done(
    engine: Engine, owner_id: uuid.UUID, completed: datetime, **kwargs
) -> None:
    """A task completed at ``completed``, created an hour earlier by default."""
    kwargs.setdefault("created", completed - timedelta(hours=1))
    add_task(engine, owner_id, completed=completed, **kwargs)
