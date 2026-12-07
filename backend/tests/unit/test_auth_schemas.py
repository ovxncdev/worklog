import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from worklog.modules.auth.schemas import RegisterRequest, UserResponse


def test_register_request_normalizes_the_email():
    body = RegisterRequest(email="  Someone@Example.COM ", password="long-enough")

    assert body.email == "someone@example.com"


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@", "@b.co", "a b@c.co"])
def test_register_request_rejects_an_invalid_email(email: str):
    with pytest.raises(ValidationError):
        RegisterRequest(email=email, password="long-enough")


@pytest.mark.parametrize("length", [0, 7, 129])
def test_register_request_rejects_a_password_outside_8_to_128_characters(length: int):
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@example.com", password="x" * length)


@pytest.mark.parametrize("length", [8, 128])
def test_register_request_accepts_boundary_password_lengths(length: int):
    RegisterRequest(email="a@example.com", password="x" * length)


def test_user_response_has_no_password_fields():
    assert set(UserResponse.model_fields) == {"id", "email", "is_active", "created_at"}


def test_validation_errors_do_not_echo_the_submitted_password(
    offline_client: TestClient,
):
    # Rejected before any database access, so this runs without services.
    response = offline_client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "password": "short1!"},
    )

    assert response.status_code == 422
    assert "short1!" not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_protected_route_without_a_token_is_401_before_any_database_access(
    offline_client: TestClient,
):
    response = offline_client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Not authenticated."}
