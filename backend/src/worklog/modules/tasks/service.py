"""Task business rules. Knows nothing about HTTP.

Every function takes the id of the authenticated user and passes it to the
repository, which puts it in the WHERE clause. Ownership never comes from
the request body.
"""

import math
import uuid
from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from worklog.modules.tasks import repository
from worklog.modules.tasks.models import Task, TaskStatus
from worklog.modules.tasks.repository import TaskQuery
from worklog.modules.tasks.schemas import TaskCreate, TaskListParams, TaskUpdate


class TaskNotFoundError(Exception):
    """No such task for this user. Deliberately also covers "not yours"."""


@dataclass(frozen=True)
class TaskPage:
    items: list[Task]
    total: int
    page: int
    page_size: int

    @property
    def pages(self) -> int:
        return math.ceil(self.total / self.page_size)


def create_task(session: Session, owner_id: uuid.UUID, data: TaskCreate) -> Task:
    task = Task(
        owner_id=owner_id,
        title=data.title,
        description=data.description,
        status=data.status,
        priority=data.priority,
        # The database clock, like created_at, so the two are consistent.
        completed_at=func.now() if data.status is TaskStatus.DONE else None,
    )
    repository.add_task(session, task)
    session.commit()
    session.refresh(task)
    return task


def list_tasks(
    session: Session, owner_id: uuid.UUID, params: TaskListParams
) -> TaskPage:
    items, total = repository.list_tasks(
        session,
        owner_id,
        TaskQuery(
            search=params.search,
            status=params.status,
            priority=params.priority,
            sort=params.sort,
            order=params.order,
            offset=(params.page - 1) * params.page_size,
            limit=params.page_size,
        ),
    )
    return TaskPage(
        items=items, total=total, page=params.page, page_size=params.page_size
    )


def get_task(session: Session, owner_id: uuid.UUID, task_id: uuid.UUID) -> Task:
    task = repository.get_task(session, owner_id, task_id)
    if task is None:
        raise TaskNotFoundError
    return task


def update_task(
    session: Session, owner_id: uuid.UUID, task_id: uuid.UUID, data: TaskUpdate
) -> Task:
    # Locked for the rest of the transaction: the completion rule below
    # depends on the status read here still being the stored one at commit.
    task = repository.get_task(session, owner_id, task_id, lock=True)
    if task is None:
        raise TaskNotFoundError

    changes = data.model_dump(exclude_unset=True)

    # completed_at is never taken from the client. It follows the status:
    #   becomes done      -> set to now
    #   stays done        -> keep the original completion time
    #   stops being done  -> clear
    new_status = changes.get("status", task.status)
    was_done = task.status is TaskStatus.DONE
    is_done = new_status is TaskStatus.DONE
    if is_done and not was_done:
        task.completed_at = func.now()
    elif was_done and not is_done:
        task.completed_at = None

    for field, value in changes.items():
        setattr(task, field, value)

    session.commit()
    session.refresh(task)
    return task


def delete_task(session: Session, owner_id: uuid.UUID, task_id: uuid.UUID) -> None:
    task = repository.get_task(session, owner_id, task_id, lock=True)
    if task is None:
        raise TaskNotFoundError
    repository.delete_task(session, task)
    session.commit()
