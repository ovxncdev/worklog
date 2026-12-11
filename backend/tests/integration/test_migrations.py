import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from benchmarks import database as benchmark_database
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
    assert indexes("tasks") == {
        "ix_tasks_owner_id_created_at": (["owner_id", "created_at"], False),
        "ix_tasks_owner_id_completed_at": (["owner_id", "completed_at"], False),
    }


def test_the_completion_index_has_its_own_reversible_migration(
    migrated_engine: Engine, run_alembic
):
    """The M5 index is one migration on top of the original schema.

    The performance benchmark relies on this: it steps down one revision to
    measure without the index, and back up to measure with it, without
    touching the tables or their rows.
    """

    def task_indexes() -> set[str]:
        return {
            index["name"] for index in inspect(migrated_engine).get_indexes("tasks")
        }

    run_alembic(lambda config: command.downgrade(config, "98a550ccac49"))
    assert task_indexes() == {"ix_tasks_owner_id_created_at"}
    assert table_names(migrated_engine) == {"alembic_version", "users", "tasks"}

    run_alembic(lambda config: command.upgrade(config, "head"))
    assert task_indexes() == {
        "ix_tasks_owner_id_created_at",
        "ix_tasks_owner_id_completed_at",
    }


def test_the_benchmark_knows_the_real_revisions(alembic_config: Config):
    scripts = ScriptDirectory.from_config(alembic_config)
    with_index = scripts.get_revision(benchmark_database.REVISION_WITH_INDEX)

    assert with_index is not None
    assert with_index.down_revision == benchmark_database.REVISION_WITHOUT_INDEX
    assert scripts.get_current_head() == benchmark_database.REVISION_WITH_INDEX


def test_task_owner_foreign_key(migrated_engine: Engine):
    (foreign_key,) = inspect(migrated_engine).get_foreign_keys("tasks")

    assert foreign_key["name"] == "fk_tasks_owner_id_users"
    assert foreign_key["constrained_columns"] == ["owner_id"]
    assert foreign_key["referred_table"] == "users"
    assert foreign_key["referred_columns"] == ["id"]
    assert foreign_key["options"] == {"ondelete": "CASCADE"}
