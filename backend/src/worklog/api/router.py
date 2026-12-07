"""The root API router, mounted under ``/api``.

Business modules register their routers here as they are implemented.
So far: health (infrastructure), auth and tasks. Analytics and forecasting
follow.
"""

from fastapi import APIRouter

from worklog.api import health
from worklog.modules.auth.router import router as auth_router
from worklog.modules.tasks.router import router as tasks_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth_router)
api_router.include_router(tasks_router)
