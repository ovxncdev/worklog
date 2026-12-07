"""The safety guard that keeps destructive test operations off real data."""

import pytest
from sqlalchemy import Engine, text

from tests.integration.conftest import assert_connected_to_test_database

pytestmark = pytest.mark.integration


def test_guard_accepts_a_connection_on_the_test_database(engine: Engine):
    with engine.connect() as connection:
        assert_connected_to_test_database(connection)


def test_guard_aborts_the_run_on_any_other_database(engine: Engine):
    # Connect to the server's built-in "postgres" database, a real database
    # that is not worklog_test, without changing any configuration.
    other = engine.url.set(database="postgres")
    from sqlalchemy import create_engine

    other_engine = create_engine(other)
    try:
        with other_engine.connect() as connection:
            assert (
                connection.execute(text("SELECT current_database()")).scalar_one()
                == "postgres"
            )
            with pytest.raises(
                pytest.exit.Exception, match="expected exactly 'worklog_test'"
            ):
                assert_connected_to_test_database(connection)
    finally:
        other_engine.dispose()
