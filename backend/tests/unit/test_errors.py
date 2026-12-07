"""The standard error format, for errors no route raises itself."""

from fastapi.testclient import TestClient

from worklog.core.config import Settings
from worklog.main import create_app


def test_unknown_path_is_a_standard_404(offline_client: TestClient):
    response = offline_client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_wrong_method_is_a_standard_405(offline_client: TestClient):
    response = offline_client.put("/api/tasks")

    assert response.status_code == 405
    assert response.json() == {"detail": "Method Not Allowed"}


def test_unexpected_exception_is_a_generic_500_that_leaks_nothing(
    offline_settings: Settings,
):
    app = create_app(offline_settings)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail: table users, /app/src/x.py")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Internal server error."}
    assert "secret" not in response.text


def test_malformed_json_body_is_a_standard_422(offline_client: TestClient):
    response = offline_client.post(
        "/api/auth/login",
        content=b"{not json",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    (issue,) = response.json()["detail"]
    assert set(issue) == {"loc", "type", "msg"}
