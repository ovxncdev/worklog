"""Where a local calendar day starts and ends, as absolute instants.

The SQL aggregation counts completions between these instants, so they
must agree exactly with ``local_date``, which the Python aggregation uses,
including on days when midnight does not behave.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from worklog.core.dates import day_boundaries, local_date, start_of_local_day

TORONTO = ZoneInfo("America/Toronto")


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_an_ordinary_day_starts_at_local_midnight():
    # Toronto is UTC-5 in December.
    assert start_of_local_day(date(2026, 12, 7), TORONTO) == utc(2026, 12, 7, 5)
    assert start_of_local_day(date(2026, 12, 7), ZoneInfo("UTC")) == utc(2026, 12, 7)


def test_the_result_is_in_utc():
    assert start_of_local_day(date(2026, 12, 7), TORONTO).tzinfo is UTC


def test_days_with_a_clock_change_are_23_and_25_hours_long():
    spring = day_boundaries(date(2026, 3, 8), date(2026, 3, 8), TORONTO)
    autumn = day_boundaries(date(2026, 11, 1), date(2026, 11, 1), TORONTO)

    assert spring[1] - spring[0] == timedelta(hours=23)
    assert autumn[1] - autumn[0] == timedelta(hours=25)


def test_a_day_whose_midnight_is_skipped_starts_at_one_oclock():
    # Cuba moves its clocks forward at 00:00, so 8 March 2026 has no
    # midnight: 23:59:59 on the 7th is followed by 01:00 on the 8th.
    havana = ZoneInfo("America/Havana")

    start = start_of_local_day(date(2026, 3, 8), havana)

    assert start.astimezone(havana).hour == 1
    assert local_date(start, havana) == date(2026, 3, 8)
    assert local_date(start - timedelta(microseconds=1), havana) == date(2026, 3, 7)


def test_a_day_after_a_repeated_hour_before_midnight_starts_after_it():
    # Brazil used to move its clocks back at 00:00 to 23:00, so the last
    # hour of 17 February 2018 happened twice. The 18th starts only after
    # the second time.
    sao_paulo = ZoneInfo("America/Sao_Paulo")

    start = start_of_local_day(date(2018, 2, 18), sao_paulo)

    assert local_date(start, sao_paulo) == date(2018, 2, 18)
    before = start - timedelta(microseconds=1)
    assert local_date(before, sao_paulo) == date(2018, 2, 17)
    # An hour and a half earlier it is still the 17th, for the first time.
    assert local_date(start - timedelta(minutes=90), sao_paulo) == date(2018, 2, 17)


def test_a_day_that_never_happened_is_empty():
    # Samoa crossed the date line by skipping 30 December 2011 entirely.
    apia = ZoneInfo("Pacific/Apia")

    boundaries = day_boundaries(date(2011, 12, 29), date(2011, 12, 31), apia)

    assert boundaries[1] == boundaries[2]  # the 30th has no instants
    assert local_date(boundaries[1], apia) == date(2011, 12, 31)
    assert local_date(boundaries[1] - timedelta(seconds=1), apia) == date(2011, 12, 29)


def test_day_boundaries_has_one_more_entry_than_days_and_is_ascending():
    boundaries = day_boundaries(date(2026, 10, 1), date(2026, 11, 30), TORONTO)

    assert len(boundaries) == 61 + 1
    assert boundaries == sorted(boundaries)


def test_day_boundaries_is_empty_for_a_reversed_range():
    assert day_boundaries(date(2026, 12, 7), date(2026, 12, 6), TORONTO) == []


@pytest.mark.parametrize(
    ("zone_name", "first"),
    [
        ("UTC", date(2026, 11, 20)),
        ("America/Toronto", date(2026, 3, 1)),  # spring forward
        ("America/Toronto", date(2026, 10, 25)),  # fall back
        ("America/Havana", date(2026, 3, 1)),  # midnight skipped
        ("America/Sao_Paulo", date(2018, 2, 10)),  # hour before midnight repeated
        ("America/Sao_Paulo", date(2018, 10, 28)),  # midnight skipped
        ("Pacific/Apia", date(2011, 12, 24)),  # a whole day skipped
        ("Australia/Lord_Howe", date(2026, 3, 29)),  # half-hour clock change
        ("Asia/Kolkata", date(2026, 6, 1)),  # +05:30
        ("Asia/Kathmandu", date(2026, 6, 1)),  # +05:45
        ("Pacific/Kiritimati", date(2026, 6, 1)),  # +14:00
        ("Africa/Cairo", date(2026, 4, 20)),  # midnight skipped
        ("Asia/Beirut", date(2026, 3, 22)),  # midnight skipped
    ],
)
def test_boundaries_place_every_instant_on_the_day_local_date_says(
    zone_name: str, first: date
):
    """The property the SQL aggregation depends on.

    Two weeks around each awkward date are sampled every 7 minutes. For
    every instant, the interval it falls in must be the day ``local_date``
    reports for it.
    """
    zone = ZoneInfo(zone_name)
    last = first + timedelta(days=13)
    boundaries = day_boundaries(first, last, zone)

    instant = boundaries[0] - timedelta(hours=30)
    end = boundaries[-1] + timedelta(hours=30)
    while instant < end:
        # The same rule PostgreSQL's width_bucket applies: the number of
        # boundaries at or before the instant.
        bucket = sum(1 for boundary in boundaries if boundary <= instant)
        expected = (local_date(instant, zone) - first).days + 1
        expected = min(max(expected, 0), len(boundaries))
        assert bucket == expected, (zone_name, instant)
        instant += timedelta(minutes=7)
