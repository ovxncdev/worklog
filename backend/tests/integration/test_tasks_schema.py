import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session

from tests.integration.helpers import (
    make_user,
    violates_constraint,
    violates_not_null,
)
from worklog.models import Task, User
from worklog.modules.tasks.models import TaskPriority, TaskStatus

pytestmark = pytest.mark.integration


def make_task(session: Session, owner: User, **overrides: object) -> Task:
    values: dict[str, object] = {"owner": owner, "title": "Write the report"}
    values.update(overrides)
    task = Task(**values)
    session.add(task)
    session.flush()
    return task


def test_new_task_gets_defaults(db_session: Session):
    owner = make_user(db_session)
    task = make_task(db_session, owner)
    db_session.refresh(task)

    assert isinstance(task.id, uuid.UUID)
    assert task.status is TaskStatus.TODO
    assert task.priority is TaskPriority.MEDIUM
    assert task.description is None
    assert task.completed_at is None
    assert task.created_at == task.updated_at
    assert task.created_at.utcoffset() == timedelta(0)


def test_relationships_work_in_both_directions(db_session: Session):
    owner = make_user(db_session)
    first = make_task(db_session, owner, title="First")
    second = make_task(db_session, owner, title="Second")
    db_session.expire_all()

    assert {task.id for task in owner.tasks} == {first.id, second.id}
    assert first.owner.id == owner.id
    assert first.owner_id == owner.id


def test_every_status_and_priority_value_can_be_stored(db_session: Session):
    owner = make_user(db_session)

    for status in TaskStatus:
        completed_at = func.now() if status is TaskStatus.DONE else None
        task = make_task(db_session, owner, status=status, completed_at=completed_at)
        db_session.refresh(task)
        assert task.status is status

    for priority in TaskPriority:
        task = make_task(db_session, owner, priority=priority)
        db_session.refresh(task)
        assert task.priority is priority


# --- ownership ---------------------------------------------------------------


def test_task_requires_an_owner(db_session: Session):
    with violates_not_null(db_session, "owner_id"):
        db_session.execute(text("INSERT INTO tasks (title) VALUES ('No owner')"))


def test_task_owner_must_be_an_existing_user(db_session: Session):
    with violates_constraint(db_session, "fk_tasks_owner_id_users"):
        db_session.add(Task(owner_id=uuid.uuid4(), title="Orphan"))


def test_deleting_a_user_deletes_their_tasks_only(db_session: Session):
    owner = make_user(db_session)
    other = make_user(db_session)
    make_task(db_session, owner)
    make_task(db_session, owner)
    kept = make_task(db_session, other)

    db_session.delete(owner)
    db_session.flush()

    remaining = db_session.scalars(select(Task.id)).all()
    assert remaining == [kept.id]


# --- title -------------------------------------------------------------------


def test_title_is_required(db_session: Session):
    owner = make_user(db_session)

    with violates_not_null(db_session, "title"):
        db_session.add(Task(owner=owner, title=None))


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_blank_title_is_rejected(db_session: Session, title: str):
    owner = make_user(db_session)

    with violates_constraint(db_session, "ck_tasks_title_not_blank"):
        db_session.add(Task(owner=owner, title=title))


def test_title_may_be_exactly_200_characters(db_session: Session):
    owner = make_user(db_session)
    task = make_task(db_session, owner, title="x" * 200)
    db_session.refresh(task)

    assert len(task.title) == 200


def test_title_longer_than_200_characters_is_rejected(db_session: Session):
    owner = make_user(db_session)

    with pytest.raises(DataError), db_session.begin_nested():
        db_session.add(Task(owner=owner, title="x" * 201))
        db_session.flush()


# --- status and priority values ----------------------------------------------


@pytest.mark.parametrize("status", ["in_progress", "DONE", "archived", ""])
def test_database_rejects_an_unknown_status(db_session: Session, status: str):
    # Raw SQL, to bypass the Python enum and prove the database enforces
    # the allowed values by itself.
    owner = make_user(db_session)

    with violates_constraint(db_session, "ck_tasks_status_valid"):
        db_session.execute(
            text("INSERT INTO tasks (owner_id, title, status) VALUES (:o, 'T', :s)"),
            {"o": owner.id, "s": status},
        )


