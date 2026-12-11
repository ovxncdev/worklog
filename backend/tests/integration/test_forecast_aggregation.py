"""The SQL aggregation returns exactly what the Python aggregation returns.

M5 moved the forecast's daily counting into PostgreSQL. The original
implementation is kept, and these tests hold the two against each other on
generated data, awkward time zones and boundary instants. If they ever
disagree, the optimisation has changed the forecast, which it must not.
"""

import random
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from benchmarks import database as benchmark_database
from benchmarks.dataset import ANCHOR_NOW, UserProfile, generate
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from tests.integration.analytics_helpers import (
    FORECAST,
    NOW,
    add_done,
    add_task,
    client_at,
)
from tests.integration.task_helpers import Account, make_account
from worklog.core.config import Settings
from worklog.core.dates import day_boundaries, local_date, start_of_local_day
from worklog.models import Task, User
from worklog.modules.auth.security import dummy_password_hash
from worklog.modules.forecasting import service as forecast_service
from worklog.modules.forecasting.forecast import ForecastMethod
from worklog.modules.tasks import repository
from worklog.modules.tasks.models import TaskStatus

pytestmark = pytest.mark.integration

ZONES = [
    "UTC",
    "America/Toronto",
    "Asia/Kolkata",
    "Pacific/Auckland",
    "Pacific/Kiritimati",
    "Pacific/Honolulu",
    "Australia/Lord_Howe",
]


def make_user(session: Session) -> uuid.UUID:
    user = User(
        email=f"user-{uuid.uuid4().hex}@example.com",
        password_hash=dummy_password_hash(),
    )
    session.add(user)
    session.flush()
    return user.id


def insert_task(
    session: Session,
    owner_id: uuid.UUID,
    *,
    created: datetime,
    completed: datetime | None = None,
) -> None:
    session.add(
        Task(
            owner_id=owner_id,
            title="Task",
            status=TaskStatus.DONE if completed else TaskStatus.TODO,
            created_at=created,
            updated_at=completed or created,
            completed_at=completed,
        )
    )


def both(session: Session, owner_id: uuid.UUID, zone: str, now: datetime):
    session.flush()
    arguments = {"timezone": ZoneInfo(zone), "now": now}
    return (
        forecast_service.get_forecast(
            session, owner_id, aggregation="python", **arguments
        ),
        forecast_service.get_forecast(
            session, owner_id, aggregation="sql", **arguments
        ),
    )


def random_history(
    session: Session, owner_id: uuid.UUID, rng: random.Random, now: datetime, days: int
) -> None:
    """Tasks scattered over ``days`` days, at any time of day or night."""
    for _ in range(rng.randrange(40, 160)):
        created = now - timedelta(minutes=rng.randrange(days * 24 * 60))
        completed = None
        if rng.random() < 0.75:
            completed = min(
                created + timedelta(minutes=rng.randrange(6 * 24 * 60)), now
            )
        insert_task(session, owner_id, created=created, completed=completed)


@pytest.mark.parametrize("zone", ZONES)
@pytest.mark.parametrize("seed", range(4))
def test_random_histories_give_identical_forecasts(
    db_session: Session, zone: str, seed: int
):
    rng = random.Random(f"{zone}:{seed}")
    owner_id = make_user(db_session)
    # From a few days of history to well beyond the eight-week window.
    random_history(
        db_session, owner_id, rng, NOW, days=rng.choice([3, 10, 20, 80, 200])
    )

    python, sql = both(db_session, owner_id, zone, NOW)

    assert sql == python


