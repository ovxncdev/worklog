import secrets

import pytest
from pydantic import ValidationError

from worklog.core.config import Settings

REQUIRED = {
    "WORKLOG_POSTGRES_HOST": "db.internal",
    "WORKLOG_POSTGRES_DB": "worklog",
    "WORKLOG_POSTGRES_USER": "worklog",
    "WORKLOG_REDIS_HOST": "redis.internal",
}


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Start from an environment with no WORKLOG_* variables at all."""
    import os

    for name in list(os.environ):
        if name.startswith("WORKLOG_"):
            monkeypatch.delenv(name)
    return monkeypatch


def set_required(monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    postgres_password = secrets.token_hex(16)
    redis_password = secrets.token_hex(16)
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("WORKLOG_POSTGRES_PASSWORD", postgres_password)
    monkeypatch.setenv("WORKLOG_REDIS_PASSWORD", redis_password)
    monkeypatch.setenv("WORKLOG_JWT_SECRET", secrets.token_hex(32))
    return postgres_password, redis_password


def test_settings_are_read_from_prefixed_environment(clean_env):
    postgres_password, redis_password = set_required(clean_env)

    settings = Settings()

    assert settings.postgres_host == "db.internal"
    assert settings.postgres_port == 5432
    assert settings.redis_port == 6379
    assert settings.environment == "development"
    assert settings.postgres_password.get_secret_value() == postgres_password
    assert settings.redis_password.get_secret_value() == redis_password


@pytest.mark.parametrize(
    "missing",
    ["WORKLOG_POSTGRES_PASSWORD", "WORKLOG_REDIS_PASSWORD", "WORKLOG_JWT_SECRET"],
)
def test_secrets_have_no_default(clean_env, missing):
    set_required(clean_env)
    clean_env.delenv(missing)

    with pytest.raises(ValidationError):
        Settings()


def test_secrets_are_masked_when_settings_are_printed(clean_env):
    postgres_password, redis_password = set_required(clean_env)

    settings = Settings()
    printed = f"{settings!r} {settings} {settings.database_url}"

    assert postgres_password not in printed
    assert redis_password not in printed


def test_database_url_uses_psycopg_and_survives_special_characters(clean_env):
    set_required(clean_env)
    awkward_password = "p@ss:w/rd?#%"  # noqa: S105 - test value, not a credential
    clean_env.setenv("WORKLOG_POSTGRES_PASSWORD", awkward_password)

    url = Settings().database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.internal"
    assert url.database == "worklog"
    assert url.password == awkward_password


def test_unknown_environment_name_is_rejected(clean_env):
    set_required(clean_env)
    clean_env.setenv("WORKLOG_ENVIRONMENT", "staging-typo")

    with pytest.raises(ValidationError):
        Settings()


def test_jwt_secret_is_masked_when_settings_are_printed(clean_env):
    set_required(clean_env)
    jwt_secret = secrets.token_hex(32)
    clean_env.setenv("WORKLOG_JWT_SECRET", jwt_secret)

    settings = Settings()

    assert jwt_secret not in f"{settings!r} {settings}"
    assert settings.jwt_secret.get_secret_value() == jwt_secret


def test_short_jwt_secret_is_rejected(clean_env):
    set_required(clean_env)
    clean_env.setenv("WORKLOG_JWT_SECRET", "x" * 31)

    with pytest.raises(ValidationError):
        Settings()


def test_security_defaults(clean_env):
    set_required(clean_env)

    settings = Settings()

    assert settings.access_token_minutes == 30
    assert settings.login_failure_window_minutes == 15
    assert settings.login_max_failures_per_account == 5
    assert settings.login_max_failures_per_ip == 20
    # No forwarding header is trusted unless a proxy is explicitly listed.
    assert settings.trusted_proxies == ()


def test_trusted_proxies_are_parsed_from_a_comma_separated_list(clean_env):
    set_required(clean_env)
    clean_env.setenv("WORKLOG_TRUSTED_PROXY_HOSTS", " frontend , 10.0.0.5,, ")

    assert Settings().trusted_proxies == ("frontend", "10.0.0.5")


def test_forecast_aggregation_defaults_to_sql(clean_env):
    set_required(clean_env)

    assert Settings().forecast_aggregation == "sql"


def test_forecast_aggregation_can_select_the_original_implementation(clean_env):
    set_required(clean_env)
    clean_env.setenv("WORKLOG_FORECAST_AGGREGATION", "python")

    assert Settings().forecast_aggregation == "python"


def test_unknown_forecast_aggregation_is_rejected(clean_env):
    set_required(clean_env)
    clean_env.setenv("WORKLOG_FORECAST_AGGREGATION", "cached")

    with pytest.raises(ValidationError):
        Settings()
