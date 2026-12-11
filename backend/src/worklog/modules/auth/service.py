"""Authentication business rules. Knows nothing about HTTP."""

import uuid
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from worklog.core.config import Settings
from worklog.modules.auth import repository
from worklog.modules.auth.models import User, normalize_email
from worklog.modules.auth.rate_limit import LoginRateLimiter
from worklog.modules.auth.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    hash_password,
    password_needs_rehash,
    verify_password,
)


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    """Wrong email, wrong password or inactive account: never says which."""


class NotAuthenticatedError(Exception):
    """No valid token, or the account no longer exists or is inactive."""


@dataclass(frozen=True)
class AccessToken:
    value: str
    expires_in_seconds: int


def register_user(session: Session, *, email: str, password: str) -> User:
    normalized = normalize_email(email)
    if repository.get_user_by_email(session, normalized) is not None:
        raise EmailAlreadyRegisteredError

    try:
        user = repository.add_user(
            session, email=normalized, password_hash=hash_password(password)
        )
        session.commit()
    except IntegrityError as error:
        # Two registrations for the same address raced past the check
        # above; the unique index let exactly one of them through.
        session.rollback()
        raise EmailAlreadyRegisteredError from error
    return user


def log_in(
    session: Session,
    rate_limiter: LoginRateLimiter,
    settings: Settings,
    *,
    email: str,
    password: str,
    client_ip: str,
) -> AccessToken:
    normalized = normalize_email(email)

    # 1. Count this attempt, or refuse if a limit is already reached. One
    #    atomic step, done before any slow work, so simultaneous requests
    #    cannot all slip past the limit together. A refusal applies even
    #    when the password would have been correct; otherwise a locked-out
    #    attacker could still tell a right guess from a wrong one.
    rate_limiter.reserve_attempt(normalized, client_ip)

    # 2. Always verify a hash, real or dummy, so timing does not reveal
    #    whether the address is registered.
    #    PostgreSQL cannot store or compare text containing U+0000, so
    #    such an address cannot belong to an account. It takes the same
    #    path as any other unknown address instead of reaching the database
    #    (which would raise, and answer 500).
    user = (
        None
        if "\x00" in normalized
        else repository.get_user_by_email(session, normalized)
    )
    password_hash = user.password_hash if user else dummy_password_hash()
    password_matches = verify_password(password, password_hash)

    # 3. Unknown address, wrong password and deactivated account are one
    #    indistinguishable outcome. The attempt stays counted.
    if user is None or not password_matches or not user.is_active:
        raise InvalidCredentialsError

    # 4. Not a failure after all: take the attempt back.
    rate_limiter.release_successful_attempt(normalized, client_ip)

    # Upgrade the stored hash if the hashing parameters have been raised
    # since it was created. Only possible now, while the password is known.
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        session.commit()

    return AccessToken(
        value=create_access_token(user.id, settings),
        expires_in_seconds=settings.access_token_minutes * 60,
    )


def authenticate_token(session: Session, settings: Settings, token: str) -> User:
    """The active user a token belongs to.

    The account is loaded on every call, so deactivating or deleting a user
    takes effect on their next request, not when their token expires.
    """
    try:
        user_id: uuid.UUID = decode_access_token(token, settings)
    except InvalidTokenError as error:
        raise NotAuthenticatedError from error

    user = repository.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise NotAuthenticatedError
    return user
