"""The root API router, mounted under ``/api``.

Business modules register their routers here as they are implemented:
auth, tasks, analytics and forecasting. For now only the infrastructure
health endpoints exist.
"""

from fastapi import APIRouter

from worklog.api import health

api_router = APIRouter()
api_router.include_router(health.router)