@pytest.mark.parametrize("priority", ["urgent", "HIGH", ""])
def test_database_rejects_an_unknown_priority(db_session: Session, priority: str):
    owner = make_user(db_session)

    with violates_constraint(db_session, "ck_tasks_priority_valid"):
        db_session.execute(
            text("INSERT INTO tasks (owner_id, title, priority) VALUES (:o, 'T', :p)"),
            {"o": owner.id, "p": priority},
        )


# --- completed_at ------------------------------------------------------------


def test_done_task_has_a_completion_date(db_session: Session):
    owner = make_user(db_session)
    task = make_task(db_session, owner, status=TaskStatus.DONE, completed_at=func.now())
    db_session.refresh(task)

    assert task.completed_at is not None
    assert task.completed_at >= task.created_at


def test_done_task_without_a_completion_date_is_rejected(db_session: Session):
    owner = make_user(db_session)

    with violates_constraint(db_session, "ck_tasks_completed_at_matches_status"):
        db_session.add(Task(owner=owner, title="T", status=TaskStatus.DONE))


@pytest.mark.parametrize("status", [TaskStatus.TODO, TaskStatus.IN_PROGRESS])
def test_completion_date_on_an_unfinished_task_is_rejected(
    db_session: Session, status: TaskStatus
):
    owner = make_user(db_session)

    with violates_constraint(db_session, "ck_tasks_completed_at_matches_status"):
        db_session.add(
            Task(owner=owner, title="T", status=status, completed_at=func.now())
        )


def test_reopening_a_task_requires_clearing_the_completion_date(db_session: Session):
    owner = make_user(db_session)
    task = make_task(db_session, owner, status=TaskStatus.DONE, completed_at=func.now())

    with violates_constraint(db_session, "ck_tasks_completed_at_matches_status"):
        task.status = TaskStatus.TODO
    db_session.refresh(task)

    task.status = TaskStatus.TODO
    task.completed_at = None
    db_session.flush()
    db_session.refresh(task)
    assert task.status is TaskStatus.TODO
    assert task.completed_at is None


def test_completion_date_before_creation_is_rejected(db_session: Session):
    owner = make_user(db_session)
    created_at = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    with violates_constraint(db_session, "ck_tasks_completed_at_not_before_created_at"):
        db_session.add(
            Task(
                owner=owner,
                title="T",
                status=TaskStatus.DONE,
                created_at=created_at,
                completed_at=created_at - timedelta(seconds=1),
            )
        )


def test_completion_at_the_moment_of_creation_is_allowed(db_session: Session):
    owner = make_user(db_session)
    moment = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    task = make_task(
        db_session,
        owner,
        status=TaskStatus.DONE,
        created_at=moment,
        completed_at=moment,
    )
    db_session.refresh(task)
    assert task.completed_at == task.created_at


# --- time zones ---------------------------------------------------------------


def test_timestamps_from_other_time_zones_are_stored_as_the_same_utc_instant(
    db_session: Session,
):
    owner = make_user(db_session)
    toronto = timezone(timedelta(hours=-5))
    created_at = datetime(2026, 12, 1, 9, 0, tzinfo=toronto)
    completed_at = datetime(2026, 12, 1, 10, 30, tzinfo=toronto)

    task = make_task(
        db_session,
        owner,
        status=TaskStatus.DONE,
        created_at=created_at,
        completed_at=completed_at,
    )
    db_session.refresh(task)

    assert task.completed_at == completed_at
    assert task.completed_at.utcoffset() == timedelta(0)
    assert task.completed_at == datetime(2026, 12, 1, 15, 30, tzinfo=UTC)
    assert task.created_at == datetime(2026, 12, 1, 14, 0, tzinfo=UTC)


def test_database_session_time_zone_is_utc(db_session: Session):
    assert db_session.execute(text("SHOW timezone")).scalar_one() == "UTC"


# --- updated_at ----------------------------------------------------------------


def test_updated_at_advances_when_a_task_is_changed(migrated_engine: Engine):
    # PostgreSQL's now() is fixed for the length of a transaction, so this
    # test needs real, separately committed transactions. It removes its
    # own rows afterwards.
    with Session(migrated_engine, expire_on_commit=False) as session:
        owner = make_user(session)
        task = make_task(session, owner)
        session.commit()
        session.refresh(task)
        created_at, first_updated_at = task.created_at, task.updated_at

        try:
            task.title = "Write the final report"
            session.commit()
            session.refresh(task)

            assert task.updated_at > first_updated_at
            assert task.created_at == created_at
        finally:
            session.delete(owner)
            session.commit()
