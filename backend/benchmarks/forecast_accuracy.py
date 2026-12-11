"""Forecast accuracy evaluation: the weekday-average forecast against
simple baselines, on held-out days.

Question answered: on days the forecast has not seen, how far are its
predictions from what actually happened, and is that any better than
simply predicting the recent average?

Method, in short (details and limitations: docs/forecast-accuracy.md):

- Data: daily completion counts of synthetic users (``dataset.py``), with
  several kinds of behaviour, not only the kind that suits the forecast.
- Chronological holdout: the last ``HOLDOUT_DAYS`` days of every series are
  the test period. Nothing is fitted or tuned on them.
- Rolling origin: every day in turn is treated as "today". Each method is
  given only the days before it and predicts the following seven days, the
  same situation as the live API. A forecast is scored only if all seven
  target days lie inside the test period.
- No leakage: a method receives a slice of the series that ends the day
  before "today". It cannot see the target days because they are not in
  what it is handed.
- Error: mean absolute error (MAE) in tasks per day. Days on which nothing
  was completed are ordinary observations and are included.

The forecast under test is the production function
(``worklog.modules.forecasting.forecast.forecast_from_daily_counts``), not
a reimplementation.

Run:

    python -m benchmarks.forecast_accuracy
"""

import argparse
import json
import platform
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from zoneinfo import ZoneInfo

from benchmarks.dataset import (
    ANCHOR_NOW,
    DEFAULT_SEED,
    FLAT_WEEK,
    MILD_WEEK,
    OFFICE_WEEK,
    Fingerprint,
    UserProfile,
    daily_completions,
    generate,
)
from benchmarks.stats import mean_absolute_error
from worklog.core.dates import local_date
from worklog.modules.analytics.calculations import DailyCount
from worklog.modules.forecasting.forecast import (
    HISTORY_WINDOW_DAYS,
    HORIZON_DAYS,
    forecast_from_daily_counts,
)

# Days of history generated per user.
SERIES_DAYS = 365
# The final days of each series, used only for testing.
HOLDOUT_DAYS = 90
# The baseline's window: the mean of the last seven complete days.
MOVING_AVERAGE_DAYS = 7

# A method: (dates before today, counts before today, today) -> seven
# predictions for tomorrow onwards. It is never given anything later.
Method = Callable[[Sequence[date], Sequence[int], date], list[float]]


def weekday_average(
    dates: Sequence[date], counts: Sequence[int], today: date
) -> list[float]:
    """The production forecast, given at most its eight-week window."""
    history = [
        DailyCount(day, count)
        for day, count in zip(
            dates[-HISTORY_WINDOW_DAYS:], counts[-HISTORY_WINDOW_DAYS:], strict=True
        )
    ]
    forecast = forecast_from_daily_counts(history, DailyCount(today, 0), today=today)
    return [prediction.predicted for prediction in forecast.predictions]


def moving_average(days: int) -> Method:
    """Predict every future day as the mean of the last ``days`` days."""

    def method(
        dates: Sequence[date], counts: Sequence[int], today: date
    ) -> list[float]:
        return [fmean(counts[-days:])] * HORIZON_DAYS

    return method


# The forecast, the baseline that was asked for, and one control. The
# control uses the forecast's own eight-week window without splitting it by
# weekday, which separates "knowing the weekday helps" from "a longer
# window helps".
OURS = "weekday_average"
BASELINE = f"moving_average_{MOVING_AVERAGE_DAYS}"
CONTROL = f"moving_average_{HISTORY_WINDOW_DAYS}"
METHODS: dict[str, Method] = {
    OURS: weekday_average,
    BASELINE: moving_average(MOVING_AVERAGE_DAYS),
    CONTROL: moving_average(HISTORY_WINDOW_DAYS),
}
METHOD_LABELS = {
    OURS: "Weekday average (ours)",
    BASELINE: f"{MOVING_AVERAGE_DAYS}-day moving average (baseline)",
    CONTROL: f"{HISTORY_WINDOW_DAYS}-day moving average (control)",
}


