"""Fixtures for integration tests.

These run against real PostgreSQL and Redis services described by the
WORKLOG_* environment variables. They are meant to run only inside the
isolated test stack (compose.test.yaml), never against development data.
"""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

from worklog.core.config import Settings, get_settings
from worklog.core.database import create_db_engine
from worklog.core.redis import create_redis_client
from worklog.main import create_app
from worklog.modules.auth.rate_limit import KEY_PREFIX

# The only database integration tests may ever touch.
TEST_DATABASE_NAME = "worklog_test"

BACKEND_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def settings() -> Settings:
    """The environment's settings, after proving they describe a test stack.

    Two independent conditions must hold, so a development or production
    database is never touched by accident:
    - WORKLOG_ENVIRONMENT is "test"
    - the database name is exactly "worklog_test"
    """
    settings = get_settings()
    if settings.environment != "test":
        pytest.exit(
            "Refusing to run integration tests: WORKLOG_ENVIRONMENT is "
            f"{settings.environment!r}, expected 'test'.",
            returncode=2,
        )
    if settings.postgres_db != TEST_DATABASE_NAME:
        pytest.exit(
            "Refusing to run integration tests: database name is "
            f"{settings.postgres_db!r}, expected exactly "
            f"{TEST_DATABASE_NAME!r}.",
            returncode=2,
        )
    return settings


def assert_connected_to_test_database(connection: Connection) -> None:
    """Abort the whole run unless this connection is on ``worklog_test``.

    The settings check above trusts configuration. This asks PostgreSQL
    itself which database the connection is actually using, and is called
    on the same connection immediately before anything destructive:
    migrations (which can drop tables), truncation, and test writes.
    """
    actual = connection.execute(text("SELECT current_database()")).scalar_one()
    if actual != TEST_DATABASE_NAME:
        pytest.exit(
            "Refusing to continue: the connection is on database "
            f"{actual!r}, expected exactly {TEST_DATABASE_NAME!r}.",
            returncode=2,
        )


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(settings)
    with engine.connect() as connection:
        assert_connected_to_test_database(connection)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(str(BACKEND_ROOT / "alembic.ini"))


MigrationRunner = Callable[[Callable[[Config], None]], None]


@pytest.fixture(scope="session")
def run_alembic(engine: Engine, alembic_config: Config) -> MigrationRunner:
    """Run an Alembic command on a connection verified to be the test database.

    Alembic is handed the verified connection itself, instead of being left
    to open its own from configuration, so the database that was checked is
    by construction the database that is migrated.
    """

    def run(operation: Callable[[Config], None]) -> None:
        with engine.connect() as connection:
            assert_connected_to_test_database(connection)
            alembic_config.attributes["connection"] = connection
            try:
                operation(alembic_config)
                connection.commit()
            finally:
                alembic_config.attributes.pop("connection", None)

    return run


@pytest.fixture(scope="session")
def migrated_engine(engine: Engine, run_alembic: MigrationRunner) -> Engine:
    """The engine, with the schema built by the real migrations.

    Tests use the migrations rather than ``Base.metadata.create_all`` so
    that what is tested is what will actually be deployed.
    """
    run_alembic(lambda config: command.upgrade(config, "head"))
    return engine


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back when the test ends.

    The whole test runs inside one outer transaction that is never
    committed, so tests leave no rows behind and cannot affect each other.
    """
    connection = migrated_engine.connect()
    assert_connected_to_test_database(connection)
    transaction = connection.get_transaction() or connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def _delete_all_rows(engine: Engine) -> None:
    with engine.connect() as connection:
        assert_connected_to_test_database(connection)
        connection.execute(text("TRUNCATE TABLE users, tasks"))
        connection.commit()


def _delete_rate_limit_keys(client: Redis) -> None:
    # Only the limiter's own keys, never FLUSHDB.
    for key in client.scan_iter(match=f"{KEY_PREFIX}:*"):
        client.delete(key)


@pytest.fixture
def clean_state(migrated_engine: Engine, redis_client: Redis) -> Iterator[None]:
    """Empty tables and no rate-limit counters, before and after the test.

    For tests that go through the HTTP API: the application commits its own
    transactions, so the rollback approach of ``db_session`` cannot be used.
    """
    _delete_all_rows(migrated_engine)
    _delete_rate_limit_keys(redis_client)
    yield
    _delete_all_rows(migrated_engine)
    _delete_rate_limit_keys(redis_client)


@pytest.fixture
def redis_client(settings: Settings) -> Iterator[Redis]:
    client = create_redis_client(settings)
    yield client
    client.close()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client
