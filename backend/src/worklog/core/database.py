"""PostgreSQL access through SQLAlchemy 2.

This module only provides infrastructure: the declarative base that ORM
models inherit from, the engine, and the per-request session dependency.
The models themselves live in their modules (see ``worklog.models``).
"""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from worklog.core.config import Settings

# Seconds to wait when opening a connection, so an unreachable database
# fails fast instead of hanging a request or the readiness probe.
CONNECT_TIMEOUT_SECONDS = 3

# Explicit constraint names keep Alembic migrations deterministic.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for every ORM model. Alembic reads ``Base.metadata``."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def create_db_engine(settings: Settings) -> Engine:
    """Create the engine. No connection is opened until it is first used."""
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        # A database error's message normally quotes the statement's
        # parameters. Those can be email addresses, task text or a password
        # hash, and the message ends up in the logs. Leave them out.
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            # Every session works in UTC, whatever the server default is,
            # so timestamps are always read back as UTC.
            "options": "-c timezone=UTC",
        },
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    with session_factory() as session:
        yield session


def is_database_available(engine: Engine) -> bool:
    """True when a trivial query succeeds."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    return True
