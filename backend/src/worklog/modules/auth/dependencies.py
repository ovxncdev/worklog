"""FastAPI dependencies for authentication.

Other modules protect their routes with ``CurrentUser``:

    @router.get("/tasks")
    def list_tasks(user: CurrentUser): ...
"""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from worklog.core.config import Settings
from worklog.core.database import get_session
from worklog.modules.auth import service
from worklog.modules.auth.models import User
from worklog.modules.auth.rate_limit import LoginRateLimiter, LoginRateLimits

# auto_error=False so a missing header gives our own 401, not FastAPI's 403.
_bearer = HTTPBearer(auto_error=False, description="JWT access token")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_client_ip(request: Request) -> str:
    return request.app.state.client_ip_resolver.client_ip(request)


def get_login_rate_limiter(
    request: Request, settings: Annotated[Settings, Depends(get_app_settings)]
) -> LoginRateLimiter:
    return LoginRateLimiter(
        request.app.state.redis,
        LoginRateLimits(
            window_seconds=settings.login_failure_window_minutes * 60,
            max_failures_per_account=settings.login_max_failures_per_account,
            max_failures_per_ip=settings.login_max_failures_per_ip,
        ),
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """The signed-in, active user, or a 401 that does not say what was wrong."""
    try:
        if credentials is None:
            raise service.NotAuthenticatedError
        return service.authenticate_token(session, settings, credentials.credentials)
    except service.NotAuthenticatedError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


AppSettings = Annotated[Settings, Depends(get_app_settings)]
ClientIP = Annotated[str, Depends(get_client_ip)]
CurrentUser = Annotated[User, Depends(get_current_user)]
DatabaseSession = Annotated[Session, Depends(get_session)]
RateLimiter = Annotated[LoginRateLimiter, Depends(get_login_rate_limiter)]