@dataclass(frozen=True)
class Scored:
    """One prediction and what really happened."""

    horizon: int  # 1 = tomorrow ... 7
    predicted: float
    actual: int

    @property
    def error(self) -> float:
        return self.predicted - self.actual


def evaluate_series(
    dates: Sequence[date],
    counts: Sequence[int],
    method: Method,
    *,
    holdout_days: int = HOLDOUT_DAYS,
) -> list[Scored]:
    """Score ``method`` on the final ``holdout_days`` of one series.

    Every position ``today`` is tried for which all seven target days
    (``today + 1`` to ``today + 7``) are in the holdout. The method is
    handed ``dates[:today]`` and ``counts[:today]`` only: the days strictly
    before "today". Like the live forecast, it does not use today itself.
    """
    if len(dates) != len(counts):
        raise ValueError("dates and counts differ in length")
    holdout_start = len(counts) - holdout_days
    if holdout_start < HISTORY_WINDOW_DAYS:
        raise ValueError("series too short for a full training window")

    scored: list[Scored] = []
    # First origin: tomorrow is the first holdout day. Last origin: the
    # seventh day ahead is the last day of the series.
    for today in range(holdout_start - 1, len(counts) - HORIZON_DAYS):
        predictions = method(dates[:today], counts[:today], dates[today])
        if len(predictions) != HORIZON_DAYS:
            raise ValueError("a method must return one prediction per horizon day")
        for offset, predicted in enumerate(predictions, start=1):
            scored.append(Scored(offset, predicted, counts[today + offset]))
    return scored


# --- the evaluation dataset ---------------------------------------------------

USERS_PER_GROUP = 25


@dataclass(frozen=True)
class Group:
    key: str
    description: str
    weekday_activity: tuple[float, ...]
    growth: float
    rates: tuple[float, float]  # lowest and highest tasks per day in the group


# Deliberately not only the easy case. "steady" has no weekday pattern at
# all, and "growing" has a trend the forecast does not model.
GROUPS = (
    Group(
        "office_week",
        "Strong weekly pattern, quiet weekends",
        OFFICE_WEEK,
        0.0,
        (1.0, 8.0),
    ),
    Group("mild_week", "Mild weekly pattern", MILD_WEEK, 0.0, (1.0, 8.0)),
    Group("steady", "No weekly pattern", FLAT_WEEK, 0.0, (1.0, 8.0)),
    Group(
        "growing",
        "Weekly pattern, activity doubling over the year",
        OFFICE_WEEK,
        1.0,
        (1.0, 8.0),
    ),
    Group(
        "sparse", "Weekly pattern, under one task a day", OFFICE_WEEK, 0.0, (0.15, 0.8)
    ),
)


def evaluation_profiles(
    users_per_group: int = USERS_PER_GROUP,
) -> list[tuple[Group, UserProfile]]:
    profiles = []
    for group in GROUPS:
        low, high = group.rates
        for number in range(users_per_group):
            # Rates spread evenly across the group's range.
            share = number / (users_per_group - 1) if users_per_group > 1 else 0.5
            profiles.append(
                (
                    group,
                    UserProfile(
                        name=f"{group.key}-{number:02d}",
                        tasks_per_day=low + (high - low) * share,
                        days=SERIES_DAYS,
                        weekday_activity=group.weekday_activity,
                        growth=group.growth,
                    ),
                )
            )
    return profiles


# --- running and reporting ----------------------------------------------------


def _summary(scored: Sequence[Scored]) -> dict[str, float | int]:
    return {
        "mae": mean_absolute_error([item.error for item in scored]),
        "predictions": len(scored),
    }


