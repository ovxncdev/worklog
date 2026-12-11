"""Application settings, read from environment variables.

Every variable uses the ``WORKLOG_`` prefix, for example
``WORKLOG_POSTGRES_PASSWORD``. Nothing secret has a default: if a required
variable is missing the application refuses to start, rather than falling
back to a built-in credential.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

Environment = Literal["development", "test", "production"]

# How the forecast counts completions per day.
#   "sql"     PostgreSQL counts them (the default).
#   "python"  The original implementation: every task row of the user is
#             loaded and counted in application code. Kept so the
#             performance benchmark can still measure the "before" state.
ForecastAggregation = Literal["sql", "python"]

JWT_SECRET_MIN_BYTES = 32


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

    # JWT access tokens. The secret signs every token, so it is required
    # and must be long enough to resist brute force (HS256 uses a 256-bit
    # hash; 32 bytes of key is the minimum that makes sense).
    jwt_secret: SecretStr
    jwt_issuer: str = "worklog"
    jwt_audience: str = "worklog-api"
    access_token_minutes: int = Field(default=30, gt=0)

    # Login rate limiting (failed attempts inside a fixed window).
    login_failure_window_minutes: int = Field(default=15, gt=0)
    login_max_failures_per_account: int = Field(default=5, gt=0)
    login_max_failures_per_ip: int = Field(default=20, gt=0)

    # Reverse proxies whose X-Real-IP header may be believed, as a
    # comma-separated list of host names or IP addresses. Empty (the
    # default) means no forwarding header is ever trusted and the client
    # address is always the TCP peer.
    trusted_proxy_hosts: str = ""

    # See ForecastAggregation above. Both settings return the same forecast;
    # only where the counting happens differs.
    forecast_aggregation: ForecastAggregation = "sql"

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < JWT_SECRET_MIN_BYTES:
            raise ValueError(
                f"WORKLOG_JWT_SECRET must be at least {JWT_SECRET_MIN_BYTES} bytes"
            )
        return value

    @property
    def trusted_proxies(self) -> tuple[str, ...]:
        hosts = (host.strip() for host in self.trusted_proxy_hosts.split(","))
        return tuple(host for host in hosts if host)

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
