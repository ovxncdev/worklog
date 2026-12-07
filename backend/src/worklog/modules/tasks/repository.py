"""Database queries for tasks.

Ownership rule: every query in this module starts from ``owned_tasks`` and
therefore carries ``WHERE tasks.owner_id = :owner_id``. There is no function
here that reads or changes a task without an owner, so a caller cannot reach
another user's row by forgetting a check: the database never returns it.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, case, func, select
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


def add_task(session: Session, task: Task) -> None:
    session.add(task)
    session.flush()


def delete_task(session: Session, task: Task) -> None:
    session.delete(task)
    session.flush()
