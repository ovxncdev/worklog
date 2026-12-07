import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect

pytestmark = pytest.mark.integration


def table_names(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def test_upgrade_creates_the_schema(migrated_engine: Engine):
    assert table_names(migrated_engine) == {"alembic_version", "users", "tasks"}


def test_downgrade_removes_the_schema_and_upgrade_restores_it(
    migrated_engine: Engine, run_alembic
):
    # run_alembic verifies the connection is on worklog_test before each
    # command, so this table-dropping downgrade can only hit the test database.
    run_alembic(lambda config: command.downgrade(config, "base"))
    assert table_names(migrated_engine) == {"alembic_version"}

    run_alembic(lambda config: command.upgrade(config, "head"))
    assert table_names(migrated_engine) == {"alembic_version", "users", "tasks"}


def test_models_and_migrations_agree(migrated_engine: Engine, run_alembic):
    # Raises if autogenerate would produce any change, meaning a model was
    # edited without a matching migration.
    run_alembic(command.check)


def test_there_is_a_single_migration_head(alembic_config: Config):
    assert len(ScriptDirectory.from_config(alembic_config).get_heads()) == 1


def test_column_types(migrated_engine: Engine):
    inspector = inspect(migrated_engine)

    def types(table: str) -> dict[str, str]:
        return {
            column["name"]: str(column["type"])
            for column in inspector.get_columns(table)
        }

    assert types("users") == {
        "id": "UUID",
        "email": "VARCHAR(254)",
        "password_hash": "VARCHAR(255)",
        "is_active": "BOOLEAN",
        "created_at": "TIMESTAMP",
        "updated_at": "TIMESTAMP",
    }
    assert types("tasks") == {
        "id": "UUID",
        "owner_id": "UUID",
        "title": "VARCHAR(200)",
        "description": "TEXT",
        "status": "VARCHAR(20)",
        "priority": "VARCHAR(20)",
        "created_at": "TIMESTAMP",
        "updated_at": "TIMESTAMP",
        "completed_at": "TIMESTAMP",
    }


def test_every_timestamp_column_is_timezone_aware(migrated_engine: Engine):
    inspector = inspect(migrated_engine)

    for table in ("users", "tasks"):
        for column in inspector.get_columns(table):
            if column["name"].endswith("_at"):
                assert column["type"].timezone is True, f"{table}.{column['name']}"


def test_indexes(migrated_engine: Engine):
    inspector = inspect(migrated_engine)

    def indexes(table: str) -> dict[str, tuple[list[str], bool]]:
        return {
            index["name"]: (index["column_names"], bool(index["unique"]))
            for index in inspector.get_indexes(table)
        }

    assert indexes("users") == {"ix_users_email": (["email"], True)}
    # Exactly one index. (owner_id, completed_at) is reserved for the
    # performance benchmark and must not exist yet.
    assert indexes("tasks") == {
        "ix_tasks_owner_id_created_at": (["owner_id", "created_at"], False)
    }


def test_task_owner_foreign_key(migrated_engine: Engine):
    (foreign_key,) = inspect(migrated_engine).get_foreign_keys("tasks")

    assert foreign_key["name"] == "fk_tasks_owner_id_users"
    assert foreign_key["constrained_columns"] == ["owner_id"]
    assert foreign_key["referred_table"] == "users"
    assert foreign_key["referred_columns"] == ["id"]
    assert foreign_key["options"] == {"ondelete": "CASCADE"}
