# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# base: Python 3.11 with uv available for the build stages.
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# ---------------------------------------------------------------------------
# deps: production dependencies and the application, installed into /opt/venv
# exactly as pinned in uv.lock.
# ---------------------------------------------------------------------------
FROM base AS deps

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv

# Dependencies first, so this layer is reused until the lockfile changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# ---------------------------------------------------------------------------
# test: adds the development dependencies, the test suite and the benchmarks.
# Used by compose.test.yaml and compose.bench.yaml, never deployed.
# ---------------------------------------------------------------------------
FROM deps AS test

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

COPY alembic.ini ./
COPY alembic ./alembic
COPY tests ./tests
COPY benchmarks ./benchmarks

CMD ["pytest"]

# ---------------------------------------------------------------------------
# runtime: the image that runs the API. No uv, no build tools, no tests,
# and a non-root user. This is the default build target.
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system --gid 10001 worklog \
    && useradd --system --uid 10001 --gid worklog --no-create-home worklog

WORKDIR /app

COPY --from=deps /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic

USER worklog
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/live', timeout=2)"]

# --no-proxy-headers: uvicorn must never rewrite the client address from
# X-Forwarded-For. The application decides which proxy to believe itself
# (see worklog/core/client_ip.py).
CMD ["uvicorn", "--factory", "worklog.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
