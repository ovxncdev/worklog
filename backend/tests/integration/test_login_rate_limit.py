"""Login rate limiting against real Redis."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from redis import Redis

from tests.integration.auth_helpers import (
    CLIENT_IP,
    OTHER_CLIENT_IP,
    api_client,
    login,
    new_email,
    new_password,
    registered_user,
)
from worklog.core.config import Settings
from worklog.modules.auth.rate_limit import (
    KEY_PREFIX,
    LoginRateLimiter,
    LoginRateLimits,
    TooManyAttemptsError,
    account_key,
    ip_key,
)

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_state")]

WINDOW_SECONDS = 15 * 60
ACCOUNT_LIMIT = 5
# The per-IP tests use a lower limit than the default 20 only to keep the
# suite fast (every attempt costs one Argon2 verification).
SMALL_IP_LIMIT = 7


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with api_client(settings) as client:
        yield client


@pytest.fixture
def ip_limited_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"login_max_failures_per_ip": SMALL_IP_LIMIT})


def fail(client: TestClient, email: str, times: int, **kwargs) -> list[int]:
    return [
        login(client, email, "wrong-password", **kwargs).status_code
        for _ in range(times)
    ]


def assert_limited(response) -> None:
    assert response.status_code == 429
    assert response.json() == {
        "detail": "Too many failed sign-in attempts. Try again later."
    }
    assert 0 < int(response.headers["retry-after"]) <= WINDOW_SECONDS


# --- per account -------------------------------------------------------------


def test_sixth_attempt_after_five_failures_is_refused(client: TestClient):
    email, _ = registered_user(client)

    assert fail(client, email, ACCOUNT_LIMIT) == [401] * ACCOUNT_LIMIT
    assert_limited(login(client, email, "wrong-password"))


def test_correct_password_is_also_refused_while_the_account_is_limited(
    client: TestClient,
):
    email, password = registered_user(client)
    fail(client, email, ACCOUNT_LIMIT)

    assert_limited(login(client, email, password))


def test_limit_follows_the_account_across_ip_addresses(settings: Settings):
    with api_client(settings) as first:
        email, password = registered_user(first)
        fail(first, email, ACCOUNT_LIMIT)

    with api_client(settings, client_ip=OTHER_CLIENT_IP) as second:
        assert_limited(login(second, email, password))


def test_limit_is_keyed_on_the_normalized_email(client: TestClient):
    email, _ = registered_user(client)

    login(client, email, "wrong-password")
    login(client, email.upper(), "wrong-password")
    login(client, f"  {email} ", "wrong-password")
    fail(client, email, 2)

    assert_limited(login(client, email, "wrong-password"))


def test_unregistered_email_is_limited_exactly_like_a_real_account(
    client: TestClient,
):
    # Otherwise the limiter itself would reveal which addresses exist.
    email = new_email()

    assert fail(client, email, ACCOUNT_LIMIT) == [401] * ACCOUNT_LIMIT
    assert_limited(login(client, email, "wrong-password"))


def test_one_limited_account_does_not_block_another(client: TestClient):
    email, _ = registered_user(client)
    other_email, other_password = registered_user(client)
    fail(client, email, ACCOUNT_LIMIT)

    assert login(client, other_email, other_password).status_code == 200


def test_successful_login_clears_the_account_counter(
    client: TestClient, redis_client: Redis
):
    email, password = registered_user(client)
    fail(client, email, ACCOUNT_LIMIT - 1)
    assert redis_client.get(account_key(email)) == str(ACCOUNT_LIMIT - 1)

    assert login(client, email, password).status_code == 200

    assert redis_client.exists(account_key(email)) == 0
    # A full new allowance, not just one remaining attempt.
    assert fail(client, email, ACCOUNT_LIMIT - 1) == [401] * (ACCOUNT_LIMIT - 1)
    assert login(client, email, password).status_code == 200


def test_successful_login_does_not_clear_the_ip_counter(
    client: TestClient, redis_client: Redis
):
    email, password = registered_user(client)
    fail(client, email, 2)

    assert login(client, email, password).status_code == 200

    assert redis_client.get(ip_key(CLIENT_IP)) == "2"


# --- counters in Redis -------------------------------------------------------


def test_counters_expire_automatically(client: TestClient, redis_client: Redis):
    email = new_email()

    fail(client, email, 1)
    first_ttl = redis_client.ttl(account_key(email))
    fail(client, email, 2)

    for key in (account_key(email), ip_key(CLIENT_IP)):
        assert redis_client.get(key) == "3"
        assert 0 < redis_client.ttl(key) <= WINDOW_SECONDS
    # Later failures do not push the expiry back: the window is fixed.
    assert redis_client.ttl(account_key(email)) <= first_ttl


def test_redis_keys_do_not_contain_the_email_address(
    client: TestClient, redis_client: Redis
):
    email = new_email()
    fail(client, email, 1)

    keys = list(redis_client.scan_iter(match=f"{KEY_PREFIX}:*"))

    assert len(keys) == 2
    assert all(email not in key and email.split("@")[0] not in key for key in keys)


def make_limiter(
    redis_client: Redis, *, account_limit: int = ACCOUNT_LIMIT, ip_limit: int = 100
) -> LoginRateLimiter:
    return LoginRateLimiter(
        redis_client,
        LoginRateLimits(
            window_seconds=WINDOW_SECONDS,
            max_failures_per_account=account_limit,
            max_failures_per_ip=ip_limit,
        ),
    )


def reserve(limiter: LoginRateLimiter, email: str, ip: str = CLIENT_IP) -> bool:
    try:
        limiter.reserve_attempt(email, ip)
    except TooManyAttemptsError:
        return False
    return True


def test_concurrent_attempts_are_all_counted(redis_client: Redis):
    # 50 reservations from 10 threads must give exactly 50, with an expiry.
    limiter = make_limiter(redis_client, account_limit=10_000, ip_limit=10_000)
    email = new_email()

    with ThreadPoolExecutor(max_workers=10) as pool:
        allowed = list(pool.map(lambda _: reserve(limiter, email), range(50)))

    assert allowed == [True] * 50
    for key in (account_key(email), ip_key(CLIENT_IP)):
        assert redis_client.get(key) == "50"
        assert 0 < redis_client.ttl(key) <= WINDOW_SECONDS


def test_simultaneous_attempts_cannot_exceed_the_account_limit(redis_client: Redis):
    """The race this design closes: many attempts arriving together.

    All 40 threads wait at a barrier and reserve at the same moment. With
    check-then-count they would all have passed the check. Exactly the
    limit may get through.
    """
    limiter = make_limiter(redis_client, ip_limit=10_000)
    email = new_email()
    threads = 40
    barrier = Barrier(threads)

    def attempt(_: int) -> bool:
        barrier.wait()
        return reserve(limiter, email)

    with ThreadPoolExecutor(max_workers=threads) as pool:
        allowed = list(pool.map(attempt, range(threads)))

    assert sum(allowed) == ACCOUNT_LIMIT
    # Refused attempts change nothing: neither counter went past what was
    # allowed through.
    assert redis_client.get(account_key(email)) == str(ACCOUNT_LIMIT)
    assert redis_client.get(ip_key(CLIENT_IP)) == str(ACCOUNT_LIMIT)


def test_simultaneous_attempts_cannot_exceed_the_ip_limit(redis_client: Redis):
    # Each thread tries a different account from the same address.
    limiter = make_limiter(redis_client, ip_limit=SMALL_IP_LIMIT)
    threads = 30
    barrier = Barrier(threads)

    def attempt(_: int) -> bool:
        barrier.wait()
        return reserve(limiter, new_email())

    with ThreadPoolExecutor(max_workers=threads) as pool:
        allowed = list(pool.map(attempt, range(threads)))

    assert sum(allowed) == SMALL_IP_LIMIT
    assert redis_client.get(ip_key(CLIENT_IP)) == str(SMALL_IP_LIMIT)


def test_simultaneous_wrong_passwords_through_the_api_cannot_exceed_the_limit(
    settings: Settings,
):
    """End to end: a burst of parallel wrong guesses at one account gets
    exactly the limit's worth of password checks; the rest are refused."""
    requests = 12
    barrier = Barrier(requests)

    with api_client(settings) as shared:
        email, _ = registered_user(shared)

        def guess(_: int) -> int:
            barrier.wait()
            return login(shared, email, "wrong-password").status_code

        with ThreadPoolExecutor(max_workers=requests) as pool:
            statuses = sorted(pool.map(guess, range(requests)))

    assert statuses == [401] * ACCOUNT_LIMIT + [429] * (requests - ACCOUNT_LIMIT)


