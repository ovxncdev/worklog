"""Request and response bodies for the auth API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from worklog.modules.auth.models import EMAIL_MAX_LENGTH, normalize_email

PASSWORD_MIN_LENGTH = 8
# An upper bound stops a client making the server hash megabytes of input.
PASSWORD_MAX_LENGTH = 128


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )

    @field_validator("email")
    @classmethod
    def _normalize(cls, value: str) -> str:
        normalized = normalize_email(value)
        if len(normalized) > EMAIL_MAX_LENGTH:
            raise ValueError(f"must be at most {EMAIL_MAX_LENGTH} characters")
        return normalized


class LoginRequest(BaseModel):
    # Deliberately loose. Anything that cannot be a real account simply
    # fails as "invalid credentials", exactly like a wrong password, so the
    # response never hints at why a login was refused.
    email: str = Field(max_length=1024)
    password: str = Field(max_length=1024)


class UserResponse(BaseModel):
    """The public view of an account. There is no password field at all."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 (not a password)
    # Lifetime of the token in seconds.
    expires_in: int
