"""HTTP layer for the forecast. The method itself is in ``forecast.py``."""

from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from worklog.api.errors import UNAUTHORIZED, VALIDATION_ERROR
from worklog.core.clock import Now
from worklog.modules.analytics.schemas import DailyCompletions
from worklog.modules.auth.dependencies import (
    AppSettings,
    CurrentUser,
    DatabaseSession,
)
from worklog.modules.forecasting import service
from worklog.modules.forecasting.forecast import (
    HISTORY_WINDOW_DAYS,
    MIN_HISTORY_DAYS,
)
from worklog.modules.forecasting.schemas import (
    DailyPrediction,
    ForecastParams,
    ForecastResponse,
)

router = APIRouter(tags=["forecast"], responses={**UNAUTHORIZED, **VALIDATION_ERROR})


@router.get("/forecast", summary="Expected task completions for the next seven days")
def get_forecast(
    params: Annotated[ForecastParams, Query()],
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
    now: Now,
) -> ForecastResponse:
    """A seven-day completion forecast for the signed-in user.

    Each of the next seven days (starting tomorrow) is predicted as the
    average number of tasks completed on that weekday, using up to eight
    weeks of complete days ending yesterday. With under two weeks of
    history the overall daily average is used instead, and with under one
    week no forecast is made (`method` is `insufficient_history`).

    This is a simple average, not a statistical model. It reports no
    confidence or accuracy figure because it does not compute one.
    """
    forecast = service.get_forecast(
        session,
        user.id,
        timezone=ZoneInfo(params.tz),
        now=now,
        aggregation=settings.forecast_aggregation,
    )
    return ForecastResponse(
        timezone=params.tz,
        method=forecast.method,
        history_days=len(forecast.history),
        min_history_days=MIN_HISTORY_DAYS,
        max_history_days=HISTORY_WINDOW_DAYS,
        history=[
            DailyCompletions(date=day.date, count=day.count) for day in forecast.history
        ],
        today=DailyCompletions(date=forecast.today.date, count=forecast.today.count),
        predictions=[
            DailyPrediction(
                date=prediction.date,
                weekday=prediction.date.strftime("%A"),
                predicted=prediction.predicted,
            )
            for prediction in forecast.predictions
        ],
        predicted_total=forecast.predicted_total,
        daily_average=forecast.daily_average,
    )