@pytest.mark.parametrize(
    ("zone", "now"),
    [
        # The eight-week window contains a clock change in each of these.
        ("America/Toronto", datetime(2026, 3, 20, 15, 0, tzinfo=UTC)),
        ("America/Toronto", datetime(2026, 11, 10, 15, 0, tzinfo=UTC)),
        # Midnight skipped (Cuba) and a half-hour change (Lord Howe).
        ("America/Havana", datetime(2026, 3, 20, 15, 0, tzinfo=UTC)),
        ("Australia/Lord_Howe", datetime(2026, 4, 20, 1, 0, tzinfo=UTC)),
        # "Now" a few minutes either side of local midnight.
        ("America/Toronto", datetime(2026, 12, 7, 4, 58, tzinfo=UTC)),
        ("America/Toronto", datetime(2026, 12, 7, 5, 2, tzinfo=UTC)),
    ],
)
def test_clock_changes_and_midnight_give_identical_forecasts(
    db_session: Session, zone: str, now: datetime
):
    rng = random.Random(f"{zone}:{now.isoformat()}")
    owner_id = make_user(db_session)
    random_history(db_session, owner_id, rng, now, days=90)

    python, sql = both(db_session, owner_id, zone, now)

    assert sql == python
    assert sql.method is ForecastMethod.WEEKDAY_AVERAGE


def test_completions_exactly_on_a_day_boundary_are_counted_on_the_later_day(
    db_session: Session,
):
    zone = ZoneInfo("America/Toronto")
    owner_id = make_user(db_session)
    today = local_date(NOW, zone)
    insert_task(db_session, owner_id, created=NOW - timedelta(days=30))
    for days_ago in (1, 2, 3):
        midnight = start_of_local_day(today - timedelta(days=days_ago), zone)
        # One completion at the first instant of the day, one a
        # microsecond before it (so on the previous day).
        for completed in (midnight, midnight - timedelta(microseconds=1)):
            insert_task(
                db_session,
                owner_id,
                created=completed - timedelta(hours=1),
                completed=completed,
            )

    python, sql = both(db_session, owner_id, "America/Toronto", NOW)

    assert sql == python
    assert [day.count for day in sql.history[-4:]] == [1, 2, 2, 1]


def test_a_user_without_tasks(db_session: Session):
    owner_id = make_user(db_session)

    python, sql = both(db_session, owner_id, "America/Toronto", NOW)

    assert sql == python
    assert sql.method is ForecastMethod.INSUFFICIENT_HISTORY
    assert sql.history == []
    assert sql.today.count == 0


def test_a_user_whose_first_task_is_from_today(db_session: Session):
    owner_id = make_user(db_session)
    insert_task(
        db_session,
        owner_id,
        created=NOW - timedelta(hours=2),
        completed=NOW - timedelta(hours=1),
    )

    python, sql = both(db_session, owner_id, "America/Toronto", NOW)

    assert sql == python
    assert sql.history == []
    assert sql.today.count == 1


def test_completions_older_than_the_window_and_open_tasks_are_ignored(
    db_session: Session,
):
    owner_id = make_user(db_session)
    insert_task(
        db_session,
        owner_id,
        created=NOW - timedelta(days=300),
        completed=NOW - timedelta(days=200),
    )
    insert_task(db_session, owner_id, created=NOW - timedelta(days=5))

    python, sql = both(db_session, owner_id, "UTC", NOW)

    assert sql == python
    assert len(sql.history) == 56
    assert sum(day.count for day in sql.history) == 0


def test_other_users_completions_are_never_counted(db_session: Session):
    owner_id = make_user(db_session)
    other_id = make_user(db_session)
    insert_task(db_session, owner_id, created=NOW - timedelta(days=20))
    for days_ago in range(1, 15):
        completed = NOW - timedelta(days=days_ago)
        insert_task(
            db_session,
            other_id,
            created=completed - timedelta(hours=1),
            completed=completed,
        )

    python, sql = both(db_session, owner_id, "UTC", NOW)

    assert sql == python
    assert sum(day.count for day in sql.history) == 0
    assert sql.today.count == 0


def test_the_first_task_day_ignores_other_users(db_session: Session):
    owner_id = make_user(db_session)
    other_id = make_user(db_session)
    insert_task(db_session, other_id, created=NOW - timedelta(days=100))
    insert_task(db_session, owner_id, created=NOW - timedelta(days=10))
    db_session.flush()

    assert repository.first_created_at(db_session, owner_id) == NOW - timedelta(days=10)
    assert repository.first_created_at(db_session, make_user(db_session)) is None


