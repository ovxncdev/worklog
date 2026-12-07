"""HTTP layer for tasks: translate requests and errors, nothing else."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from worklog.api.errors import UNAUTHORIZED, VALIDATION_ERROR, not_found
from worklog.modules.auth.dependencies import CurrentUser, DatabaseSession
from worklog.modules.tasks import service
from worklog.modules.tasks.schemas import (
    TaskCreate,
    TaskListParams,
    TaskListResponse,
    TaskResponse,
    TaskUpdate,
)

TASK_NOT_FOUND = "Task not found."

router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
    # Every task route requires a valid token and validates its input.
    responses={**UNAUTHORIZED, **VALIDATION_ERROR},
)

_NOT_FOUND = not_found(
    "No task with this id belongs to the signed-in user. Returned both when "
    "the task does not exist and when it belongs to someone else."
)


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=TASK_NOT_FOUND)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a task",
    response_description="The created task. `Location` points to it.",
)
def create_task(
    body: TaskCreate, user: CurrentUser, session: DatabaseSession, response: Response
) -> TaskResponse:
    """Create a task owned by the signed-in user.

    The owner is always the authenticated user. `id`, `owner_id`,
    `created_at`, `updated_at` and `completed_at` are managed by the server;
    sending any of them, or any other unknown field, is a `422`.
    """
    task = service.create_task(session, user.id, body)
    response.headers["Location"] = f"/api/tasks/{task.id}"
    return TaskResponse.model_validate(task)


@router.get("", summary="List, search, filter and sort your tasks")
def list_tasks(
    params: Annotated[TaskListParams, Query()],
    user: CurrentUser,
    session: DatabaseSession,
) -> TaskListResponse:
    """One page of the signed-in user's tasks.

    Default order is newest first. Ordering is deterministic: ties are
    broken by creation time and then by id, so paging never repeats or
    skips a task. A page past the end returns an empty `items` list.
    """
    page = service.list_tasks(session, user.id, params)
    return TaskListResponse(
        items=[TaskResponse.model_validate(task) for task in page.items],
        total=page.total,
        page=page.page,
        page_size=page.page_size,
        pages=page.pages,
    )


@router.get("/{task_id}", summary="Get one task", responses=_NOT_FOUND)
def get_task(
    task_id: uuid.UUID, user: CurrentUser, session: DatabaseSession
) -> TaskResponse:
    try:
        task = service.get_task(session, user.id, task_id)
    except service.TaskNotFoundError:
        raise _not_found() from None
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", summary="Update a task", responses=_NOT_FOUND)
def update_task(
    task_id: uuid.UUID,
    body: TaskUpdate,
    user: CurrentUser,
    session: DatabaseSession,
) -> TaskResponse:
    """Change some fields of a task. Send only the fields to change.

    `completed_at` follows `status` and cannot be set directly: it is set
    when a task becomes `done`, kept while it stays `done`, and cleared
    when it is reopened. Ownership and timestamps cannot be changed;
    sending those fields is a `422`.
    """
    try:
        task = service.update_task(session, user.id, task_id, body)
    except service.TaskNotFoundError:
        raise _not_found() from None
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task",
    responses=_NOT_FOUND,
)
def delete_task(
    task_id: uuid.UUID, user: CurrentUser, session: DatabaseSession
) -> None:
    try:
        service.delete_task(session, user.id, task_id)
    except service.TaskNotFoundError:
        raise _not_found() from None
