"""Password hashing and token handling. No database or Redis needed."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from worklog.core.config import Settings
from worklog.modules.auth.security import (
    JWT_ALGORITHM,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    hash_password,
    password_needs_rehash,
    verify_password,
)

# --- passwords ---------------------------------------------------------------


def test_hash_is_argon2id_and_does_not_contain_the_password():
    password = secrets.token_urlsafe(12)

    hashed = hash_password(password)

    assert hashed.startswith("$argon2id$")
    assert password not in hashed


def test_correct_password_verifies_and_wrong_one_does_not():
    password = secrets.token_urlsafe(12)
    hashed = hash_password(password)

    assert verify_password(password, hashed) is True
    assert verify_password(password + "x", hashed) is False
    assert verify_password("", hashed) is False


def test_same_password_hashes_differently_each_time():
    password = secrets.token_urlsafe(12)

    assert hash_password(password) != hash_password(password)


def test_verifying_against_a_malformed_hash_is_false_not_an_error():
    assert verify_password("anything", "not-a-hash") is False
    assert verify_password("anything", "") is False


def test_fresh_hash_does_not_need_rehashing_but_a_weaker_one_does():
    assert password_needs_rehash(hash_password("pw")) is False

    # A valid Argon2id hash made with much weaker parameters (m=8, t=1, p=1).
    from argon2 import PasswordHasher

    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("pw")
    assert password_needs_rehash(weak) is True


def test_dummy_hash_is_a_real_hash_that_no_password_matches():
    dummy = dummy_password_hash()

    assert dummy.startswith("$argon2id$")
    assert verify_password("", dummy) is False
    assert verify_password("password", dummy) is False


# --- tokens ------------------------------------------------------------------


def encode(claims: dict, settings: Settings, **overrides) -> str:
    key = overrides.pop("key", settings.jwt_secret.get_secret_value())
    algorithm = overrides.pop("algorithm", JWT_ALGORITHM)
    return jwt.encode(claims, key, algorithm=algorithm)


def valid_claims(settings: Settings, user_id: uuid.UUID) -> dict:
    now = datetime.now(UTC)
    return {
        "sub": str(user_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }


def test_token_round_trip(offline_settings: Settings):
    user_id = uuid.uuid4()

    token = create_access_token(user_id, offline_settings)

    assert decode_access_token(token, offline_settings) == user_id


def test_token_carries_the_expected_claims_and_a_30_minute_lifetime(
    offline_settings: Settings,
):
    user_id = uuid.uuid4()
    token = create_access_token(user_id, offline_settings)

    claims = jwt.decode(token, options={"verify_signature": False})

    assert set(claims) == {"sub", "iss", "aud", "iat", "exp"}
    assert claims["sub"] == str(user_id)
    assert claims["iss"] == offline_settings.jwt_issuer
    assert claims["aud"] == offline_settings.jwt_audience
    assert claims["exp"] - claims["iat"] == 30 * 60
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def test_expired_token_is_rejected(offline_settings: Settings):
    issued = datetime.now(UTC) - timedelta(minutes=31)
    token = create_access_token(uuid.uuid4(), offline_settings, now=issued)

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, offline_settings)


def test_token_is_valid_just_before_it_expires(offline_settings: Settings):
    user_id = uuid.uuid4()
    issued = datetime.now(UTC) - timedelta(minutes=29)
    token = create_access_token(user_id, offline_settings, now=issued)

    assert decode_access_token(token, offline_settings) == user_id


def test_token_signed_with_another_secret_is_rejected(offline_settings: Settings):
    claims = valid_claims(offline_settings, uuid.uuid4())
    forged = encode(claims, offline_settings, key=secrets.token_hex(32))

    with pytest.raises(InvalidTokenError):
        decode_access_token(forged, offline_settings)


@pytest.mark.parametrize("claim", ["iss", "aud"])
def test_wrong_issuer_or_audience_is_rejected(offline_settings: Settings, claim: str):
    claims = valid_claims(offline_settings, uuid.uuid4())
    claims[claim] = "someone-else"

    with pytest.raises(InvalidTokenError):
        decode_access_token(encode(claims, offline_settings), offline_settings)


@pytest.mark.parametrize("claim", ["sub", "iss", "aud", "iat", "exp"])
def test_token_missing_a_required_claim_is_rejected(
    offline_settings: Settings, claim: str
):
    claims = valid_claims(offline_settings, uuid.uuid4())
    del claims[claim]

    with pytest.raises(InvalidTokenError):
        decode_access_token(encode(claims, offline_settings), offline_settings)


def test_unsigned_token_is_rejected(offline_settings: Settings):
    claims = valid_claims(offline_settings, uuid.uuid4())
    unsigned = jwt.encode(claims, key="", algorithm="none")

    with pytest.raises(InvalidTokenError):
        decode_access_token(unsigned, offline_settings)


def test_token_signed_with_a_different_algorithm_is_rejected(
    offline_settings: Settings,
):
    claims = valid_claims(offline_settings, uuid.uuid4())
    other = encode(claims, offline_settings, algorithm="HS512")

    with pytest.raises(InvalidTokenError):
        decode_access_token(other, offline_settings)


def test_tampered_payload_is_rejected(offline_settings: Settings):
    token = create_access_token(uuid.uuid4(), offline_settings)
    header, _payload, signature = token.split(".")
    other = create_access_token(uuid.uuid4(), offline_settings).split(".")[1]

    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{other}.{signature}", offline_settings)


@pytest.mark.parametrize("token", ["", "not-a-token", "a.b.c"])
def test_garbage_is_rejected(offline_settings: Settings, token: str):
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, offline_settings)


def test_subject_that_is_not_a_uuid_is_rejected(offline_settings: Settings):
    claims = valid_claims(offline_settings, uuid.uuid4())
    claims["sub"] = "42"

    with pytest.raises(InvalidTokenError):
        decode_access_token(encode(claims, offline_settings), offline_settings)