def test_an_attempt_refused_by_one_limit_is_not_counted_on_the_other(
    redis_client: Redis,
):
    limiter = make_limiter(redis_client)
    email = new_email()
    for _ in range(ACCOUNT_LIMIT):
        assert reserve(limiter, email)

    assert not reserve(limiter, email)
    assert not reserve(limiter, email)

    assert redis_client.get(account_key(email)) == str(ACCOUNT_LIMIT)
    assert redis_client.get(ip_key(CLIENT_IP)) == str(ACCOUNT_LIMIT)


def test_releasing_a_successful_attempt_takes_exactly_one_off_the_ip_counter(
    redis_client: Redis,
):
    limiter = make_limiter(redis_client)
    email = new_email()
    for _ in range(3):
        limiter.reserve_attempt(email, CLIENT_IP)
    ttl_before = redis_client.ttl(ip_key(CLIENT_IP))

    limiter.release_successful_attempt(email, CLIENT_IP)

    assert redis_client.exists(account_key(email)) == 0
    assert redis_client.get(ip_key(CLIENT_IP)) == "2"
    # Still expiring, and not given a fresh window.
    assert 0 < redis_client.ttl(ip_key(CLIENT_IP)) <= ttl_before


def test_a_first_time_successful_login_leaves_no_counters_behind(
    client: TestClient, redis_client: Redis
):
    email, password = registered_user(client)

    assert login(client, email, password).status_code == 200

    assert list(redis_client.scan_iter(match=f"{KEY_PREFIX}:*")) == []