def run_evaluation(seed: int, users_per_group: int, holdout_days: int) -> dict:
    grouped = evaluation_profiles(users_per_group)
    fingerprint = Fingerprint()
    # scored[method][group] -> every scored prediction
    scored: dict[str, dict[str, list[Scored]]] = {
        name: {group.key: [] for group in GROUPS} for name in METHODS
    }
    per_user_mae: dict[str, list[float]] = {name: [] for name in METHODS}
    actual_days = 0
    zero_days = 0
    actual_total = 0

    dataset = generate([profile for _, profile in grouped], seed=seed)
    for (group, profile), (user, tasks) in zip(grouped, dataset, strict=True):
        fingerprint.add(user, tasks)
        zone = ZoneInfo(profile.timezone)
        # The anchor day itself is unfinished, so the series ends the day
        # before it.
        last = local_date(ANCHOR_NOW, zone) - timedelta(days=1)
        first = last - timedelta(days=SERIES_DAYS - 1)
        dates = [first + timedelta(days=offset) for offset in range(SERIES_DAYS)]
        counts = daily_completions(tasks, zone, first, last)

        holdout = counts[-holdout_days:]
        actual_days += len(holdout)
        zero_days += sum(1 for count in holdout if count == 0)
        actual_total += sum(holdout)

        for name, method in METHODS.items():
            results = evaluate_series(dates, counts, method, holdout_days=holdout_days)
            scored[name][group.key].extend(results)
            per_user_mae[name].append(
                mean_absolute_error([item.error for item in results])
            )

    def everything(name: str) -> list[Scored]:
        return [item for items in scored[name].values() for item in items]

    users = len(grouped)
    methods = {}
    for name in METHODS:
        all_scored = everything(name)
        methods[name] = {
            "overall": _summary(all_scored),
            "by_group": {
                group.key: _summary(scored[name][group.key]) for group in GROUPS
            },
            "by_horizon": {
                str(horizon): _summary(
                    [item for item in all_scored if item.horizon == horizon]
                )
                for horizon in range(1, HORIZON_DAYS + 1)
            },
            "zero_days": _summary([item for item in all_scored if item.actual == 0]),
            "non_zero_days": _summary(
                [item for item in all_scored if item.actual != 0]
            ),
        }

    def users_where_ours_is_lower(other: str) -> int:
        return sum(
            1
            for ours, theirs in zip(
                per_user_mae[OURS], per_user_mae[other], strict=True
            )
            if ours < theirs
        )

    return {
        "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "parameters": {
            "seed": seed,
            "users_per_group": users_per_group,
            "users": users,
            "series_days": SERIES_DAYS,
            "holdout_days": holdout_days,
            "horizon_days": HORIZON_DAYS,
            "forecast_origins_per_user": holdout_days - HORIZON_DAYS + 1,
            "training_window_days": HISTORY_WINDOW_DAYS,
        },
        "dataset": {
            "fingerprint": fingerprint.hexdigest(),
            "tasks": fingerprint.tasks,
            "holdout_user_days": actual_days,
            "holdout_zero_days": zero_days,
            "holdout_mean_completions_per_day": actual_total / actual_days,
        },
        "groups": {group.key: group.description for group in GROUPS},
        "methods": methods,
        "users_where_weekday_average_has_lower_mae": {
            other: users_where_ours_is_lower(other) for other in (BASELINE, CONTROL)
        },
    }


