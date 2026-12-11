"""The current time, as a dependency.

Anything that depends on "now" (which day is today, what the next seven
days are) takes it from here instead of calling ``datetime.now`` itself, so
tests can pin the clock to an exact instant.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends


def get_now() -> datetime:
    """The current instant, timezone-aware, in UTC."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(get_now)]
