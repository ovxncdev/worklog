"""Loading a synthetic dataset into the benchmark database.

Everything here is destructive (it empties tables), so every function
first asks PostgreSQL which database the connection is really on and
refuses anything but ``worklog_bench``. The check is made on the same
connection that then does the work.
"""

from collections.abc import Callable, Iterable
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, text

from benchmarks.dataset import Fingerprint, GeneratedTask, GeneratedUser
from worklog.core.config import Settings
from worklog.modules.auth.security import dummy_password_hash

# The only database a benchmark may ever write to.
BENCH_DATABASE_NAME = "worklog_bench"

# Alembic revisions on either side of the (owner_id, completed_at) index.
REVISION_WITHOUT_INDEX = "98a550ccac49"
REVISION_WITH_INDEX = "c41d7e9a2b60"
INDEX_NAME = "ix_tasks_owner_id_completed_at"

BACKEND_ROOT = Path(__file__).resolve().parents[1]


class WrongDatabaseError(RuntimeError):
    """The connection is not on the benchmark database."""


def require_benchmark_settings(settings: Settings) -> None:
    if settings.environment != "test":
        raise WrongDatabaseError(
            "Refusing to benchmark: WORKLOG_ENVIRONMENT is "
            f"{settings.environment!r}, expected 'test'."
        )
    if settings.postgres_db != BENCH_DATABASE_NAME:
        raise WrongDatabaseError(
            "Refusing to benchmark: database name is "
            f"{settings.postgres_db!r}, expected exactly {BENCH_DATABASE_NAME!r}."
        )


def require_benchmark_database(connection: Connection) -> None:
    """Raise unless this very connection is on ``worklog_bench``."""
    actual = connection.execute(text("SELECT current_database()")).scalar_one()
    if actual != BENCH_DATABASE_NAME:
        raise WrongDatabaseError(
            f"Refusing to continue: the connection is on database {actual!r}, "
            f"expected exactly {BENCH_DATABASE_NAME!r}."
        )


def _run_alembic(engine: Engine, operation: Callable[[Config], None]) -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    with engine.connect() as connection:
        require_benchmark_database(connection)
        # Alembic gets the verified connection itself (see alembic/env.py).
        config.attributes["connection"] = connection
        operation(config)
        connection.commit()


def _vacuum_analyze(engine: Engine) -> None:
    """Fresh planner statistics and visibility map, so plans are stable and
    index-only scans are possible. VACUUM cannot run inside a transaction."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        require_benchmark_database(connection)
        connection.execute(text("VACUUM (ANALYZE) users"))
        connection.execute(text("VACUUM (ANALYZE) tasks"))


def migrate_without_index(engine: Engine) -> None:
    """The schema as it was before M5: no (owner_id, completed_at) index."""
    _run_alembic(engine, lambda config: command.upgrade(config, REVISION_WITH_INDEX))
    _run_alembic(
        engine, lambda config: command.downgrade(config, REVISION_WITHOUT_INDEX)
    )
    _vacuum_analyze(engine)


def migrate_with_index(engine: Engine) -> None:
    """Apply the M5 migration that creates the index."""
    _run_alembic(engine, lambda config: command.upgrade(config, REVISION_WITH_INDEX))
    _vacuum_analyze(engine)


def index_exists(engine: Engine) -> bool:
    with engine.connect() as connection:
        return bool(
            connection.execute(
                text("SELECT count(*) FROM pg_indexes WHERE indexname = :name"),
                {"name": INDEX_NAME},
            ).scalar_one()
        )


def load_dataset(
    engine: Engine,
    dataset: Iterable[tuple[GeneratedUser, list[GeneratedTask]]],
) -> Fingerprint:
    """Replace the contents of ``users`` and ``tasks`` with the dataset.

    Rows are streamed with COPY. The synthetic users never sign in: they
    all share one hash of a random value that is generated here and thrown
    away, so no usable password exists for them anywhere.
    """
    password_hash = dummy_password_hash()
    result = Fingerprint()
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            (actual,) = cursor.fetchone()
            if actual != BENCH_DATABASE_NAME:
                raise WrongDatabaseError(
                    f"Refusing to load data: the connection is on database "
                    f"{actual!r}, expected exactly {BENCH_DATABASE_NAME!r}."
                )
            cursor.execute("TRUNCATE TABLE users, tasks")
            for user, tasks in dataset:
                result.add(user, tasks)
                cursor.execute(
                    "INSERT INTO users (id, email, password_hash, created_at, "
                    "updated_at) VALUES (%s, %s, %s, %s, %s)",
                    (
                        user.id,
                        user.email,
                        password_hash,
                        user.created_at,
                        user.created_at,
                    ),
                )
                with cursor.copy(
                    "COPY tasks (id, owner_id, title, description, status, "
                    "priority, created_at, updated_at, completed_at) FROM STDIN"
                ) as copy:
                    for task in tasks:
                        copy.write_row(
                            (
                                task.id,
                                task.owner_id,
                                task.title,
                                task.description,
                                task.status,
                                task.priority,
                                task.created_at,
                                task.updated_at,
                                task.completed_at,
                            )
                        )
        raw.commit()
    finally:
        raw.close()
    _vacuum_analyze(engine)
    return result
