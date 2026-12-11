import importlib

import pytest
from fastapi.testclient import TestClient

from worklog.core.config import Settings
from worklog.core.database import Base
from worklog.main import create_app


def test_api_docs_are_served_outside_production(offline_client: TestClient):
    assert offline_client.get("/api/docs").status_code == 200
    assert offline_client.get("/api/openapi.json").status_code == 200


def test_api_docs_are_not_served_in_production(offline_settings: Settings):
    production = offline_settings.model_copy(update={"environment": "production"})

    with TestClient(create_app(production)) as client:
        assert client.get("/api/docs").status_code == 404
        assert client.get("/api/openapi.json").status_code == 404
        assert client.get("/api/health/live").status_code == 200


def test_exactly_the_expected_routes_exist(offline_client: TestClient):
    paths = set(offline_client.get("/api/openapi.json").json()["paths"])

    assert paths == {
        "/api/health/live",
        "/api/health/ready",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/me",
        "/api/tasks",
        "/api/tasks/{task_id}",
        "/api/stats",
        "/api/analytics",
        "/api/forecast",
    }


@pytest.mark.parametrize("module", ["auth", "tasks", "analytics", "forecasting"])
def test_business_module_packages_exist(module: str):
    importlib.import_module(f"worklog.modules.{module}")


def test_exactly_the_expected_tables_are_defined():
    assert set(Base.metadata.tables) == {"users", "tasks"}


def test_task_routes_expose_exactly_the_crud_methods(offline_client: TestClient):
    paths = offline_client.get("/api/openapi.json").json()["paths"]

    assert set(paths["/api/tasks"]) == {"get", "post"}
    assert set(paths["/api/tasks/{task_id}"]) == {"get", "patch", "delete"}


def test_every_data_route_is_documented_as_requiring_a_bearer_token(
    offline_client: TestClient,
):
    paths = offline_client.get("/api/openapi.json").json()["paths"]

    protected = (
        "/api/tasks",
        "/api/tasks/{task_id}",
        "/api/stats",
        "/api/analytics",
        "/api/forecast",
    )
    for path in protected:
        for method, operation in paths[path].items():
            assert operation["security"] == [{"HTTPBearer": []}], (path, method)
            assert "401" in operation["responses"], (path, method)
            assert "422" in operation["responses"], (path, method)


def test_documented_errors_use_the_standard_error_models(offline_client: TestClient):
    spec = offline_client.get("/api/openapi.json").json()

    def model(path: str, method: str, status: str) -> str:
        response = spec["paths"][path][method]["responses"][status]
        return response["content"]["application/json"]["schema"]["$ref"].split("/")[-1]

    assert model("/api/tasks/{task_id}", "get", "404") == "ErrorResponse"
    assert model("/api/tasks/{task_id}", "patch", "401") == "ErrorResponse"
    assert model("/api/tasks", "post", "422") == "ValidationErrorResponse"
    assert model("/api/auth/login", "post", "429") == "ErrorResponse"
    # FastAPI's own validation error schema, which echoes input, is not used.
    assert "HTTPValidationError" not in spec["components"]["schemas"]
