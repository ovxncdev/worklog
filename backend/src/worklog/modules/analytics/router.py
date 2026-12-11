"""HTTP layer for statistics and analytics."""

from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from worklog.api.errors import UNAUTHORIZED, VALIDATION_ERROR
from worklog.core.clock import Now
from worklog.modules.analytics import service
from worklog.modules.analytics.schemas import (
    AnalyticsParams,
    AnalyticsResponse,
    DailyCompletions,
    PriorityCount,
    StatsResponse,
    StatusCount,
)
from worklog.modules.auth.dependencies import CurrentUser, DatabaseSession

router = APIRouter(tags=["analytics"], responses={**UNAUTHORIZED, **VALIDATION_ERROR})


@router.get("/stats", summary="Overall statistics for your tasks")
def get_stats(user: CurrentUser, session: DatabaseSession) -> StatsResponse:
    """Totals across all of the signed-in user's tasks, with no date window.

    These figures do not depend on a time zone: they are counts and a
    duration, not calendar days.
    """
    summary = service.get_summary(session, user.id)
    return StatsResponse(
        total_tasks=summary.total,
        completed_tasks=summary.completed,
        pending_tasks=summary.pending,
        average_completion_seconds=summary.average_completion_seconds,
        status_distribution=[
            StatusCount(status=status, count=count)
            for status, count in summary.status_counts.items()
        ],
    )


@router.get("/analytics", summary="Completions and distributions for a recent window")
def get_analytics(
    params: Annotated[AnalyticsParams, Query()],
    user: CurrentUser,
    session: DatabaseSession,
    now: Now,
) -> AnalyticsResponse:
    """Figures for the last 7, 30 or 90 days of the signed-in user's tasks.

    "Last N days" is today plus the N - 1 days before it, as whole calendar
    days in the `tz` time zone. Completions are counted by completion date;
    the two distributions cover tasks created in the window, by their
    current status and priority.
    """
    result = service.get_analytics(
        session,
        user.id,
        days=int(params.days),
        timezone=ZoneInfo(params.tz),
        now=now,
    )
    return AnalyticsResponse(
        timezone=params.tz,
        days=int(params.days),
        start_date=result.start_date,
        end_date=result.end_date,
        completions=[
            DailyCompletions(date=day.date, count=day.count)
            for day in result.completions
        ],
        completed_count=result.completed_count,
        created_count=result.created_count,
        status_distribution=[
            StatusCount(status=status, count=count)
            for status, count in result.status_counts.items()
        ],
        priority_distribution=[
            PriorityCount(
                priority=share.priority, count=share.count, percent=share.percent
            )
            for share in result.priority_shares
        ],
    )
