"""Application factory.

Run with: ``uvicorn --factory worklog.main:create_app``
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

import worklog.models  # noqa: F401  (registers every ORM model)
from worklog.api.router import api_router
from worklog.core.client_ip import ClientIPResolver
from worklog.core.config import Settings, get_settings
from worklog.core.database import create_db_engine, create_session_factory
from worklog.core.redis import create_redis_client

API_PREFIX = "/api"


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
        title="Worklog API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs_enabled else None,
        docs_url=f"{API_PREFIX}/docs" if docs_enabled else None,
        redoc_url=None,
    )
    app.include_router(api_router, prefix=API_PREFIX)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    return app


async def _validation_error_handler(
    _request: Request, error: Exception
) -> JSONResponse:
    """Report validation errors without echoing the submitted values.

    FastAPI's default response includes each rejected input verbatim. For a
    login or registration body that would send a password back in the
    response, where it can end up in logs. Only the location, the error
    type and the message are returned.
    """
    assert isinstance(error, RequestValidationError)  # noqa: S101
    details = [
        {"loc": list(item["loc"]), "type": item["type"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": details}
    )
