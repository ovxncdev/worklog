"""Redis connection infrastructure.

Scope: Redis is used exclusively for temporary login rate-limiting
counters, which a later milestone adds. It is not a cache, a session store
or a queue, and PostgreSQL remains the only source of truth. The Redis
service is configured without persistence to match.
"""

from redis import Redis
from redis.backoff import ExponentialBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from worklog.core.config import Settings

# Seconds to wait on connect and on each command, so an unreachable Redis
# fails fast instead of hanging a request or the readiness probe.
SOCKET_TIMEOUT_SECONDS = 3

# A failed command is retried twice, a fraction of a second apart, to ride
# out a momentary blip. The library default (ten retries over several
# seconds) would keep a login request hanging during a real outage; failing
# quickly lets the caller apply its outage policy straight away.
RETRY_ATTEMPTS = 2
RETRY_BACKOFF = ExponentialBackoff(cap=0.2, base=0.05)


def create_redis_client(settings: Settings) -> Redis:
    """Create the client. No connection is opened until it is first used."""
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password.get_secret_value(),
        socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
        socket_timeout=SOCKET_TIMEOUT_SECONDS,
        retry=Retry(RETRY_BACKOFF, RETRY_ATTEMPTS),
        decode_responses=True,
    )


def is_redis_available(client: Redis) -> bool:
    """True when Redis answers PING."""
    try:
        return bool(client.ping())
    except RedisError:
        return False
