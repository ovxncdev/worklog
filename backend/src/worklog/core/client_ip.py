"""Working out which client a request really came from.

The address is used for IP-based login rate limiting, so it must not be
something a client can choose. Forwarding headers such as X-Forwarded-For
and X-Real-IP are plain request headers: anyone can send them. They are
believed only when the request arrived directly from a reverse proxy we
operate and have listed in ``WORKLOG_TRUSTED_PROXY_HOSTS``.

Rules
-----
1. The starting point is always the TCP peer address, which cannot be forged
   over an established connection.
2. If the peer is not a trusted proxy, the peer address is the client and
   every forwarding header is ignored.
3. If the peer is a trusted proxy, ``X-Real-IP`` is used, provided it holds
   one valid IP address. Our Nginx sets it to the address it saw and
   overwrites anything the client sent. X-Forwarded-For is never read.
"""

import ipaddress
import socket
import time
from collections.abc import Callable

from starlette.requests import Request

# How long resolved proxy addresses are remembered. Container addresses can
# change when a container is recreated; until the cache refreshes, the new
# address is simply untrusted, which is the safe direction.
PROXY_RESOLUTION_TTL_SECONDS = 60.0

UNKNOWN_CLIENT = "unknown"

Resolver = Callable[[str], set[str]]


def _resolve_host(host: str) -> set[str]:
    """The IP addresses a host name currently resolves to (empty on failure)."""
    try:
        results = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return set()
    return {str(result[4][0]) for result in results}


def _canonical_ip(value: str) -> str | None:
    """The normalized form of an IP address, or None if it is not one."""
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    # Treat an IPv4 address written in IPv6 form as the same client.
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return str(address)


class ClientIPResolver:
    """Resolves the client address of a request. One instance per app."""

    def __init__(
        self,
        trusted_proxies: tuple[str, ...],
        *,
        resolve_host: Resolver = _resolve_host,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._trusted_proxies = trusted_proxies
        self._resolve_host = resolve_host
        self._clock = clock
        self._cached_addresses: frozenset[str] = frozenset()
        self._cache_expires_at = 0.0

    def _trusted_addresses(self) -> frozenset[str]:
        if not self._trusted_proxies:
            return frozenset()
        now = self._clock()
        if now >= self._cache_expires_at:
            addresses: set[str] = set()
            for host in self._trusted_proxies:
                literal = _canonical_ip(host)
                if literal is not None:
                    addresses.add(literal)
                else:
                    for resolved in self._resolve_host(host):
                        canonical = _canonical_ip(resolved)
                        if canonical is not None:
                            addresses.add(canonical)
            self._cached_addresses = frozenset(addresses)
            self._cache_expires_at = now + PROXY_RESOLUTION_TTL_SECONDS
        return self._cached_addresses

    def client_ip(self, request: Request) -> str:
        peer = request.client.host if request.client else None
        if peer is None:
            return UNKNOWN_CLIENT
        peer_ip = _canonical_ip(peer)
        if peer_ip is None:
            # Not an IP address (for example a test transport). Use it as an
            # opaque identifier, and never treat it as a trusted proxy.
            return peer

        if peer_ip in self._trusted_addresses():
            forwarded = request.headers.get("x-real-ip")
            forwarded_ip = _canonical_ip(forwarded) if forwarded else None
            if forwarded_ip is not None:
                return forwarded_ip
        return peer_ip