def test_releasing_never_makes_a_counter_negative(redis_client: Redis):
    limiter = make_limiter(redis_client)
    email = new_email()

    limiter.release_successful_attempt(email, CLIENT_IP)
    limiter.release_successful_attempt(email, CLIENT_IP)

    assert redis_client.exists(ip_key(CLIENT_IP)) == 0
    assert reserve(limiter, email)
    assert redis_client.get(ip_key(CLIENT_IP)) == "1"


def test_a_counter_that_lost_its_expiry_is_given_one_again(redis_client: Redis):
    limiter = make_limiter(redis_client)
    email = new_email()
    redis_client.set(account_key(email), 2)  # no expiry: must not last for ever
    assert redis_client.ttl(account_key(email)) == -1

    limiter.reserve_attempt(email, CLIENT_IP)

    assert redis_client.get(account_key(email)) == "3"
    assert 0 < redis_client.ttl(account_key(email)) <= WINDOW_SECONDS


def test_a_full_counter_that_lost_its_expiry_does_not_block_for_ever(
    redis_client: Redis,
):
    limiter = make_limiter(redis_client)
    email = new_email()
    redis_client.set(account_key(email), ACCOUNT_LIMIT)

    with pytest.raises(TooManyAttemptsError) as raised:
        limiter.reserve_attempt(email, CLIENT_IP)

    assert raised.value.retry_after == WINDOW_SECONDS
    assert 0 < redis_client.ttl(account_key(email)) <= WINDOW_SECONDS


