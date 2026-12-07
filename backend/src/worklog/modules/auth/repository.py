"""Database queries for user accounts."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from worklog.modules.auth.models import User


def get_user_by_email(session: Session, normalized_email: str) -> User | None:
    return session.scalar(select(User).where(User.email == normalized_email))


def get_user_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    return session.get(User, user_id)


def add_user(session: Session, *, email: str, password_hash: str) -> User:
    user = User(email=email, password_hash=password_hash)
    session.add(user)
    session.flush()
    return user
