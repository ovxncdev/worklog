"""Alembic environment.

Migrations run against the database described by the WORKLOG_* environment
variables, using the same settings and engine factory as the application.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

import worklog.models  # noqa: F401  (registers every ORM model on Base.metadata)
from worklog.core.config import get_settings
from worklog.core.database import Base, create_db_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Autogenerate compares the database with this metadata. worklog.models
# imports every model, so new models are picked up from there.
target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # A caller may hand over an open connection through
    # ``config.attributes["connection"]``. The test suite does this so that
    # migrations run on the very connection it has just verified is the
    # test database. The caller then owns the transaction and commits it.
    supplied: Connection | None = config.attributes.get("connection")
    if supplied is not None:
        _run(supplied)
        return

    engine = create_db_engine(get_settings())
    with engine.connect() as connection:
        _run(connection)
        connection.commit()
    engine.dispose()


if context.is_offline_mode():
    # Offline (SQL script) mode is not used by this project.
    raise SystemExit("Offline migrations are not supported; run them online.")

run_migrations_online()
