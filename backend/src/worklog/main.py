"""Application factory.

Run with: ``uvicorn --factory worklog.main:create_app``
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

import worklog.models  # noqa: F401  (registers every ORM model)
from worklog.api.errors import register_exception_handlers
from worklog.api.router import api_router
from worklog.core.client_ip import ClientIPResolver
from worklog.core.config import Settings, get_settings
from worklog.core.database import create_db_engine, create_session_factory
from worklog.core.redis import create_redis_client

API_PREFIX = "/api"

API_DESCRIPTION = """
Task management API.

**Authentication.** Call `POST /api/auth/login`, then send the returned
token as `Authorization: Bearer <token>`. In this page, use **Authorize**.
Tokens last 30 minutes.

**Ownership.** Every task belongs to the signed-in user. Another user's
task is indistinguishable from one that does not exist: both are `404`.

**Errors.** Every error is `{"detail": ...}`. `detail` is a message string,
except for `422` validation errors, where it is a list with one
`{loc, type, msg}` entry per invalid field. Submitted values are never
echoed back.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    ``settings`` can be passed in by tests; otherwise it is read from the
    environment. Creating the app opens no network connections: the engine
    and the Redis client connect lazily, and readiness reports whether they
    can.
    """
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(settings)
        redis_client = create_redis_client(settings)
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = redis_client
        app.state.client_ip_resolver = ClientIPResolver(settings.trusted_proxies)
        try:
            yield
        finally:
            redis_client.close()
            engine.dispose()

    # Interactive API documentation is not served in production.
    docs_enabled = settings.environment != "production"

    app = FastAPI(
        swagger_ui_parameters={"defaultModelsExpandDepth": -1},
        title="Worklog API",
        version="0.1.0",
        description=API_DESCRIPTION,
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs_enabled else None,
        docs_url=f"{API_PREFIX}/docs" if docs_enabled else None,
        redoc_url=None,
    )
    app.include_router(api_router, prefix=API_PREFIX)
    register_exception_handlers(app)
    return app
