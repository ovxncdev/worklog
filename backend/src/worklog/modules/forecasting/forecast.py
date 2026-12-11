"""The completion forecast. Pure functions.

No HTTP, no database and no clock. This is the whole forecasting method;
the router and service only fetch data and shape the response.

``forecast_from_daily_counts`` is the method: daily completion counts and
"today" go in, a ``Forecast`` comes out. ``forecast_completions`` is the
original entry point, which first counts the completions per day in Python
from task snapshots. The service normally lets PostgreSQL do that counting
instead (see ``service.py``); both routes end in the same function.

Method
------
1. **Training history.** Completed calendar days only, in the caller's time
   zone: it ends *yesterday*. Today is excluded because it is not over; its
   partial count would drag down the average for its weekday. History
   reaches back at most ``HISTORY_WINDOW_DAYS`` and never before the day the
   user's first task was created (earlier days are not "zero completions",
   they are "not using the product yet").
2. **Zero days count.** Every day in that range is one observation, whether
   or not anything was completed on it.
3. **Weekday average.** When every weekday has at least
   ``MIN_SAMPLES_PER_WEEKDAY`` observations, each future day is predicted as
   the mean completions on that weekday.
4. **Fallback.** With fewer weekday samples, but at least
   ``MIN_HISTORY_DAYS`` of history, every future day is predicted as the
   overall mean completions per day.
5. **Insufficient history.** With less than ``MIN_HISTORY_DAYS``, no
   forecast is produced, and the result says so explicitly.

Predictions cover the ``HORIZON_DAYS`` days starting tomorrow. They are
averages, so usually not whole numbers. No confidence or accuracy figure is
produced: this method does not estimate its own error, and inventing one
would be misleading.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from statistics import fmean
from zoneinfo import ZoneInfo

from worklog.core.dates import local_date
from worklog.modules.analytics.calculations import DailyCount, completions_by_day
from worklog.modules.tasks.service import TaskSnapshot

# Number of future days predicted, starting tomorrow.
HORIZON_DAYS = 7
# At most eight weeks of history are used.
HISTORY_WINDOW_DAYS = 56
# One full week is the least history any forecast is based on.
MIN_HISTORY_DAYS = 7
# Two observations of a weekday before its own average is trusted. Because
# history is a run of consecutive days, every weekday reaches two samples
# exactly when there are 14 or more days of history.
MIN_SAMPLES_PER_WEEKDAY = 2


class ForecastMethod(StrEnum):
    WEEKDAY_AVERAGE = "weekday_average"
    OVERALL_AVERAGE = "overall_average"
    INSUFFICIENT_HISTORY = "insufficient_history"


@dataclass(frozen=True)
class Prediction:
    date: date
    predicted: float


@dataclass(frozen=True)
class Forecast:
    method: ForecastMethod
    # The observations the predictions were calculated from, oldest first,
    # ending yesterday. Empty when the user has no complete day of history.
    history: list[DailyCount]
    # Today so far. Reported for display, never used for training.
    today: DailyCount
    # One entry per future day; empty when history is insufficient.
    predictions: list[Prediction]
    # None, not zero, when there is no forecast.
    predicted_total: float | None
    daily_average: float | None


def training_window(first_task_day: date | None, today: date) -> tuple[date, date]:
    """The first and last day of the training history.

    It ends yesterday and starts ``HISTORY_WINDOW_DAYS`` before today, or on
    the day of the user's first task if that is later. The range is empty
    (first after last) when there is no complete day of history: no tasks
    at all, or a first task created today.
    """
    yesterday = today - timedelta(days=1)
    if first_task_day is None:
        return today, yesterday
    window_start = today - timedelta(days=HISTORY_WINDOW_DAYS)
    return max(first_task_day, window_start), yesterday


def forecast_from_daily_counts(
    history: list[DailyCount], today_count: DailyCount, *, today: date
) -> Forecast:
    """The forecasting method itself, applied to ready-made daily counts.

    ``history`` must be the consecutive days of ``training_window``, oldest
    first, zero days included. How those counts were obtained (in Python or
    in SQL) makes no difference here.
    """
    if len(history) < MIN_HISTORY_DAYS:
        return Forecast(
            method=ForecastMethod.INSUFFICIENT_HISTORY,
            history=history,
            today=today_count,
            predictions=[],
            predicted_total=None,
            daily_average=None,
        )

    # Completions observed on each weekday (Monday is 0).
    by_weekday: dict[int, list[int]] = {weekday: [] for weekday in range(7)}
    for day in history:
        by_weekday[day.date.weekday()].append(day.count)

    enough_weekday_samples = all(
        len(samples) >= MIN_SAMPLES_PER_WEEKDAY for samples in by_weekday.values()
    )
    overall_average = fmean(day.count for day in history)

    future_days = [
        today + timedelta(days=offset) for offset in range(1, HORIZON_DAYS + 1)
    ]
    if enough_weekday_samples:
        method = ForecastMethod.WEEKDAY_AVERAGE
        predictions = [
            Prediction(day, fmean(by_weekday[day.weekday()])) for day in future_days
        ]
    else:
        method = ForecastMethod.OVERALL_AVERAGE
        predictions = [Prediction(day, overall_average) for day in future_days]

    total = sum(prediction.predicted for prediction in predictions)
    return Forecast(
        method=method,
        history=history,
        today=today_count,
        predictions=predictions,
        predicted_total=total,
        daily_average=total / len(predictions),
    )


def forecast_completions(
    tasks: list[TaskSnapshot], *, timezone: ZoneInfo, today: date
) -> Forecast:
    """The forecast, counting completions in Python from task snapshots.

    This is the original implementation, kept as the reference the SQL
    aggregation is tested against and as the "before" case of the
    performance benchmark.
    """
    first_task_day = (
        min(local_date(task.created_at, timezone) for task in tasks) if tasks else None
    )
    first, last = training_window(first_task_day, today)
    history = completions_by_day(tasks, timezone, first, last)
    today_count = completions_by_day(tasks, timezone, today, today)[0]
    return forecast_from_daily_counts(history, today_count, today=today)
