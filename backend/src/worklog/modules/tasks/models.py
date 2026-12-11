"""ORM model for tasks."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from worklog.core.database import Base
from worklog.core.models import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from worklog.modules.auth.models import User

TITLE_MAX_LENGTH = 200


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in-progress"
    DONE = "done"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def _values(enum_class: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_class]


def _sql_list(enum_class: type[StrEnum]) -> str:
    return ", ".join(f"'{value}'" for value in _values(enum_class))


def _enum_column_type(enum_class: type[StrEnum]) -> Enum:
    """Store the enum's value as VARCHAR, validated by a CHECK constraint.

    A VARCHAR with a CHECK is used instead of a native PostgreSQL ENUM type
    because adding or renaming a value is then an ordinary migration.
    The CHECK constraints are declared explicitly in ``__table_args__``.
    """
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=False,
        length=20,
        values_callable=_values,
    )


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(f"status IN ({_sql_list(TaskStatus)})", name="status_valid"),
        CheckConstraint(
            f"priority IN ({_sql_list(TaskPriority)})", name="priority_valid"
        ),
        # At least one non-whitespace character. A regular expression is
        # used because btrim() only removes spaces, not tabs or newlines.
        CheckConstraint("title ~ '[^[:space:]]'", name="title_not_blank"),
        # A completion date exists exactly when the task is done: a done
        # task always has one, and no other task ever does.
        CheckConstraint(
            f"(status = '{TaskStatus.DONE.value}') = (completed_at IS NOT NULL)",
            name="completed_at_matches_status",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= created_at",
            name="completed_at_not_before_created_at",
        ),
        # Serves "this user's tasks, newest first", the main list query.
        # Its leading column also covers lookups by the foreign key alone.
        Index("ix_tasks_owner_id_created_at", "owner_id", "created_at"),
        # Serves "this user's completions in a date range", the forecast's
        # daily counting query. Added in M5, after measuring the forecast
        # without it (see docs/forecast-performance.md).
        Index("ix_tasks_owner_id_completed_at", "owner_id", "completed_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TaskStatus] = mapped_column(
        _enum_column_type(TaskStatus),
        default=TaskStatus.TODO,
        server_default=TaskStatus.TODO.value,
    )
    priority: Mapped[TaskPriority] = mapped_column(
        _enum_column_type(TaskPriority),
        default=TaskPriority.MEDIUM,
        server_default=TaskPriority.MEDIUM.value,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped["User"] = relationship(back_populates="tasks")

    def __repr__(self) -> str:
        return f"Task(id={self.id!r}, status={self.status!r})"
