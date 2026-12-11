"""The accuracy evaluation itself: holdout, leakage, baselines, MAE."""

from datetime import date, timedelta

import pytest
from benchmarks.forecast_accuracy import (
    BASELINE,
    CONTROL,
    GROUPS,
    METHODS,
    OURS,
    evaluate_series,
    evaluation_profiles,
    moving_average,
    render_markdown,
    run_evaluation,
    weekday_average,
)
from benchmarks.stats import mean_absolute_error

from tests.unit.factories import UTC_ZONE, at, done_task
from worklog.modules.forecasting.forecast import (
    HISTORY_WINDOW_DAYS,
    HORIZON_DAYS,
    forecast_completions,
)

FIRST = date(2026, 1, 5)  # a Monday


def series(counts: list[int]) -> tuple[list[date], list[int]]:
    return [FIRST + timedelta(days=offset) for offset in range(len(counts))], counts


def weekly(pattern: list[int], weeks: int) -> tuple[list[date], list[int]]:
    return series(pattern * weeks)


def test_every_origin_with_seven_targets_in_the_holdout_is_scored():
    dates, counts = series([1] * 120)

    scored = evaluate_series(dates, counts, moving_average(7), holdout_days=30)

    # Origins: "today" from the day before the holdout to 7 days before
    # the end. 30 - 7 + 1 = 24 forecasts of 7 days each.
    assert len(scored) == 24 * HORIZON_DAYS
    assert {item.horizon for item in scored} == set(range(1, 8))


def test_only_holdout_days_are_ever_used_as_targets():
    # Before the holdout every day is 0; in the holdout every day is 9.
    # If any target came from before the holdout, some actual would be 0.
    dates, counts = series([0] * 100 + [9] * 30)

    scored = evaluate_series(dates, counts, moving_average(7), holdout_days=30)

    assert {item.actual for item in scored} == {9}


def test_a_method_is_never_handed_today_or_anything_after_it():
    dates, counts = series(list(range(130)))
    seen: list[tuple[int, date]] = []

    def spy(history_dates, history_counts, today):
        assert len(history_dates) == len(history_counts)
        # Counts equal their position, so the largest count seen is the
        # index of the last day handed over.
        assert history_dates[-1] == today - timedelta(days=1)
        assert max(history_counts) == (today - FIRST).days - 1
        seen.append((len(history_counts), today))
        return [0.0] * HORIZON_DAYS

    evaluate_series(dates, counts, spy, holdout_days=30)

    assert len(seen) == 24


@pytest.mark.parametrize("name", list(METHODS))
def test_predictions_do_not_change_when_the_future_changes(name: str):
    """Leak test: rewrite the series from one day on. Every forecast made
    on or before that day must be untouched; only what it is scored
    against, and later forecasts, may change."""
    dates, counts = weekly([5, 4, 6, 3, 2, 0, 1], 20)  # 140 days
    changed_from = 125
    tampered = counts[:changed_from] + [1000] * (len(counts) - changed_from)
    method = METHODS[name]

    honest = evaluate_series(dates, counts, method, holdout_days=30)
    cheated = evaluate_series(dates, tampered, method, holdout_days=30)

    # holdout_days=30 of 140: "today" runs from index 109 to 132.
    for position, today in enumerate(range(109, 133)):
        scores = slice(position * HORIZON_DAYS, (position + 1) * HORIZON_DAYS)
        honest_predictions = [item.predicted for item in honest[scores]]
        cheated_predictions = [item.predicted for item in cheated[scores]]
        if today <= changed_from:
            assert honest_predictions == cheated_predictions, today
        else:
            assert honest_predictions != cheated_predictions, today
    # The targets, on the other hand, are read from the changed days.
    assert cheated[-1].actual == 1000