def render_markdown(result: dict) -> str:
    parameters = result["parameters"]
    dataset = result["dataset"]
    methods = result["methods"]
    lines: list[str] = []
    add = lines.append

    add("# Forecast accuracy: measured results")
    add("")
    add(
        "Generated by `python -m benchmarks.forecast_accuracy`. Do not edit by "
        "hand: rerun the evaluation instead. Method and limitations: "
        "[../forecast-accuracy.md](../forecast-accuracy.md)."
    )
    add("")
    add(f"- Evaluated at: {result['evaluated_at']} (Python {result['python']})")
    add(
        f"- Data: synthetic, seed {parameters['seed']}, {parameters['users']} users "
        f"in {len(result['groups'])} groups, {dataset['tasks']:,} tasks, "
        f"fingerprint `{dataset['fingerprint']}`"
    )
    add(
        f"- Holdout: the last {parameters['holdout_days']} of "
        f"{parameters['series_days']} days per user; "
        f"{parameters['forecast_origins_per_user']} forecasts per user, each of "
        f"{parameters['horizon_days']} days"
    )
    zero_share = dataset["holdout_zero_days"] / dataset["holdout_user_days"]
    add(
        f"- Holdout days: {dataset['holdout_user_days']:,} user-days, of which "
        f"{dataset['holdout_zero_days']:,} ({zero_share:.1%}) had no completions; "
        f"mean {dataset['holdout_mean_completions_per_day']:.2f} completions per day"
    )
    add("")
    add(
        "MAE is the mean absolute error in tasks per day: lower is better. "
        "These figures describe this synthetic dataset only."
    )

    def table(title: str, key: str, rows: dict[str, str]) -> None:
        add("")
        add(f"## {title}")
        add("")
        add(
            "| | "
            + " | ".join(METHOD_LABELS[name] for name in METHODS)
            + " | Predictions |"
        )
        add("| --- | " + " | ".join("---:" for _ in METHODS) + " | ---: |")
        for row_key, label in rows.items():
            cells = [f"{methods[name][key][row_key]['mae']:.3f}" for name in METHODS]
            count = methods[OURS][key][row_key]["predictions"]
            add(f"| {label} | " + " | ".join(cells) + f" | {count:,} |")

    add("")
    add("## Overall")
    add("")
    add("| Method | MAE | Predictions |")
    add("| --- | ---: | ---: |")
    for name in METHODS:
        overall = methods[name]["overall"]
        label, mae, count = METHOD_LABELS[name], overall["mae"], overall["predictions"]
        add(f"| {label} | {mae:.3f} | {count:,} |")

    table("By kind of user", "by_group", result["groups"])
    table(
        "By days ahead",
        "by_horizon",
        {
            str(h): f"{h} day{'s' if h > 1 else ''} ahead"
            for h in range(1, parameters["horizon_days"] + 1)
        },
    )

    add("")
    add("## Zero-completion days")
    add("")
    add(
        "| Actual value | "
        + " | ".join(METHOD_LABELS[name] for name in METHODS)
        + " | Predictions |"
    )
    add("| --- | " + " | ".join("---:" for _ in METHODS) + " | ---: |")
    for key, label in (
        ("zero_days", "Zero completions"),
        ("non_zero_days", "One or more"),
    ):
        cells = [f"{methods[name][key]['mae']:.3f}" for name in METHODS]
        add(
            f"| {label} | "
            + " | ".join(cells)
            + f" | {methods[OURS][key]['predictions']:,} |"
        )

    wins = result["users_where_weekday_average_has_lower_mae"]
    add("")
    add("## Per user")
    add("")
    add(
        f"Of {parameters['users']} users, the weekday average had a lower MAE than "
        f"the {MOVING_AVERAGE_DAYS}-day moving average for {wins[BASELINE]}, and lower "
        f"than the {HISTORY_WINDOW_DAYS}-day moving average for {wins[CONTROL]}."
    )
    add("")
    return "\n".join(lines)


def run(arguments: argparse.Namespace) -> int:
    result = run_evaluation(
        arguments.seed, arguments.users_per_group, arguments.holdout_days
    )
    markdown = render_markdown(result)
    output = Path(arguments.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "forecast-accuracy.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    (output / "forecast-accuracy.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Written to {output}/forecast-accuracy.md and .json")
    return 0


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--users-per-group", type=int, default=USERS_PER_GROUP)
    parser.add_argument("--holdout-days", type=int, default=HOLDOUT_DAYS)
    parser.add_argument("--output-dir", default="/results")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_arguments()))
