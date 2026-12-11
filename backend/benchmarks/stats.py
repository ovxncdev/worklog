"""Small statistics helpers. Pure functions."""

import math
from collections.abc import Sequence
from statistics import fmean, median


def percentile(values: Sequence[float], percent: float) -> float:
    """The nearest-rank percentile: the smallest value that at least
    ``percent`` per cent of the values are less than or equal to.

    Always one of the measured values, never an interpolation.
    """
    if not values:
        raise ValueError("percentile of no values")
    if not 0 < percent <= 100:
        raise ValueError("percent must be above 0 and at most 100")
    ordered = sorted(values)
    rank = math.ceil(percent / 100 * len(ordered))
    return ordered[rank - 1]


def summarize_latencies(milliseconds: Sequence[float]) -> dict[str, float | int]:
    return {
        "requests": len(milliseconds),
        "median_ms": median(milliseconds),
        "p95_ms": percentile(milliseconds, 95),
        "mean_ms": fmean(milliseconds),
        "min_ms": min(milliseconds),
        "max_ms": max(milliseconds),
    }


def mean_absolute_error(errors: Sequence[float]) -> float:
    """Mean of the absolute values of ``errors`` (prediction minus actual)."""
    if not errors:
        raise ValueError("mean absolute error of no errors")
    return fmean(abs(error) for error in errors)
