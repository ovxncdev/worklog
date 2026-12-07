from fastapi.testclient import TestClient

from worklog.core.config import Settings


def test_liveness_is_ok_without_any_dependency(offline_client: TestClient):
    response = offline_client.get("/api/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_is_503_when_dependencies_are_unreachable(
    offline_client: TestClient,
):
    response = offline_client.get("/api/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "unavailable", "redis": "unavailable"},
    }


def test_readiness_does_not_leak_connection_details(
    offline_client: TestClient, offline_settings: Settings
):
    body = offline_client.get("/api/health/ready").text

    assert offline_settings.postgres_password.get_secret_value() not in body
    assert offline_settings.redis_password.get_secret_value() not in body
    assert offline_settings.postgres_host not in body
    assert offline_settings.postgres_user not in body
