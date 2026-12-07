"""ORM model for user accounts."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Index, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from worklog.core.database import Base
from worklog.core.models import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from worklog.modules.tasks.models import Task

# The longest address SMTP can deliver to (RFC 5321).
EMAIL_MAX_LENGTH = 254
# Comfortably longer than an encoded Argon2id hash (about 100 characters).
PASSWORD_HASH_MAX_LENGTH = 255


def normalize_email(email: str) -> str:
    """The canonical form of an address: surrounding whitespace removed, lowercase.

    Two addresses are the same account exactly when their normalized forms
    are equal. The database backs this up with a CHECK constraint that only
    accepts lowercase addresses containing no whitespace.
    """
    return email.strip().lower()


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Only normalized addresses can be stored, so the unique index
        # below is a unique index on normalized email.
        CheckConstraint(
            "email = lower(email) AND email !~ '[[:space:]]'",
            name="email_normalized",
        ),
        CheckConstraint("char_length(email) > 0", name="email_not_blank"),
        CheckConstraint(
            "char_length(password_hash) > 0", name="password_hash_not_blank"
        ),
        Index("ix_users_email", "email", unique=True),
    )

    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH))
    # The encoded hash only. A plain-text password is never stored.
    password_hash: Mapped[str] = mapped_column(String(PASSWORD_HASH_MAX_LENGTH))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )

    # Deleting a user deletes their tasks. The database does it (ON DELETE
    # CASCADE), so `passive_deletes` stops the ORM loading them first.
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @validates("email")
    def _normalize_email(self, _key: str, value: str) -> str:
        return normalize_email(value)

    def __repr__(self) -> str:
        # Deliberately excludes the email address and the password hash.
        return f"User(id={self.id!r})"
