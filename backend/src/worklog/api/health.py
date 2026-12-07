"""Liveness and readiness endpoints.

- Liveness answers "is the process running?". It touches no dependency, so
  a database outage never causes the container to be restarted.
- Readiness answers "can this instance serve requests?". It checks
  PostgreSQL and Redis and returns 503 while either is unreachable.

Responses name which dependency failed but never include error details,
hostnames or credentials.
"""

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from worklog.core.database import is_database_available
from worklog.core.redis import is_redis_available

router = APIRouter(prefix="/health", tags=["health"])

CheckStatus = Literal["ok", "unavailable"]


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessChecks(BaseModel):
    database: CheckStatus
    redis: CheckStatus


class ReadinessResponse(BaseModel):
    status: CheckStatus
    checks: ReadinessChecks


@router.get("/live")
def live() -> LivenessResponse:
    return LivenessResponse()


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def ready(request: Request, response: Response) -> ReadinessResponse:
    # A plain (non-async) endpoint: FastAPI runs it in a worker thread, so
    # these blocking checks do not stall the event loop.
    database_ok = is_database_available(request.app.state.engine)
    redis_ok = is_redis_available(request.app.state.redis)

    is_ready = database_ok and redis_ok
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ok" if is_ready else "unavailable",
        checks=ReadinessChecks(
            database="ok" if database_ok else "unavailable",
            redis="ok" if redis_ok else "unavailable",
        ),
    )