def test_count_completions_between_returns_one_count_per_interval(
    db_session: Session,
):
    owner_id = make_user(db_session)
    zone = ZoneInfo("UTC")
    today = local_date(NOW, zone)
    for days_ago, completions in ((0, 2), (2, 3), (9, 5)):
        for number in range(completions):
            completed = start_of_local_day(
                today - timedelta(days=days_ago), zone
            ) + timedelta(hours=1 + number)
            insert_task(
                db_session,
                owner_id,
                created=completed - timedelta(minutes=30),
                completed=completed,
            )
    db_session.flush()

    counts = repository.count_completions_between(
        db_session, owner_id, day_boundaries(today - timedelta(days=4), today, zone)
    )

    # Five days, oldest first; the completions nine days ago are outside.
    assert counts == [0, 0, 3, 0, 2]


@pytest.mark.parametrize("boundaries", [[], [NOW]])
def test_count_completions_between_needs_at_least_one_interval(
    db_session: Session, boundaries
):
    assert (
        repository.count_completions_between(
            db_session, make_user(db_session), boundaries
        )
        == []
    )


# --- through the HTTP API ------------------------------------------------------


@pytest.fixture
def account(migrated_engine: Engine, settings: Settings, clean_state: None) -> Account:
    return make_account(migrated_engine, settings)


def clients(settings: Settings) -> Iterator[tuple[str, TestClient]]:
    for aggregation in ("python", "sql"):
        chosen = settings.model_copy(update={"forecast_aggregation": aggregation})
        with client_at(chosen) as client:
            yield aggregation, client


@pytest.mark.parametrize("zone", ["UTC", "America/Toronto", "Pacific/Auckland"])
def test_both_settings_return_the_same_response_body(
    migrated_engine: Engine, settings: Settings, account: Account, zone: str
):
    rng = random.Random(zone)
    add_task(migrated_engine, account.id, created=NOW - timedelta(days=70))
    for _ in range(120):
        add_done(
            migrated_engine,
            account.id,
            NOW - timedelta(minutes=rng.randrange(65 * 24 * 60)),
        )

    bodies = {}
    for aggregation, client in clients(settings):
        response = client.get(FORECAST, params={"tz": zone}, headers=account.headers)
        assert response.status_code == 200, response.text
        bodies[aggregation] = response.json()

    assert bodies["sql"] == bodies["python"]
    assert bodies["sql"]["method"] == "weekday_average"
    assert bodies["sql"]["history_days"] == 56


def test_the_default_setting_is_the_sql_aggregation(settings: Settings):
    assert settings.forecast_aggregation == "sql"


# --- the benchmark's own safety and data ----------------------------------------


def test_the_benchmark_refuses_to_load_data_into_the_test_database(
    migrated_engine: Engine, settings: Settings, account: Account
):
    dataset = generate([UserProfile("x", tasks_per_day=1.0, days=5)], seed=1)

    with pytest.raises(benchmark_database.WrongDatabaseError):
        benchmark_database.load_dataset(migrated_engine, dataset)
    with pytest.raises(benchmark_database.WrongDatabaseError):
        benchmark_database.migrate_without_index(migrated_engine)

    # Nothing was truncated and the index is still there.
    with migrated_engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
    assert benchmark_database.index_exists(migrated_engine)


def test_generated_data_satisfies_the_real_schema_and_forecasts_identically(
    db_session: Session,
):
    """The synthetic generator's rows pass every database constraint, and
    the two aggregations agree on them at the benchmark's pinned instant."""
    profile = UserProfile("generated", tasks_per_day=4.0, days=120)
    ((generated_user, tasks),) = generate([profile], seed=3)
    db_session.add(
        User(
            id=generated_user.id,
            email=generated_user.email,
            password_hash=dummy_password_hash(),
        )
    )
    db_session.flush()
    db_session.add_all(
        Task(
            id=task.id,
            owner_id=task.owner_id,
            title=task.title,
            description=task.description,
            status=TaskStatus(task.status),
            priority=task.priority,
            created_at=task.created_at,
            updated_at=task.updated_at,
            completed_at=task.completed_at,
        )
        for task in tasks
    )

    python, sql = both(db_session, generated_user.id, "America/Toronto", ANCHOR_NOW)

    assert sql == python
    assert sql.method is ForecastMethod.WEEKDAY_AVERAGE
    assert sum(day.count for day in sql.history) > 0
