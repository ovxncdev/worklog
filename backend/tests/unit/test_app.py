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
    }


@pytest.mark.parametrize("module", ["auth", "tasks", "analytics", "forecasting"])
def test_business_module_packages_exist(module: str):
    importlib.import_module(f"worklog.modules.{module}")


def test_exactly_the_expected_tables_are_defined():
    assert set(Base.metadata.tables) == {"users", "tasks"}
