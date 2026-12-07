"""Alembic environment.

Migrations run against the database described by the WORKLOG_* environment
variables, using the same settings and engine factory as the application.
"""

from logging.config import fileConfig

from alembic import context

import worklog.models  # noqa: F401  (registers every ORM model on Base.metadata)
from worklog.core.config import get_settings
from worklog.core.database import Base, create_db_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Autogenerate compares the database with this metadata. worklog.models
# imports every model, so new models are picked up from there.
target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = create_db_engine(get_settings())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    # Offline (SQL script) mode is not used by this project.
    raise SystemExit("Offline migrations are not supported; run them online.")

run_migrations_online()
