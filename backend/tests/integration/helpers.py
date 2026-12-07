"""Helpers shared by the schema integration tests."""

import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from worklog.models import User


def unique_email() -> str:
    return f"user-{uuid.uuid4().hex}@example.com"


def make_user(session: Session, **overrides: object) -> User:
    """Insert a valid user. The hash is a random placeholder, not a password."""
    values: dict[str, object] = {
        "email": unique_email(),
        "password_hash": secrets.token_hex(32),
    }
    values.update(overrides)
    user = User(**values)
    session.add(user)
    session.flush()
    return user


@contextmanager
def violates_constraint(session: Session, constraint_name: str) -> Iterator[None]:
    """Assert the block is rejected by PostgreSQL, by that exact constraint.

    The block runs in a savepoint, so after the expected failure the
    session is still usable for the rest of the test.
    """
    with pytest.raises(IntegrityError) as raised, session.begin_nested():
        yield
        session.flush()
    assert raised.value.orig.diag.constraint_name == constraint_name


@contextmanager
def violates_not_null(session: Session, column_name: str) -> Iterator[None]:
    """Assert the block is rejected because that column is NULL."""
    with pytest.raises(IntegrityError) as raised, session.begin_nested():
        yield
        session.flush()
    assert raised.value.orig.diag.column_name == column_name
