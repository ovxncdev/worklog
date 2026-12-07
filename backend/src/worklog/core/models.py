"""Column building blocks shared by every ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    """A random (version 4) UUID primary key.

    The value is generated in Python so it is known before the row is
    written. The server default covers rows inserted outside the ORM.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class TimestampMixin:
    """Creation and last-update timestamps.

    Both columns are ``timestamptz``: PostgreSQL stores the instant in UTC,
    and connections run with ``timezone=UTC`` (see ``core.database``), so
    values are always read back as UTC. Both use the database clock, so the
    two columns can never disagree because of application clock drift.

    ``updated_at`` is refreshed by the ORM on every UPDATE it issues. It is
    not maintained by a database trigger, so SQL run outside the ORM must
    set it explicitly.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
