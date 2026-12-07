"""Password hashing and access tokens. No HTTP and no database here."""

import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type

from worklog.core.config import Settings

# Argon2id with the library defaults, which follow the RFC 9106
# "low memory" recommendation: 64 MiB of memory, 3 passes, 4 lanes.
_hasher = PasswordHasher(type=Type.ID)

# Tokens are signed and verified with exactly this algorithm. Pinning it
# when verifying is what blocks "alg: none" and algorithm-confusion attacks.
JWT_ALGORITHM = "HS256"
REQUIRED_CLAIMS = ["sub", "iss", "aud", "iat", "exp"]


# --- passwords ---------------------------------------------------------------


def hash_password(password: str) -> str:
    """An encoded Argon2id hash. A fresh random salt is used every time."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with weaker parameters than today's."""
    return _hasher.check_needs_rehash(password_hash)


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    """A valid hash of a random value that nobody knows.

    Verifying against it when an email is not registered makes that path
    take about as long as a real verification, so response time does not
    reveal whether an account exists.
    """
    return hash_password(uuid.uuid4().hex)


# --- access tokens -----------------------------------------------------------


class InvalidTokenError(Exception):
    """The token is malformed, forged, expired or not meant for this API."""


def create_access_token(
    user_id: uuid.UUID, settings: Settings, *, now: datetime | None = None
) -> str:
    issued_at = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(
        claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM
    )


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    """The user id a token was issued to.

    Verifies the signature, the expiry, the issuer and the audience, and
    requires every expected claim to be present.
    """
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": REQUIRED_CLAIMS},
        )
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise InvalidTokenError from error
