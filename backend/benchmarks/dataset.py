"""Reproducible synthetic users and tasks. Pure: no database, no clock.

The same seed always produces the same dataset, down to every timestamp,
because:

- every user has their own random generator, seeded from the dataset seed
  and the user's position, so adding or removing users changes nobody else;
- "now" is a fixed instant (``ANCHOR_NOW``), not the real clock;
- nothing depends on dictionary order, hash randomisation or the database.

``fingerprint`` condenses a dataset into one hash, so two machines can check
that they benchmarked identical data.

What the data is modelled on
----------------------------
A person adds tasks mostly during working hours, more on some weekdays than
others, and completes most of them some hours or days later, rarely at the
weekend. Concretely, for every user and every day:

1. The number of tasks created is Poisson-distributed around the user's
   daily rate, scaled by that weekday's activity and by slow growth.
2. Each task is created at a working-hours time in the user's time zone.
3. Most tasks are completed after a log-normally distributed delay (many
   within a day, a few after weeks). A completion that lands on a quiet
   weekday is, in proportion to how quiet it is, pushed to the next day.
4. Tasks whose completion would fall after "now", and tasks that are never
   completed, stay open.

It is synthetic. It has the shape of plausible usage, not the irregularity
of real usage: no holidays, no sick days, no change of habits. See the
limitations in docs/forecast-accuracy.md.
"""

import hashlib
import math
import random
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from worklog.core.dates import local_date

# The instant the dataset is generated "at": Tuesday 1 December 2026,
# 17:00 UTC (12:00 in Toronto). The benchmark server's clock is pinned to
# the same instant, so the forecast always sees the same history.
ANCHOR_NOW = datetime(2026, 12, 1, 17, 0, tzinfo=UTC)

DEFAULT_SEED = 20261207
DEFAULT_TIMEZONE = "America/Toronto"

# Relative activity on Monday to Sunday.
OFFICE_WEEK = (1.0, 1.0, 1.0, 1.0, 0.85, 0.12, 0.08)
MILD_WEEK = (1.0, 1.1, 1.0, 0.95, 0.85, 0.6, 0.55)
FLAT_WEEK = (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0)

STATUS_TODO = "todo"
STATUS_IN_PROGRESS = "in-progress"
STATUS_DONE = "done"
PRIORITIES = ("low", "medium", "high")
PRIORITY_WEIGHTS = (0.3, 0.5, 0.2)

_VERBS = ("Review", "Draft", "Fix", "Update", "Plan", "Test", "Document", "Refactor")
_SUBJECTS = (
    "quarterly report",
    "login flow",
    "data import",
    "meeting notes",
    "release checklist",
    "onboarding guide",
    "search results",
    "invoice export",
)


@dataclass(frozen=True)
class UserProfile:
    """How one synthetic user behaves."""

    name: str
    # Mean tasks created per full-activity day, at the start of the period.
    tasks_per_day: float
    # Days of history before ANCHOR_NOW.
    days: int
    weekday_activity: tuple[float, ...] = OFFICE_WEEK
    # Relative change of the daily rate across the period: 1.0 means the
    # rate doubles from the first day to the last, 0 means no trend.
    growth: float = 0.0
    # Share of tasks that are eventually completed.
    completion_rate: float = 0.85
    median_hours_to_complete: float = 20.0
    timezone: str = DEFAULT_TIMEZONE


@dataclass(frozen=True)
class GeneratedUser:
    id: uuid.UUID
    index: int
    email: str
    profile: UserProfile
    created_at: datetime


@dataclass(frozen=True)
class GeneratedTask:
    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    description: str | None
    status: str
    priority: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


def _random_uuid(rng: random.Random) -> uuid.UUID:
    return uuid.UUID(int=rng.getrandbits(128), version=4)


def _poisson(rng: random.Random, mean: float) -> int:
    """A Poisson-distributed count (Knuth's method; fine for small means)."""
    if mean <= 0:
        return 0
    if mean > 500:
        # Far beyond any profile here; the normal approximation is exact
        # enough and avoids exp() underflow.
        return max(0, round(rng.gauss(mean, math.sqrt(mean))))
    limit = math.exp(-mean)
    count = 0
    product = rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def user_rng(seed: int, index: int) -> random.Random:
    # A string seed is hashed with SHA-512 by the random module, which makes
    # the stream independent of PYTHONHASHSEED and the same on every run.
    return random.Random(f"worklog-dataset:{seed}:{index}")


