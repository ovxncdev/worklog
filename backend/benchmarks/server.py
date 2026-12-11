"""The API as the benchmark runs it.

Exactly the production application (``worklog.main.create_app``) with one
change: its clock is pinned to the instant the synthetic dataset was
generated at. Without that, "today" would move away from the data as real
time passes, the eight-week window would slowly empty, and a benchmark run
next month would measure something different from one run today.

The clock is replaced through FastAPI's dependency override, the same
mechanism the test suite uses. No production code knows about it.

Run with: ``uvicorn --factory benchmarks.server:create_app``
"""

from fastapi import FastAPI

from benchmarks.dataset import ANCHOR_NOW
from worklog.core.clock import get_now
from worklog.main import create_app as create_worklog_app


def create_app() -> FastAPI:
    app = create_worklog_app()
    app.dependency_overrides[get_now] = lambda: ANCHOR_NOW
    return app
