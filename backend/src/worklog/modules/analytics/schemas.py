"""Query parameters and response bodies for statistics and analytics."""

from datetime import date
from enum import IntEnum

from pydantic import BaseModel, ConfigDict, Field

from worklog.core.dates import DEFAULT_TIMEZONE, TimeZoneName
from worklog.modules.tasks.models import TaskPriority, TaskStatus

TIMEZONE_DESCRIPTION = (
    "IANA time zone that calendar days are counted in, e.g. `America/Toronto`. "
    "Send the browser's zone so days match what the user sees. Defaults to UTC."
)


class WindowDays(IntEnum):
    WEEK = 7
    MONTH = 30
    QUARTER = 90


class StatusCount(BaseModel):
    status: TaskStatus
    count: int


class StatsResponse(BaseModel):
    total_tasks: int
    completed_tasks: int = Field(description="Tasks whose status is `done`.")
    pending_tasks: int = Field(
        description="Tasks that are not done: `todo` plus `in-progress`."
    )
    average_completion_seconds: float | None = Field(
        description=(
            "Mean time from creation to completion over completed tasks, in "
            "seconds. Null when no task has been completed."
        )
    )
    status_distribution: list[StatusCount] = Field(
        description="All tasks by current status, in workflow order, zeros included."
    )


class AnalyticsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: WindowDays = Field(
        default=WindowDays.MONTH,
        description="Length of the window in days: 7, 30 or 90. It ends today.",
    )
    tz: TimeZoneName = Field(default=DEFAULT_TIMEZONE, description=TIMEZONE_DESCRIPTION)


class DailyCompletions(BaseModel):
    date: date
    count: int


class PriorityCount(BaseModel):
    priority: TaskPriority
    count: int
    percent: float = Field(
        description="Share of the tasks created in the window, 0 to 100."
    )


class AnalyticsResponse(BaseModel):
    timezone: str = Field(description="The zone the days below are counted in.")
    days: int
    start_date: date = Field(description="First day of the window (inclusive).")
    end_date: date = Field(description="Last day of the window: today in `timezone`.")
    completions: list[DailyCompletions] = Field(
        description=(
            "Tasks completed on each day of the window, by completion date. "
            "Exactly `days` entries, oldest first, zero days included."
        )
    )
    completed_count: int = Field(description="Sum of `completions`.")
    created_count: int = Field(
        description="Tasks created in the window; the basis of both distributions."
    )
    status_distribution: list[StatusCount] = Field(
        description="Tasks created in the window, by current status."
    )
    priority_distribution: list[PriorityCount] = Field(
        description="Tasks created in the window, by priority, highest first."
    )
