"""Task request validation and query construction. No database needed."""

import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from worklog.modules.tasks import repository
from worklog.modules.tasks.models import TaskPriority, TaskStatus
from worklog.modules.tasks.repository import TaskQuery
from worklog.modules.tasks.schemas import (
    SortOrder,
    TaskCreate,
    TaskListParams,
    TaskResponse,
    TaskSortField,
    TaskUpdate,
)

# --- create ------------------------------------------------------------------


def test_create_defaults():
    task = TaskCreate(title="Write report")

    assert task.status is TaskStatus.TODO
    assert task.priority is TaskPriority.MEDIUM
    assert task.description is None


def test_title_is_trimmed():
    assert TaskCreate(title="  Write report \n").title == "Write report"


@pytest.mark.parametrize(
    "title", ["", "   ", "\t\n", "x" * 201, "bad\x00title", None, 7]
)
def test_invalid_titles_are_rejected(title):
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


def test_title_length_is_measured_after_trimming():
    assert len(TaskCreate(title=" " + "x" * 200 + " ").title) == 200


@pytest.mark.parametrize("description", ["", "   ", "\n\t"])
def test_blank_description_becomes_null(description: str):
    assert TaskCreate(title="T", description=description).description is None


def test_description_limits():
    assert len(TaskCreate(title="T", description="d" * 10_000).description) == 10_000
    with pytest.raises(ValidationError):
        TaskCreate(title="T", description="d" * 10_001)
    with pytest.raises(ValidationError):
        TaskCreate(title="T", description="bad\x00")


@pytest.mark.parametrize(
    "field",
    ["id", "owner_id", "created_at", "updated_at", "completed_at", "owner", "x"],
)
def test_create_rejects_server_managed_and_unknown_fields(field: str):
    with pytest.raises(ValidationError) as raised:
        TaskCreate.model_validate({"title": "T", field: "2026-01-01T00:00:00Z"})

    assert raised.value.errors()[0]["type"] == "extra_forbidden"


@pytest.mark.parametrize("status", ["in_progress", "DONE", "archived", "", None, 1])
def test_create_rejects_an_unknown_status(status):
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title": "T", "status": status})


# --- update ------------------------------------------------------------------


def test_update_carries_only_the_fields_that_were_sent():
    update = TaskUpdate(priority="high")

    assert update.model_dump(exclude_unset=True) == {"priority": TaskPriority.HIGH}


def test_update_with_no_fields_is_rejected():
    with pytest.raises(ValidationError, match="at least one field"):
        TaskUpdate()


@pytest.mark.parametrize("field", ["title", "status", "priority"])
def test_update_rejects_null_for_required_columns(field: str):
    with pytest.raises(ValidationError, match="cannot be null"):
        TaskUpdate.model_validate({field: None})


def test_update_allows_null_description_to_clear_it():
    update = TaskUpdate.model_validate({"description": None})

    assert update.model_dump(exclude_unset=True) == {"description": None}


@pytest.mark.parametrize(
    "field", ["id", "owner_id", "created_at", "updated_at", "completed_at"]
)
def test_update_rejects_server_managed_fields(field: str):
    with pytest.raises(ValidationError) as raised:
        TaskUpdate.model_validate({"title": "T", field: str(uuid.uuid4())})

    assert raised.value.errors()[0]["type"] == "extra_forbidden"


def test_task_response_does_not_expose_the_owner():
    assert "owner_id" not in TaskResponse.model_fields
    assert "owner" not in TaskResponse.model_fields


# --- list parameters ---------------------------------------------------------


def test_list_defaults():
    params = TaskListParams()

    assert (params.page, params.page_size) == (1, 10)
    assert (params.sort, params.order) == (TaskSortField.CREATED_AT, SortOrder.DESC)
    assert (params.search, params.status, params.priority) == (None, None, None)


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": -1},
        {"page": 10_001},
        {"page_size": 0},
        {"page_size": 101},
        {"page_size": "many"},
        {"sort": "owner_id"},
        {"sort": "password_hash"},
        {"order": "sideways"},
        {"status": "in_progress"},
        {"priority": "urgent"},
        {"search": "x" * 201},
        {"owner_id": str(uuid.uuid4())},
        {"limit": 5},
    ],
)
def test_invalid_list_parameters_are_rejected(params: dict):
    with pytest.raises(ValidationError):
        TaskListParams.model_validate(params)


def test_page_size_bounds_are_inclusive():
    assert TaskListParams(page_size=1).page_size == 1
    assert TaskListParams(page_size=100).page_size == 100


def test_blank_search_means_no_search():
    assert TaskListParams(search="   ").search is None
    assert TaskListParams(search="  report ").search == "report"


# --- ownership is part of the SQL --------------------------------------------


def compiled(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def test_every_query_is_scoped_to_the_owner_in_the_where_clause():
    owner_id = uuid.uuid4()
    query = TaskQuery(
        search="report",
        status=TaskStatus.TODO,
        priority=TaskPriority.HIGH,
        sort=TaskSortField.TITLE,
        order=SortOrder.ASC,
        offset=0,
        limit=10,
    )

    base = compiled(repository.owned_tasks(owner_id))
    filtered = compiled(repository._filtered(owner_id, query))

    owner_condition = "WHERE tasks.owner_id = %(owner_id_1)s"
    assert owner_condition in base
    # Search and filters are added with AND after the owner condition; they
    # narrow the owner's rows and can never widen beyond them.
    assert owner_condition in filtered
    conditions = filtered.split("WHERE", 1)[1]
    assert " OR " not in conditions
    assert conditions.count(" AND ") == 3


def test_search_text_is_a_bound_parameter_with_wildcards_escaped():
    statement = repository._filtered(
        uuid.uuid4(),
        TaskQuery(
            search="50%_off\\",
            status=None,
            priority=None,
            sort=TaskSortField.CREATED_AT,
            order=SortOrder.DESC,
            offset=0,
            limit=10,
        ),
    )
    sql = statement.compile(dialect=postgresql.dialect())

    assert "50%" not in str(sql)  # never interpolated into the SQL text
    assert "%50\\%\\_off\\\\%" in sql.params.values()
