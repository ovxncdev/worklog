"""Fixtures for integration tests.

These run against real PostgreSQL and Redis services described by the
WORKLOG_* environment variables. They are meant to run only inside the
isolated test stack (compose.test.yaml), never against development data.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from worklog.core.config import Settings, get_settings
from worklog.core.database import create_db_engine
from worklog.core.redis import create_redis_client
from worklog.main import create_app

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


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(str(BACKEND_ROOT / "alembic.ini"))


@pytest.fixture(scope="session")
def migrated_engine(engine: Engine, alembic_config: Config) -> Engine:
    """The engine, with the schema built by the real migrations.

    Tests use the migrations rather than ``Base.metadata.create_all`` so
    that what is tested is what will actually be deployed.
    """
    command.upgrade(alembic_config, "head")
    return engine


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back when the test ends.

    The whole test runs inside one outer transaction that is never
    committed, so tests leave no rows behind and cannot affect each other.
    """
    connection = migrated_engine.connect()
    transaction = connection.begin()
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


@pytest.fixture
def redis_client(settings: Settings) -> Iterator[Redis]:
    client = create_redis_client(settings)
    yield client
    client.close()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client
