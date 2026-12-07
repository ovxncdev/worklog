"""Login rate limiting, backed by Redis.

This is the only thing Redis is used for in Worklog.

What is counted
---------------
Failed login attempts, in two independent counters:

- per account: keyed by a hash of the normalized email address. It counts
  attempts against addresses that are not registered too, so the limiter
  behaves identically whether or not an account exists.
- per client IP address: catches one client trying many different accounts.

Each counter is a fixed window: the first failure creates the key with a
time-to-live of the window length, later failures increment it, and Redis
deletes it when the window ends. Once a counter reaches its limit, further
attempts are refused until then.

Atomicity
---------
Incrementing and setting the expiry happen in one Lua script, which Redis
runs atomically. Two separate commands (INCR, then EXPIRE) could be split by
a crash or a dropped connection, leaving a counter that never expires and an
account locked for ever.

Redis outage
------------
Fail closed. If the limiter cannot be consulted, or a failure cannot be
recorded, the login attempt is refused with ``RateLimiterUnavailable``
(HTTP 503). Allowing logins without a working limiter would silently remove
the brute-force protection exactly when nobody is watching. Registration
and already-issued tokens do not use Redis and keep working.
"""

import hashlib
import logging
from dataclasses import dataclass

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

KEY_PREFIX = "login:fail"

# KEYS[1] = counter key, ARGV[1] = window length in seconds.
# The TTL repair covers a key that somehow exists without an expiry.
_INCREMENT_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if count == 1 or redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class TooManyAttemptsError(Exception):
    """A limit has been reached. ``retry_after`` is in seconds."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("too many failed login attempts")
        self.retry_after = retry_after


class RateLimiterUnavailableError(Exception):
    """Redis could not be reached, so the attempt cannot be allowed."""


@dataclass(frozen=True)
class LoginRateLimits:
    window_seconds: int
    max_failures_per_account: int
    max_failures_per_ip: int


def account_key(normalized_email: str) -> str:
    # Hashed so that email addresses are not stored in Redis.
    digest = hashlib.sha256(normalized_email.encode()).hexdigest()
    return f"{KEY_PREFIX}:account:{digest}"


def ip_key(client_ip: str) -> str:
    return f"{KEY_PREFIX}:ip:{client_ip}"


class LoginRateLimiter:
    def __init__(self, redis: Redis, limits: LoginRateLimits) -> None:
        self._redis = redis
        self._limits = limits

    def check(self, normalized_email: str, client_ip: str) -> None:
        """Raise if either counter has reached its limit."""
        keys_and_limits = (
            (account_key(normalized_email), self._limits.max_failures_per_account),
            (ip_key(client_ip), self._limits.max_failures_per_ip),
        )
        try:
            pipeline = self._redis.pipeline(transaction=False)
            for key, _ in keys_and_limits:
                pipeline.get(key)
                pipeline.ttl(key)
            results = pipeline.execute()
        except RedisError as error:
            logger.warning(
                "Login refused: rate limiter unavailable (%s)", type(error).__name__
            )
            raise RateLimiterUnavailableError from error

        retry_after = 0
        for index, (_, limit) in enumerate(keys_and_limits):
            count = int(results[index * 2] or 0)
            ttl = int(results[index * 2 + 1])
            if count >= limit:
                # A missing or absent TTL should not happen; assume a full
                # window rather than letting the client straight back in.
                remaining = ttl if ttl > 0 else self._limits.window_seconds
                retry_after = max(retry_after, remaining)
        if retry_after:
            raise TooManyAttemptsError(retry_after)

    def record_failure(self, normalized_email: str, client_ip: str) -> None:
        """Count one failed attempt against both the account and the IP."""
        try:
            for key in (account_key(normalized_email), ip_key(client_ip)):
                self._redis.eval(
                    _INCREMENT_WITH_EXPIRY, 1, key, self._limits.window_seconds
                )
        except RedisError as error:
            logger.warning(
                "Login refused: failure could not be recorded (%s)",
                type(error).__name__,
            )
            raise RateLimiterUnavailableError from error

    def clear_account(self, normalized_email: str) -> None:
        """Forget the account's failures after a successful login.

        The IP counter is deliberately left alone: one valid login must not
        wipe out the record of that address attacking other accounts.

        If Redis fails here the login still succeeds. The password has
        already been verified and the counter expires by itself.
        """
        try:
            self._redis.delete(account_key(normalized_email))
        except RedisError as error:
            logger.warning(
                "Could not clear login failure counter (%s)", type(error).__name__
            )