def test_a_perfectly_weekly_series_is_forecast_exactly_by_the_weekday_average():
    dates, counts = weekly([5, 4, 6, 3, 2, 0, 0], 20)

    ours = evaluate_series(dates, counts, weekday_average, holdout_days=42)
    baseline = evaluate_series(dates, counts, moving_average(7), holdout_days=42)

    assert mean_absolute_error([item.error for item in ours]) == pytest.approx(0)
    # The moving average predicts the weekly mean (20 / 7) every day.
    assert {round(item.predicted, 6) for item in baseline} == {round(20 / 7, 6)}
    assert mean_absolute_error([item.error for item in baseline]) > 1


def test_zero_days_are_scored_like_any_other_day():
    dates, counts = weekly([3, 3, 3, 3, 3, 0, 0], 20)

    scored = evaluate_series(dates, counts, moving_average(7), holdout_days=28)

    zero_targets = [item for item in scored if item.actual == 0]
    assert len(zero_targets) == len(scored) * 2 // 7
    # The moving average predicts 15 / 7 on days when nothing happened.
    assert all(item.error == pytest.approx(15 / 7) for item in zero_targets)


def test_an_all_zero_series_is_evaluated_not_skipped():
    dates, counts = series([0] * 120)

    scored = evaluate_series(dates, counts, weekday_average, holdout_days=30)

    assert len(scored) == 24 * HORIZON_DAYS
    assert mean_absolute_error([item.error for item in scored]) == 0


def test_moving_average_uses_exactly_the_last_n_days():
    dates, counts = series([100] * 50 + [1, 2, 3, 4, 5, 6, 7])

    assert moving_average(7)(dates, counts, dates[-1] + timedelta(days=1)) == [4.0] * 7
    assert moving_average(3)(dates, counts, dates[-1] + timedelta(days=1)) == [6.0] * 7


def test_the_evaluated_forecast_is_the_production_forecast():
    # Build real task snapshots for 80 days, and check the evaluation's
    # "weekday_average" returns what the production entry point returns.
    counts = [(offset * 5 + 3) % 7 for offset in range(80)]
    dates = [FIRST + timedelta(days=offset) for offset in range(80)]
    tasks = [
        done_task(at(day.year, day.month, day.day, 9 + number % 8))
        for day, count in zip(dates, counts, strict=True)
        for number in range(count)
    ]
    today = dates[-1] + timedelta(days=1)

    production = forecast_completions(tasks, timezone=UTC_ZONE, today=today)

    assert weekday_average(dates, counts, today) == [
        prediction.predicted for prediction in production.predictions
    ]
    assert len(production.history) == HISTORY_WINDOW_DAYS


def test_too_short_a_series_is_refused():
    dates, counts = series([1] * 100)

    with pytest.raises(ValueError, match="too short"):
        evaluate_series(dates, counts, weekday_average, holdout_days=60)


def test_the_evaluation_includes_users_the_forecast_is_not_designed_for():
    keys = {group.key for group in GROUPS}

    assert {"steady", "growing", "sparse"} <= keys
    assert len(evaluation_profiles(3)) == 3 * len(GROUPS)


def test_a_small_evaluation_runs_end_to_end_and_is_reproducible():
    first = run_evaluation(seed=11, users_per_group=2, holdout_days=30)
    second = run_evaluation(seed=11, users_per_group=2, holdout_days=30)

    first.pop("evaluated_at")
    second.pop("evaluated_at")
    assert first == second

    assert set(first["methods"]) == {OURS, BASELINE, CONTROL}
    predictions = 2 * len(GROUPS) * 24 * HORIZON_DAYS
    for method in first["methods"].values():
        assert method["overall"]["predictions"] == predictions
        assert method["overall"]["mae"] >= 0
        assert (
            method["zero_days"]["predictions"] + method["non_zero_days"]["predictions"]
            == predictions
        )
    assert first["dataset"]["holdout_user_days"] == 2 * len(GROUPS) * 30
    assert first["dataset"]["holdout_zero_days"] > 0

    first["evaluated_at"] = "test"
    report = render_markdown(first)
    assert "Weekday average (ours)" in report
    assert "Zero-completion days" in report
