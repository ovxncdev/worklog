"""Application settings, read from environment variables.

Every variable uses the ``WORKLOG_`` prefix, for example
``WORKLOG_POSTGRES_PASSWORD``. Nothing secret has a default: if a required
variable is missing the application refuses to start, rather than falling
back to a built-in credential.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WORKLOG_", extra="ignore")

    environment: Environment = "development"

    # PostgreSQL: the persistent source of truth.
    postgres_host: str
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    # Redis: used only for login rate-limiting counters (added in a later
    # milestone). It must never hold data the application cannot lose.
    redis_host: str
    redis_port: int = 6379
    redis_password: SecretStr

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL for PostgreSQL through the psycopg 3 driver.

        Built from parts so a password containing URL-special characters
        needs no escaping. Its string form masks the password.
        """
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Settings loaded once from the process environment."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
