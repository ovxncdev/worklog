"""Model behaviour that needs no database."""

import pytest
from sqlalchemy import CheckConstraint, Index

from worklog.models import Task, User
from worklog.modules.auth.models import normalize_email
from worklog.modules.tasks.models import TaskPriority, TaskStatus


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("user@example.com", "user@example.com"),
        ("User@Example.COM", "user@example.com"),
        ("  user@example.com\n", "user@example.com"),
    ],
)
def test_normalize_email(raw: str, normalized: str):
    assert normalize_email(raw) == normalized


def test_user_normalizes_email_when_it_is_assigned():
    user = User(email="  Mixed.Case@Example.com ", password_hash="x")
    assert user.email == "mixed.case@example.com"

    user.email = "OTHER@EXAMPLE.COM"
    assert user.email == "other@example.com"


def test_user_repr_hides_email_and_password_hash():
    user = User(email="private@example.com", password_hash="hash-value")

    assert "private@example.com" not in repr(user)
    assert "hash-value" not in repr(user)


def test_status_and_priority_values():
    assert [status.value for status in TaskStatus] == ["todo", "in-progress", "done"]
    assert [priority.value for priority in TaskPriority] == ["low", "medium", "high"]


def test_constraints_have_explicit_names():
    def check_names(model) -> set[str]:
        return {
            str(constraint.name)
            for constraint in model.__table__.constraints
            if isinstance(constraint, CheckConstraint)
        }

    assert check_names(User) == {
        "ck_users_email_normalized",
        "ck_users_email_not_blank",
        "ck_users_password_hash_not_blank",
    }
    assert check_names(Task) == {
        "ck_tasks_status_valid",
        "ck_tasks_priority_valid",
        "ck_tasks_title_not_blank",
        "ck_tasks_completed_at_matches_status",
        "ck_tasks_completed_at_not_before_created_at",
    }


def test_declared_indexes():
    def indexes(model) -> dict[str, tuple[list[str], bool]]:
        return {
            str(index.name): (
                [column.name for column in index.columns],
                bool(index.unique),
            )
            for index in model.__table__.indexes
            if isinstance(index, Index)
        }

    assert indexes(User) == {"ix_users_email": (["email"], True)}
    assert indexes(Task) == {
        "ix_tasks_owner_id_created_at": (["owner_id", "created_at"], False),
        # Added in M5 for the forecast's daily counting query.
        "ix_tasks_owner_id_completed_at": (["owner_id", "completed_at"], False),
    }
