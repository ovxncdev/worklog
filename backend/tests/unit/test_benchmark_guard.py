"""The benchmark refuses to run against anything but its own database."""

import pytest
from benchmarks.database import (
    BENCH_DATABASE_NAME,
    WrongDatabaseError,
    require_benchmark_settings,
)

from worklog.core.config import Settings


def with_changes(settings: Settings, **changes) -> Settings:
    return settings.model_copy(update=changes)


def test_the_benchmark_database_has_its_own_name():
    assert BENCH_DATABASE_NAME == "worklog_bench"


def test_benchmark_settings_are_accepted(offline_settings: Settings):
    require_benchmark_settings(
        with_changes(offline_settings, postgres_db="worklog_bench")
    )


@pytest.mark.parametrize(
    "database", ["worklog", "worklog_test", "worklog_bench2", "Worklog_Bench", ""]
)
def test_any_other_database_name_is_refused(offline_settings: Settings, database):
    with pytest.raises(WrongDatabaseError, match="database name"):
        require_benchmark_settings(with_changes(offline_settings, postgres_db=database))


@pytest.mark.parametrize("environment", ["development", "production"])
def test_a_non_test_environment_is_refused(offline_settings: Settings, environment):
    settings = with_changes(
        offline_settings, postgres_db="worklog_bench", environment=environment
    )

    with pytest.raises(WrongDatabaseError, match="WORKLOG_ENVIRONMENT"):
        require_benchmark_settings(settings)
