"""Login rate limiting, backed by Redis.

This is the only thing Redis is used for in Worklog.

What is counted
---------------
Failed login attempts, in two independent counters:

- per account: keyed by a hash of the normalized email address. It counts
  attempts against addresses that are not registered too, so the limiter
  behaves identically whether or not an account exists.
- per client IP address: catches one client trying many different accounts.

Each counter is a fixed window: the first attempt creates the key with a
time-to-live of the window length, later ones increment it, and Redis
deletes it when the window ends. Once a counter reaches its limit, further
attempts are refused until then.

Counting before checking the password
-------------------------------------
An attempt is counted *before* its password is verified, and the count is
taken back only if the password turns out to be right:

1. ``reserve_attempt``: one Lua script looks at both counters. If either
   has reached its limit, the attempt is refused and nothing changes.
   Otherwise both are incremented. Redis runs the script atomically, so
   "is there room?" and "take the place" cannot be separated.
2. The password is verified (slow on purpose: Argon2id).
3. Wrong password: nothing more to do, the attempt is already counted.
   Right password: ``release_successful_attempt`` clears the account
   counter and takes this one attempt back off the IP counter.

Earlier versions checked first and counted afterwards. Between the two lay
the slow password check, so any number of requests sent at the same moment
all passed the check before the first failure was recorded: a burst of
parallel guesses could exceed the limit. Now at most ``limit`` attempts can
be in progress or failed within a window, however they are timed.

The price: an attempt in progress counts as a failure until it succeeds.
Parallel logins for an account that is one failure from its limit can see
a correct password refused with 429. A request that dies between steps 1
and 3 stays counted. Both err on the side of refusing.

Every write also sets the expiry in the same script, so a crash or dropped
connection can never leave a counter that lasts for ever.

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

# Check both counters and, only if both have room, count this attempt on
# both. One script, so no other command can run between check and count.
#
# KEYS[1] = account counter, KEYS[2] = IP counter
# ARGV[1] = window length in seconds
# ARGV[2] = account limit, ARGV[3] = IP limit
# Returns {1, 0} if the attempt may proceed, {0, seconds to wait} if not.
_RESERVE_ATTEMPT = """
local window = tonumber(ARGV[1])
local retry_after = 0
for i = 1, 2 do
    local count = tonumber(redis.call('GET', KEYS[i]) or '0')
    if count >= tonumber(ARGV[i + 1]) then
        local ttl = redis.call('TTL', KEYS[i])
        if ttl < 0 then
            -- A counter without an expiry should not exist. Give it one
            -- rather than blocking for ever.
            redis.call('EXPIRE', KEYS[i], window)
            ttl = window
        end
        if ttl < 1 then ttl = 1 end
        if ttl > retry_after then retry_after = ttl end
    end
end
if retry_after > 0 then
    return {0, retry_after}
end
for i = 1, 2 do
    local count = redis.call('INCR', KEYS[i])
    if count == 1 or redis.call('TTL', KEYS[i]) < 0 then
        redis.call('EXPIRE', KEYS[i], window)
    end
end
return {1, 0}
"""

# After a successful login: forget the account's failures, and take this
# one attempt back off the IP counter (DECR keeps the expiry). The IP
# counter is not cleared: one valid login must not erase the record of
# that address attacking other accounts.
#
# KEYS[1] = account counter, KEYS[2] = IP counter
_RELEASE_SUCCESSFUL_ATTEMPT = """
redis.call('DEL', KEYS[1])
local count = tonumber(redis.call('GET', KEYS[2]) or '0')
if count <= 1 then
    redis.call('DEL', KEYS[2])
else
    redis.call('DECR', KEYS[2])
end
return 1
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

    def reserve_attempt(self, normalized_email: str, client_ip: str) -> None:
        """Count this attempt, or raise if either limit is already reached.

        Call before verifying the password. Atomic: of any number of
        simultaneous callers, only as many as there is room for get through.
        """
        try:
            allowed, retry_after = self._redis.eval(
                _RESERVE_ATTEMPT,
                2,
                account_key(normalized_email),
                ip_key(client_ip),
                self._limits.window_seconds,
                self._limits.max_failures_per_account,
                self._limits.max_failures_per_ip,
            )
        except RedisError as error:
            logger.warning(
                "Login refused: rate limiter unavailable (%s)", type(error).__name__
            )
            raise RateLimiterUnavailableError from error
        if not allowed:
            raise TooManyAttemptsError(int(retry_after))

    def release_successful_attempt(self, normalized_email: str, client_ip: str) -> None:
        """Undo the reservation after the password proved correct.

        Clears the account counter and takes one off the IP counter.

        If Redis fails here the login still succeeds. The password has
        already been verified; the attempt simply stays counted until the
        window ends.
        """
        try:
            self._redis.eval(
                _RELEASE_SUCCESSFUL_ATTEMPT,
                2,
                account_key(normalized_email),
                ip_key(client_ip),
            )
        except RedisError as error:
            logger.warning("Could not release login attempt (%s)", type(error).__name__)
