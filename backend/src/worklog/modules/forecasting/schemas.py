"""Query parameters and response body for the forecast."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from worklog.core.dates import DEFAULT_TIMEZONE, TimeZoneName
from worklog.modules.analytics.schemas import TIMEZONE_DESCRIPTION, DailyCompletions
from worklog.modules.forecasting.forecast import ForecastMethod


class ForecastParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tz: TimeZoneName = Field(default=DEFAULT_TIMEZONE, description=TIMEZONE_DESCRIPTION)


class DailyPrediction(BaseModel):
    date: date
    weekday: str = Field(description="English weekday name.", examples=["Tuesday"])
    predicted: float = Field(
        description="Expected completions. An average, so usually not a whole number."
    )


class ForecastResponse(BaseModel):
    timezone: str = Field(description="The zone the days below are counted in.")
    method: ForecastMethod = Field(
        description=(
            "`weekday_average`: each day is the mean for its weekday. "
            "`overall_average`: too little history to compare weekdays, so every "
            "day is the overall daily mean. `insufficient_history`: no forecast."
        )
    )
    history_days: int = Field(description="Number of days in `history`.")
    min_history_days: int = Field(
        description="Complete days of history needed before any forecast is made."
    )
    max_history_days: int = Field(description="Most history ever used.")
    history: list[DailyCompletions] = Field(
        description=(
            "The observations the forecast was calculated from: completions "
            "per complete day, oldest first, ending yesterday, zero days included."
        )
    )
    today: DailyCompletions = Field(
        description=(
            "Completions so far today. Not part of `history` and not used in "
            "the calculation, because the day is not over."
        )
    )
    predictions: list[DailyPrediction] = Field(
        description=(
            "The next seven days, starting tomorrow. Empty when there is no forecast."
        )
    )
    predicted_total: float | None = Field(
        description="Sum of the predictions. Null when there is no forecast."
    )
    daily_average: float | None = Field(
        description="Mean of the predictions. Null when there is no forecast."
    )
