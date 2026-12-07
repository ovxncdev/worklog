import uuid
from datetime import UTC, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.integration.helpers import (
    make_user,
    unique_email,
    violates_constraint,
    violates_not_null,
)
from worklog.models import User

pytestmark = pytest.mark.integration

INSERT_USER = text("INSERT INTO users (email, password_hash) VALUES (:email, :hash)")


def test_new_user_gets_defaults(db_session: Session):
    user = make_user(db_session)
    db_session.refresh(user)

    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.created_at == user.updated_at
    assert user.tasks == []


def test_timestamps_are_timezone_aware_utc(db_session: Session):
    user = make_user(db_session)
    db_session.refresh(user)

    assert user.created_at.tzinfo is not None
    assert user.created_at.utcoffset() == timedelta(0)
    assert user.updated_at.utcoffset() == timedelta(0)
    assert user.created_at.astimezone(UTC) == user.created_at


def test_database_generates_the_id_for_rows_inserted_outside_the_orm(
    db_session: Session,
):
    email = unique_email()
    db_session.execute(INSERT_USER, {"email": email, "hash": "placeholder"})

    user = db_session.query(User).filter_by(email=email).one()
    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True


def test_email_is_stored_normalized_by_the_model(db_session: Session):
    local_part = uuid.uuid4().hex
    user = make_user(db_session, email=f"  {local_part.upper()}@Example.COM ")
    db_session.refresh(user)

    assert user.email == f"{local_part}@example.com"


def test_duplicate_email_is_rejected(db_session: Session):
    email = unique_email()
    make_user(db_session, email=email)

    with violates_constraint(db_session, "ix_users_email"):
        make_user(db_session, email=email)


def test_same_email_in_different_case_is_the_same_account(db_session: Session):
    email = unique_email()
    make_user(db_session, email=email)

    with violates_constraint(db_session, "ix_users_email"):
        make_user(db_session, email=email.upper())


@pytest.mark.parametrize(
    "template",
    [
        "{local}@EXAMPLE.com",
        "{upper}@example.com",
        " {local}@example.com ",
        "{local}@example.com\n",
        "{local}\t@example.com",
    ],
)
def test_database_rejects_an_email_that_is_not_normalized(
    db_session: Session, template: str
):
    # Raw SQL, to bypass the model's own normalization and prove the
    # database enforces the rule by itself.
    local = uuid.uuid4().hex
    email = template.format(local=local, upper=local.upper())

    with violates_constraint(db_session, "ck_users_email_normalized"):
        db_session.execute(INSERT_USER, {"email": email, "hash": "placeholder"})


def test_blank_email_is_rejected(db_session: Session):
    with violates_constraint(db_session, "ck_users_email_not_blank"):
        db_session.execute(INSERT_USER, {"email": "", "hash": "placeholder"})


def test_blank_password_hash_is_rejected(db_session: Session):
    with violates_constraint(db_session, "ck_users_password_hash_not_blank"):
        make_user(db_session, password_hash="")


@pytest.mark.parametrize("column", ["email", "password_hash"])
def test_required_columns_cannot_be_null(db_session: Session, column: str):
    values = {"email": unique_email(), "hash": "placeholder"}
    values["hash" if column == "password_hash" else column] = None

    with violates_not_null(db_session, column):
        db_session.execute(INSERT_USER, values)
