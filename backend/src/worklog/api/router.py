"""The root API router, mounted under ``/api``.

Business modules register their routers here as they are implemented.
All four are registered: auth, tasks, analytics (which also serves the
overall statistics) and forecasting, alongside the infrastructure health
endpoints.
"""

from fastapi import APIRouter

from worklog.api import health
from worklog.modules.analytics.router import router as analytics_router
from worklog.modules.auth.router import router as auth_router
from worklog.modules.forecasting.router import router as forecasting_router
from worklog.modules.tasks.router import router as tasks_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth_router)
api_router.include_router(tasks_router)
api_router.include_router(analytics_router)
api_router.include_router(forecasting_router)
