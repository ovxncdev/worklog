"""Database queries for tasks.

Ownership rule: every query in this module starts from ``owned_tasks`` and
therefore carries ``WHERE tasks.owner_id = :owner_id``. There is no function
here that reads or changes a task without an owner, so a caller cannot reach
another user's row by forgetting a check: the database never returns it.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, DateTime, Select, bindparam, case, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from worklog.modules.tasks.models import Task, TaskPriority, TaskStatus
from worklog.modules.tasks.schemas import SortOrder, TaskSortField


@dataclass(frozen=True)
class TaskQuery:
    search: str | None
    status: TaskStatus | None
    priority: TaskPriority | None
    sort: TaskSortField
    order: SortOrder
    offset: int
    limit: int


def owned_tasks(owner_id: uuid.UUID) -> Select[tuple[Task]]:
    """The base of every task query: only this owner's rows."""
    return select(Task).where(Task.owner_id == owner_id)


def _escape_like(text: str) -> str:
    """Make ``%``, ``_`` and ``\\`` match themselves in a LIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _rank(column: ColumnElement, members: type[TaskStatus] | type[TaskPriority]):
    """Order by position in the enum (workflow order), not alphabetically."""
    return case(
        {member.value: position for position, member in enumerate(members)},
        value=column,
    )


def _ordering(sort: TaskSortField, order: SortOrder) -> list[ColumnElement]:
    primary: ColumnElement
    match sort:
        case TaskSortField.STATUS:
            primary = _rank(Task.status, TaskStatus)
        case TaskSortField.PRIORITY:
            primary = _rank(Task.priority, TaskPriority)
        case TaskSortField.TITLE:
            primary = func.lower(Task.title)
        case _:
            primary = getattr(Task, sort.value)

    directed = primary.asc() if order is SortOrder.ASC else primary.desc()
    if sort is TaskSortField.COMPLETED_AT:
        # Unfinished tasks have no completion date; keep them at the end
        # whichever direction is requested.
        directed = directed.nulls_last()

    # Tie-breakers make the order total, so it is the same on every request
    # and pages never repeat or skip a task. `id` is unique, which settles
    # any remaining tie.
    return [directed, Task.created_at.desc(), Task.id.asc()]


def _filtered(owner_id: uuid.UUID, query: TaskQuery) -> Select[tuple[Task]]:
    statement = owned_tasks(owner_id)
    if query.search:
        pattern = f"%{_escape_like(query.search)}%"
        statement = statement.where(Task.title.ilike(pattern, escape="\\"))
    if query.status is not None:
        statement = statement.where(Task.status == query.status)
    if query.priority is not None:
        statement = statement.where(Task.priority == query.priority)
    return statement


def list_tasks(
    session: Session, owner_id: uuid.UUID, query: TaskQuery
) -> tuple[list[Task], int]:
    """One page of the owner's matching tasks, and how many match in total."""
    filtered = _filtered(owner_id, query)

    total = session.scalar(select(func.count()).select_from(filtered.subquery()))
    page = session.scalars(
        filtered.order_by(*_ordering(query.sort, query.order))
        .offset(query.offset)
        .limit(query.limit)
    ).all()
    return list(page), int(total or 0)


def get_task(
    session: Session, owner_id: uuid.UUID, task_id: uuid.UUID, *, lock: bool = False
) -> Task | None:
    """The owner's task with this id, or None.

    ``lock=True`` takes a row lock (SELECT ... FOR UPDATE) held until the
    transaction ends, so two simultaneous updates of one task are applied
    one after the other instead of overwriting each other.
    """
    statement = owned_tasks(owner_id).where(Task.id == task_id)
    if lock:
        statement = statement.with_for_update()
    return session.scalar(statement)


def list_task_facts(
    session: Session, owner_id: uuid.UUID
) -> list[tuple[TaskStatus, TaskPriority, datetime, datetime | None]]:
    """(status, priority, created_at, completed_at) for every task of the owner.

    Only the four columns the statistics need, but every row: see
    ``service.get_task_snapshots`` for why this is not aggregated in SQL yet.
    """
    statement = select(
        Task.status, Task.priority, Task.created_at, Task.completed_at
    ).where(Task.owner_id == owner_id)
    return [tuple(row) for row in session.execute(statement)]


def first_created_at(session: Session, owner_id: uuid.UUID) -> datetime | None:
    """When the owner's earliest task was created; None if they have none.

    Answered from the (owner_id, created_at) index without reading rows.
    """
    return session.scalar(
        select(func.min(Task.created_at)).where(Task.owner_id == owner_id)
    )


def count_completions_between(
    session: Session, owner_id: uuid.UUID, boundaries: Sequence[datetime]
) -> list[int]:
    """How many of the owner's tasks were completed in each interval.

    ``boundaries`` are ascending instants. Interval ``i`` runs from
    ``boundaries[i]`` up to, not including, ``boundaries[i + 1]``, and the
    result has one count per interval, zeros included.

    PostgreSQL does the counting: ``width_bucket`` places each completion
    time in its interval and the rows are grouped by that number, so only
    one small row per non-empty interval travels to the application. The
    range condition on ``completed_at`` lets the (owner_id, completed_at)
    index find exactly the rows needed, without touching the user's older
    tasks.

    The caller decides where the intervals start and end. Time zones are
    therefore applied in one place (``worklog.core.dates``) for both the
    SQL and the Python aggregation, and PostgreSQL's own time zone data is
    never consulted.
    """
    intervals = len(boundaries) - 1
    if intervals < 1:
        return []
    counts = [0] * intervals
    statement = completion_counts_statement(owner_id, boundaries)
    for number, count in session.execute(statement):
        # width_bucket numbers intervals from 1.
        counts[number - 1] = count
    return counts


def completion_counts_statement(
    owner_id: uuid.UUID, boundaries: Sequence[datetime]
) -> Select[tuple[int, int]]:
    """(interval number, completions) for each non-empty interval.

    Separate from ``count_completions_between`` so the benchmark can ask
    PostgreSQL to EXPLAIN exactly the statement the application runs.
    """
    thresholds = bindparam(
        "thresholds", list(boundaries), type_=ARRAY(DateTime(timezone=True))
    )
    bucket = func.width_bucket(Task.completed_at, thresholds)
    return (
        select(bucket, func.count())
        .where(
            Task.owner_id == owner_id,
            Task.completed_at >= boundaries[0],
            Task.completed_at < boundaries[-1],
        )
        .group_by(bucket)
    )


def add_task(session: Session, task: Task) -> None:
    session.add(task)
    session.flush()


def delete_task(session: Session, task: Task) -> None:
    session.delete(task)
    session.flush()