def test_retry_after_is_the_time_left_in_the_window(redis_client: Redis):
    limiter = make_limiter(redis_client)
    email = new_email()
    for _ in range(ACCOUNT_LIMIT):
        limiter.reserve_attempt(email, CLIENT_IP)
    redis_client.expire(account_key(email), 120)

    with pytest.raises(TooManyAttemptsError) as raised:
        limiter.reserve_attempt(email, CLIENT_IP)

    assert 118 <= raised.value.retry_after <= 120


# --- per IP ------------------------------------------------------------------


def test_one_ip_failing_against_many_accounts_is_refused(
    ip_limited_settings: Settings,
):
    with api_client(ip_limited_settings) as client:
        statuses = [
            login(client, new_email(), "wrong-password").status_code
            for _ in range(SMALL_IP_LIMIT)
        ]
        assert statuses == [401] * SMALL_IP_LIMIT

        # A brand new address, with no failures of its own, is refused.
        assert_limited(login(client, new_email(), "wrong-password"))


def test_ip_limit_also_blocks_a_correct_password_from_that_ip(
    ip_limited_settings: Settings,
):
    with api_client(ip_limited_settings) as client:
        email, password = registered_user(client)
        for _ in range(SMALL_IP_LIMIT):
            login(client, new_email(), "wrong-password")

        assert_limited(login(client, email, password))


def test_ip_limit_does_not_affect_other_ip_addresses(ip_limited_settings: Settings):
    with api_client(ip_limited_settings) as attacker:
        email, password = registered_user(attacker)
        for _ in range(SMALL_IP_LIMIT):
            login(attacker, new_email(), "wrong-password")

    with api_client(ip_limited_settings, client_ip=OTHER_CLIENT_IP) as bystander:
        assert login(bystander, email, password).status_code == 200


# --- forwarding headers ------------------------------------------------------


def test_spoofed_forwarding_headers_do_not_escape_the_ip_limit(
    ip_limited_settings: Settings, redis_client: Redis
):
    # No proxy is trusted here, so a client rotating these headers is still
    # counted under its real address.
    with api_client(ip_limited_settings) as client:
        for attempt in range(SMALL_IP_LIMIT):
            spoofed = {
                "X-Forwarded-For": f"10.1.1.{attempt}",
                "X-Real-IP": f"10.2.2.{attempt}",
            }
            login(client, new_email(), "wrong-password", headers=spoofed)

        assert redis_client.get(ip_key(CLIENT_IP)) == str(SMALL_IP_LIMIT)
        assert redis_client.exists(ip_key("10.2.2.0")) == 0
        assert_limited(
            login(
                client, new_email(), "wrong-password", headers={"X-Real-IP": "10.9.9.9"}
            )
        )


def test_x_real_ip_is_used_when_the_request_comes_from_the_trusted_proxy(
    ip_limited_settings: Settings, redis_client: Redis
):
    # Here the test client plays the part of our Nginx.
    proxied = ip_limited_settings.model_copy(update={"trusted_proxy_hosts": CLIENT_IP})

    with api_client(proxied) as proxy:
        for _ in range(SMALL_IP_LIMIT):
            login(
                proxy, new_email(), "wrong-password", headers={"X-Real-IP": "192.0.2.1"}
            )

        # The real client behind the proxy is limited, not the proxy itself.
        assert redis_client.get(ip_key("192.0.2.1")) == str(SMALL_IP_LIMIT)
        assert redis_client.exists(ip_key(CLIENT_IP)) == 0
        assert_limited(
            login(
                proxy, new_email(), "wrong-password", headers={"X-Real-IP": "192.0.2.1"}
            )
        )
        other = login(
            proxy, new_email(), new_password(), headers={"X-Real-IP": "192.0.2.2"}
        )
        assert other.status_code == 401
