"""Calendar-day arithmetic in a chosen time zone.

Timestamps are stored and compared as absolute instants (UTC). A "day",
though, only exists relative to a time zone: 03:30 UTC on 7 December is
still 6 December in Toronto. Every day-based figure in the API is therefore
computed in one explicit zone, supplied by the client as an IANA name, and
this module is the single place that conversion happens.

Days are handled as ``date`` objects, never as 24-hour spans, so days that
are 23 or 25 hours long because of a clock change need no special case.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, Field

DEFAULT_TIMEZONE = "UTC"
TIMEZONE_NAME_MAX_LENGTH = 64


def _validate_timezone_name(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as error:
        raise ValueError(
            "must be an IANA time zone name, e.g. America/Toronto"
        ) from error
    return name


# A query-parameter type: a string that names a real IANA time zone.
TimeZoneName = Annotated[
    str,
    Field(min_length=1, max_length=TIMEZONE_NAME_MAX_LENGTH),
    AfterValidator(_validate_timezone_name),
]


def local_date(instant: datetime, timezone: ZoneInfo) -> date:
    """The calendar date of an instant, as seen in ``timezone``."""
    if instant.tzinfo is None:
        raise ValueError("naive datetimes are not allowed; pass an aware instant")
    return instant.astimezone(timezone).date()


def date_range(first: date, last: date) -> list[date]:
    """Every date from ``first`` to ``last`` inclusive (empty if reversed)."""
    days = (last - first).days + 1
    return [first + timedelta(days=offset) for offset in range(max(days, 0))]


def count_by_local_date(
    instants: Iterable[datetime], timezone: ZoneInfo
) -> Counter[date]:
    """How many of the instants fall on each local calendar date."""
    return Counter(local_date(instant, timezone) for instant in instants)


def start_of_local_day(day: date, timezone: ZoneInfo) -> datetime:
    """The first instant (in UTC) whose local date is ``day`` or later.

    This is the inverse of ``local_date``: an instant belongs to ``day``
    exactly when it is at or after ``start_of_local_day(day)`` and before
    ``start_of_local_day(day + 1)``.

    Midnight is not always a real, single moment. Where clocks go forward
    at 00:00 the day starts at 01:00; where they go back at 00:00 the hour
    before midnight happens twice and the day starts after the second one;
    and a zone can skip a whole day (Samoa, 30 December 2011), which then
    has no instants at all. Python offers two readings of an ambiguous or
    missing wall-clock time (``fold`` 0 and 1). Both are tried, and the
    earliest one that really falls on ``day`` or later is the answer.
    """
    midnight = datetime.combine(day, time.min, tzinfo=timezone)
    candidates = sorted(midnight.replace(fold=fold).astimezone(UTC) for fold in (0, 1))
    for candidate in candidates:
        if local_date(candidate, timezone) >= day:
            return candidate
    # Unreachable for real time zones: the later reading of local midnight
    # is never before the day it names.
    raise ValueError(f"no start found for {day} in {timezone.key}")


def day_boundaries(first: date, last: date, timezone: ZoneInfo) -> list[datetime]:
    """The instants that separate the days ``first`` to ``last`` inclusive.

    One more entry than there are days: day number ``i`` (counting from 0)
    is every instant from ``boundaries[i]`` up to, not including,
    ``boundaries[i + 1]``. Empty if the range is reversed.
    """
    days = date_range(first, last)
    if not days:
        return []
    return [
        start_of_local_day(day, timezone) for day in [*days, last + timedelta(days=1)]
    ]
