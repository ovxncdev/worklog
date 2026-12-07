"""Request and response bodies for the tasks API."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from worklog.modules.tasks.models import TITLE_MAX_LENGTH, TaskPriority, TaskStatus

DESCRIPTION_MAX_LENGTH = 10_000
SEARCH_MAX_LENGTH = 200

DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
MAX_PAGE = 10_000


def _no_null_characters(value: str) -> str:
    # PostgreSQL text cannot store U+0000; reject it here as a validation
    # error rather than letting the database raise.
    if "\x00" in value:
        raise ValueError("must not contain null characters")
    return value


def _blank_to_none(value: str | None) -> str | None:
    """An empty or whitespace-only description means "no description"."""
    if value is None or value.strip() == "":
        return None
    return value


Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX_LENGTH),
    AfterValidator(_no_null_characters),
]
Description = Annotated[
    str | None,
    Field(max_length=DESCRIPTION_MAX_LENGTH),
    AfterValidator(
        lambda value: value if value is None else _no_null_characters(value)
    ),
    AfterValidator(_blank_to_none),
]

# Request bodies forbid unknown fields. That is what rejects any attempt to
# send `id`, `owner_id`, `created_at`, `updated_at` or `completed_at`: the
# server manages those, and they are simply not part of the request models.
_REQUEST_CONFIG = ConfigDict(extra="forbid")


class TaskCreate(BaseModel):
    model_config = _REQUEST_CONFIG

    title: Title = Field(
        description="Required. Surrounding whitespace is removed; 1 to 200 characters.",
        examples=["Write the project report"],
    )
    description: Description = Field(
        default=None,
        description="Optional, up to 10,000 characters. Blank is stored as null.",
        examples=["Cover methodology and results."],
    )
    status: TaskStatus = Field(
        default=TaskStatus.TODO,
        description="Creating a task as `done` sets `completed_at` to now.",
    )
    priority: TaskPriority = TaskPriority.MEDIUM


class TaskUpdate(BaseModel):
    """A partial update: send only the fields to change."""

    model_config = _REQUEST_CONFIG

    title: Title | None = Field(default=None, examples=["Write the final report"])
    description: Description = Field(
        default=None, description="Send null or a blank string to clear it."
    )
    status: TaskStatus | None = Field(
        default=None,
        description=(
            "Moving to `done` sets `completed_at`; moving away from `done` "
            "clears it; a task that stays `done` keeps its original value."
        ),
    )
    priority: TaskPriority | None = None

    @model_validator(mode="after")
    def _check_provided_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("provide at least one field to update")
        # `description` may be set to null (that clears it). The others are
        # required columns, so an explicit null is an error, not "no change".
        for name in ("title", "status", "priority"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    created_at: datetime = Field(description="Set by the server. UTC.")
    updated_at: datetime = Field(description="Set by the server. UTC.")
    completed_at: datetime | None = Field(
        description="Set by the server. Present exactly when `status` is `done`."
    )


class TaskSortField(StrEnum):
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    COMPLETED_AT = "completed_at"
    TITLE = "title"
    STATUS = "status"
    PRIORITY = "priority"


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


def _clean_search(value: str | None) -> str | None:
    if value is None:
        return None
    value = _no_null_characters(value).strip()
    return value or None


class TaskListParams(BaseModel):
    """Query parameters of ``GET /api/tasks``. Unknown parameters are rejected."""

    model_config = _REQUEST_CONFIG

    search: Annotated[
        str | None, Field(max_length=SEARCH_MAX_LENGTH), AfterValidator(_clean_search)
    ] = Field(
        default=None,
        description=(
            "Case-insensitive match anywhere in the title. `%` and `_` are literal."
        ),
    )
    status: TaskStatus | None = Field(default=None, description="Only this status.")
    priority: TaskPriority | None = Field(
        default=None, description="Only this priority."
    )
    sort: TaskSortField = Field(
        default=TaskSortField.CREATED_AT,
        description=(
            "`status` and `priority` sort in workflow order (todo, in-progress, "
            "done; low, medium, high), not alphabetically. With `completed_at`, "
            "tasks that are not completed always come last."
        ),
    )
    order: SortOrder = SortOrder.DESC
    page: int = Field(default=1, ge=1, le=MAX_PAGE, description="1-based page number.")
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int = Field(description="Tasks matching the search and filters.")
    page: int
    page_size: int
    pages: int = Field(description="Number of pages; 0 when there are no matches.")
