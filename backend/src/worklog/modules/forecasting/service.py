"""The forecast for one user. Knows nothing about HTTP.

Two ways of getting the daily completion counts the forecast is calculated
from. They return the same ``Forecast``; integration tests compare them.

- ``sql`` (default): PostgreSQL counts completions per day. Two small
  queries, both answered from indexes, and at most 58 rows come back
  however many tasks the user has.
- ``python``: the original implementation. Every task row of the user is
  loaded and counted in application code. Kept, unchanged, so the
  performance benchmark can still measure it.
"""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from worklog.core.config import ForecastAggregation
from worklog.core.dates import local_date
from worklog.modules.analytics.calculations import DailyCount
from worklog.modules.forecasting.forecast import (
    Forecast,
    forecast_completions,
    forecast_from_daily_counts,
    training_window,
)
from worklog.modules.tasks import service as tasks_service


def get_forecast(
    session: Session,
    owner_id: uuid.UUID,
    *,
    timezone: ZoneInfo,
    now: datetime,
    aggregation: ForecastAggregation = "sql",
) -> Forecast:
    today = local_date(now, timezone)
    if aggregation == "python":
        return _forecast_counting_in_python(session, owner_id, timezone, today)
    return _forecast_counting_in_sql(session, owner_id, timezone, today)


def _forecast_counting_in_python(
    session: Session, owner_id: uuid.UUID, timezone: ZoneInfo, today: date
) -> Forecast:
    return forecast_completions(
        tasks_service.get_task_snapshots(session, owner_id),
        timezone=timezone,
        today=today,
    )


def _forecast_counting_in_sql(
    session: Session, owner_id: uuid.UUID, timezone: ZoneInfo, today: date
) -> Forecast:
    first_created_at = tasks_service.get_first_task_created_at(session, owner_id)
    first_task_day = (
        local_date(first_created_at, timezone) if first_created_at else None
    )
    first, yesterday = training_window(first_task_day, today)
    if first > yesterday:
        # No complete day of history. Today is still counted for display.
        first = today

    # One query covers the training history and today.
    counts = [
        DailyCount(day, count)
        for day, count in tasks_service.count_completions_by_day(
            session, owner_id, first=first, last=today, timezone=timezone
        )
    ]
    return forecast_from_daily_counts(counts[:-1], counts[-1], today=today)
