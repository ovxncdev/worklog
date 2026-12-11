import pytest
from benchmarks.stats import mean_absolute_error, percentile, summarize_latencies


def test_percentile_is_nearest_rank():
    values = list(range(1, 101))  # 1..100

    assert percentile(values, 95) == 95
    assert percentile(values, 50) == 50
    assert percentile(values, 100) == 100
    assert percentile(values, 1) == 1


def test_percentile_is_always_a_measured_value_and_ignores_order():
    values = [40.0, 10.0, 30.0, 20.0]

    assert percentile(values, 95) == 40.0
    assert percentile(values, 50) == 20.0
    assert percentile(values, 25) == 10.0


def test_percentile_of_one_value_is_that_value():
    assert percentile([7.5], 95) == 7.5


@pytest.mark.parametrize("percent", [0, -5, 100.1])
def test_percentile_rejects_impossible_percentages(percent):
    with pytest.raises(ValueError, match="percent"):
        percentile([1.0, 2.0], percent)


def test_percentile_of_nothing_is_an_error():
    with pytest.raises(ValueError, match="no values"):
        percentile([], 95)


def test_latency_summary():
    summary = summarize_latencies([10.0, 20.0, 30.0, 40.0, 100.0])

    assert summary == {
        "requests": 5,
        "median_ms": 30.0,
        "p95_ms": 100.0,
        "mean_ms": 40.0,
        "min_ms": 10.0,
        "max_ms": 100.0,
    }


def test_mean_absolute_error_ignores_the_sign():
    assert mean_absolute_error([1.0, -1.0, 2.0, -4.0]) == 2.0
    assert mean_absolute_error([0.0, 0.0]) == 0.0


def test_mean_absolute_error_of_nothing_is_an_error():
    with pytest.raises(ValueError, match="no errors"):
        mean_absolute_error([])