def generate_user(
    profile: UserProfile,
    *,
    seed: int,
    index: int,
    now: datetime = ANCHOR_NOW,
) -> tuple[GeneratedUser, list[GeneratedTask]]:
    """One user and all their tasks, oldest first."""
    rng = user_rng(seed, index)
    timezone = ZoneInfo(profile.timezone)
    today = local_date(now, timezone)
    first_day = today - timedelta(days=profile.days)
    busiest = max(profile.weekday_activity)

    user = GeneratedUser(
        id=_random_uuid(rng),
        index=index,
        email=f"synthetic-{index:05d}@benchmark.invalid",
        profile=profile,
        created_at=datetime.combine(first_day, time(8), tzinfo=timezone).astimezone(
            UTC
        ),
    )

    tasks: list[GeneratedTask] = []
    for offset in range(profile.days + 1):
        day = first_day + timedelta(days=offset)
        progress = offset / profile.days if profile.days else 0.0
        rate = (
            profile.tasks_per_day
            * profile.weekday_activity[day.weekday()]
            * (1.0 + profile.growth * progress)
        )
        for _ in range(_poisson(rng, rate)):
            # Working hours, peaking late morning.
            hour = rng.triangular(8.0, 19.0, 11.0)
            created = (
                datetime.combine(day, time.min, tzinfo=timezone) + timedelta(hours=hour)
            ).astimezone(UTC)
            # Every random draw happens before the "is it in the future"
            # checks, so the stream never depends on ``now``.
            will_complete = rng.random() < profile.completion_rate
            delay_hours = rng.lognormvariate(
                math.log(profile.median_hours_to_complete), 1.2
            )
            deferral_draws = [rng.random() for _ in range(7)]
            open_status = STATUS_IN_PROGRESS if rng.random() < 0.3 else STATUS_TODO
            priority = rng.choices(PRIORITIES, PRIORITY_WEIGHTS)[0]
            title = (
                f"{rng.choice(_VERBS)} {rng.choice(_SUBJECTS)} #{rng.randrange(1000)}"
            )
            description = f"Notes for {title.lower()}." if rng.random() < 0.3 else None
            task_id = _random_uuid(rng)

            if created > now:
                continue

            completed: datetime | None = None
            if will_complete:
                completed = created + timedelta(hours=delay_hours)
                # Quiet weekdays (the weekend, for most profiles) see fewer
                # completions: the quieter the day, the likelier a
                # completion slips to the next day.
                for draw in deferral_draws:
                    weekday = local_date(completed, timezone).weekday()
                    if draw < profile.weekday_activity[weekday] / busiest:
                        break
                    completed += timedelta(days=1)
                if completed > now:
                    # Not finished yet as of "now": still being worked on.
                    completed = None
                    open_status = STATUS_IN_PROGRESS

            tasks.append(
                GeneratedTask(
                    id=task_id,
                    owner_id=user.id,
                    title=title,
                    description=description,
                    status=STATUS_DONE if completed else open_status,
                    priority=priority,
                    created_at=created,
                    updated_at=completed or created,
                    completed_at=completed,
                )
            )
    tasks.sort(key=lambda task: (task.created_at, task.id.int))
    return user, tasks


def generate(
    profiles: Iterable[UserProfile],
    *,
    seed: int = DEFAULT_SEED,
    now: datetime = ANCHOR_NOW,
) -> Iterator[tuple[GeneratedUser, list[GeneratedTask]]]:
    """Each profile's user and tasks, in order. Lazy, to keep memory flat."""
    for index, profile in enumerate(profiles):
        yield generate_user(profile, seed=seed, index=index, now=now)


class Fingerprint:
    """A running SHA-256 over every user and task of a dataset."""

    def __init__(self) -> None:
        self._hash = hashlib.sha256()
        self.users = 0
        self.tasks = 0

    def add(self, user: GeneratedUser, tasks: list[GeneratedTask]) -> None:
        self.users += 1
        self.tasks += len(tasks)
        self._hash.update(f"U|{user.id}|{user.email}\n".encode())
        for task in tasks:
            completed = task.completed_at.isoformat() if task.completed_at else ""
            self._hash.update(
                f"T|{task.id}|{task.title}|{task.status}|{task.priority}|"
                f"{task.created_at.isoformat()}|{completed}\n".encode()
            )

    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def fingerprint(dataset: Iterable[tuple[GeneratedUser, list[GeneratedTask]]]) -> str:
    result = Fingerprint()
    for user, tasks in dataset:
        result.add(user, tasks)
    return result.hexdigest()


def daily_completions(
    tasks: Iterable[GeneratedTask], timezone: ZoneInfo, first: date, last: date
) -> list[int]:
    """Completions on each local day from ``first`` to ``last`` inclusive."""
    counts = [0] * ((last - first).days + 1)
    for task in tasks:
        if task.completed_at is None:
            continue
        offset = (local_date(task.completed_at, timezone) - first).days
        if 0 <= offset < len(counts):
            counts[offset] += 1
    return counts


# --- the performance dataset --------------------------------------------------

# The three users the forecast is timed for. Their sizes differ by roughly
# ten times each, to show how response time grows with the number of tasks
# a user owns.
MEASURED_PROFILES = (
    UserProfile("small", tasks_per_day=2.0, days=365),
    UserProfile("medium", tasks_per_day=9.0, days=730),
    # About 45,000 tasks: far more than one person creates by hand. It
    # stands for a shared or automated account and is the stress case.
    UserProfile("large", tasks_per_day=85.0, days=730),
)

BACKGROUND_USERS = 200


def background_profiles(seed: int, count: int) -> list[UserProfile]:
    """Other people's data, so the table and its indexes have realistic bulk."""
    rng = random.Random(f"worklog-background:{seed}")
    weeks = (OFFICE_WEEK, OFFICE_WEEK, MILD_WEEK, FLAT_WEEK)
    return [
        UserProfile(
            name=f"background-{number:03d}",
            # Most people add a few tasks a day; some add many.
            tasks_per_day=min(25.0, rng.lognormvariate(math.log(2.0), 0.7)),
            days=rng.choice((180, 365, 730)),
            weekday_activity=rng.choice(weeks),
            growth=rng.choice((0.0, 0.0, 0.5)),
            completion_rate=rng.uniform(0.6, 0.95),
        )
        for number in range(count)
    ]


def performance_profiles(
    seed: int = DEFAULT_SEED, background_users: int = BACKGROUND_USERS
) -> list[UserProfile]:
    """The measured users first, then the background users."""
    return [*MEASURED_PROFILES, *background_profiles(seed, background_users)]
