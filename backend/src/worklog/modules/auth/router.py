"""HTTP layer for authentication: translate requests and errors, nothing else."""

from fastapi import APIRouter, HTTPException, status

from worklog.api.errors import UNAUTHORIZED, VALIDATION_ERROR, ErrorResponse
from worklog.modules.auth import service
from worklog.modules.auth.dependencies import (
    AppSettings,
    ClientIP,
    CurrentUser,
    DatabaseSession,
    RateLimiter,
)
from worklog.modules.auth.rate_limit import (
    RateLimiterUnavailableError,
    TooManyAttemptsError,
)
from worklog.modules.auth.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"], responses=VALIDATION_ERROR)

# One message for every way a login can fail, so the response never reveals
# whether the email address is registered.
INVALID_CREDENTIALS = "Incorrect email address or password."


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Email already registered",
        }
    },
)
def register(body: RegisterRequest, session: DatabaseSession) -> UserResponse:
    try:
        user = service.register_user(session, email=body.email, password=body.password)
    except service.EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        ) from None
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    summary="Exchange credentials for an access token",
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Invalid credentials",
        },
        status.HTTP_429_TOO_MANY_REQUESTS: {
            "model": ErrorResponse,
            "description": "Too many failed attempts; see the Retry-After header",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "Rate limiter unavailable; login is refused",
        },
    },
)
def login(
    body: LoginRequest,
    session: DatabaseSession,
    rate_limiter: RateLimiter,
    settings: AppSettings,
    client_ip: ClientIP,
) -> TokenResponse:
    try:
        token = service.log_in(
            session,
            rate_limiter,
            settings,
            email=body.email,
            password=body.password,
            client_ip=client_ip,
        )
    except service.InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except TooManyAttemptsError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts. Try again later.",
            headers={"Retry-After": str(error.retry_after)},
        ) from None
    except RateLimiterUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sign-in is temporarily unavailable. Try again shortly.",
            headers={"Retry-After": "30"},
        ) from None
    return TokenResponse(access_token=token.value, expires_in=token.expires_in_seconds)


@router.get("/me", summary="The signed-in account", responses=UNAUTHORIZED)
def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)
