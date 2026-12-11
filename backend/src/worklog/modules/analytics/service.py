"""Statistics and analytics for one user. Knows nothing about HTTP."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from worklog.core.dates import local_date
from worklog.modules.analytics import calculations
from worklog.modules.analytics.calculations import Analytics, Summary
from worklog.modules.tasks import service as tasks_service


def get_summary(session: Session, owner_id: uuid.UUID) -> Summary:
    return calculations.summarize(tasks_service.get_task_snapshots(session, owner_id))


def get_analytics(
    session: Session,
    owner_id: uuid.UUID,
    *,
    days: int,
    timezone: ZoneInfo,
    now: datetime,
) -> Analytics:
    return calculations.analyze(
        tasks_service.get_task_snapshots(session, owner_id),
        days=days,
        timezone=timezone,
        today=local_date(now, timezone),
    )
