import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine, inspect, text

from worklog.core.config import Settings
from worklog.core.database import is_database_available
from worklog.core.redis import is_redis_available

pytestmark = pytest.mark.integration

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def test_database_accepts_queries(engine: Engine):
    assert is_database_available(engine)


def test_connected_to_the_isolated_test_database(engine: Engine, settings: Settings):
    with engine.connect() as connection:
        current = connection.execute(text("SELECT current_database()")).scalar_one()

    assert current == settings.postgres_db
    assert current == "worklog_test"


def test_redis_answers_ping(redis_client: Redis):
    assert is_redis_available(redis_client)


def test_redis_requires_the_password(settings: Settings):
    anonymous = Redis(
        host=settings.redis_host, port=settings.redis_port, socket_timeout=3
    )

    assert not is_redis_available(anonymous)
    anonymous.close()


def test_redis_keys_can_expire(redis_client: Redis):
    # The behaviour rate limiting will rely on: a counter with a time limit.
    key = f"test:{uuid.uuid4()}"

    redis_client.set(key, 1, ex=30)

    assert redis_client.get(key) == "1"
    assert 0 < redis_client.ttl(key) <= 30
    redis_client.delete(key)


def test_readiness_is_ok_with_real_services(client: TestClient):
    response = client.get("/api/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_migrations_apply_cleanly(engine: Engine):
    config = Config(str(BACKEND_ROOT / "alembic.ini"))

    command.upgrade(config, "head")
    # Fails if the models and the migrations have drifted apart.
    command.check(config)

    assert "alembic_version" in inspect(engine).get_table_names()
