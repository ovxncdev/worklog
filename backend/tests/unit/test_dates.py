from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.factories import TORONTO, UTC_ZONE, at
from worklog.core.dates import (
    TimeZoneName,
    count_by_local_date,
    date_range,
    local_date,
)

timezone_name = TypeAdapter(TimeZoneName)


@pytest.mark.parametrize(
    "name",
    ["UTC", "America/Toronto", "Asia/Kolkata", "Pacific/Auckland", "Europe/London"],
)
def test_real_time_zone_names_are_accepted(name: str):
    assert timezone_name.validate_python(name) == name


@pytest.mark.parametrize(
    "name",
    [
        "",
        "Mars/Olympus",
        "toronto",
        "../../etc/passwd",
        "/etc/localtime",
        "x" * 65,
        "UTC\x00",
    ],
)
def test_invalid_time_zone_names_are_rejected(name: str):
    with pytest.raises(ValidationError):
        timezone_name.validate_python(name)


def test_the_same_instant_is_a_different_date_in_different_zones():
    instant = at(2026, 12, 7, 3, 30)  # 03:30 UTC = 22:30 the previous day in Toronto

    assert local_date(instant, UTC_ZONE) == date(2026, 12, 7)
    assert local_date(instant, TORONTO) == date(2026, 12, 6)
    assert local_date(instant, ZoneInfo("Pacific/Auckland")) == date(2026, 12, 7)


def test_local_midnight_is_the_boundary():
    last_minute = datetime(2026, 12, 6, 23, 59, tzinfo=TORONTO)
    first_minute = datetime(2026, 12, 7, 0, 0, tzinfo=TORONTO)

    assert local_date(last_minute, TORONTO) == date(2026, 12, 6)
    assert local_date(first_minute, TORONTO) == date(2026, 12, 7)


def test_naive_datetimes_are_refused():
    with pytest.raises(ValueError, match="naive"):
        local_date(datetime(2026, 12, 7, 12, 0), TORONTO)  # noqa: DTZ001


def test_date_range_is_inclusive_and_empty_when_reversed():
    assert date_range(date(2026, 2, 27), date(2026, 3, 1)) == [
        date(2026, 2, 27),
        date(2026, 2, 28),
        date(2026, 3, 1),
    ]
    assert date_range(date(2026, 3, 1), date(2026, 3, 1)) == [date(2026, 3, 1)]
    assert date_range(date(2026, 3, 2), date(2026, 3, 1)) == []


def test_date_range_across_clock_changes_has_no_missing_or_repeated_day():
    # Toronto: clocks go forward on 8 March 2026 and back on 1 November 2026.
    spring = date_range(date(2026, 3, 7), date(2026, 3, 9))
    autumn = date_range(date(2026, 10, 31), date(2026, 11, 2))

    assert [day.day for day in spring] == [7, 8, 9]
    assert [day.day for day in autumn] == [31, 1, 2]


def test_count_by_local_date_groups_by_the_zone_given():
    instants = [at(2026, 12, 7, 1), at(2026, 12, 7, 4), at(2026, 12, 7, 6)]

    assert count_by_local_date(instants, UTC_ZONE) == {date(2026, 12, 7): 3}
    assert count_by_local_date(instants, TORONTO) == {
        date(2026, 12, 6): 2,  # 20:00 and 23:00 local
        date(2026, 12, 7): 1,  # 01:00 local
    }
