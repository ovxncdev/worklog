"""Which address a request is attributed to, and when headers are believed."""

from starlette.requests import Request

from worklog.core.client_ip import (
    PROXY_RESOLUTION_TTL_SECONDS,
    UNKNOWN_CLIENT,
    ClientIPResolver,
)

PROXY = "172.20.0.5"
ATTACKER = "203.0.113.50"
REAL_CLIENT = "198.51.100.7"


def make_request(peer: str | None, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "headers": [
            (name.lower().encode(), value.encode())
            for name, value in (headers or {}).items()
        ],
        "client": (peer, 40000) if peer is not None else None,
    }
    return Request(scope)


def test_without_trusted_proxies_the_peer_is_the_client():
    resolver = ClientIPResolver(())

    assert resolver.client_ip(make_request(ATTACKER)) == ATTACKER


def test_forwarding_headers_from_an_untrusted_peer_are_ignored():
    resolver = ClientIPResolver((PROXY,))
    spoofed = {
        "X-Real-IP": "10.0.0.1",
        "X-Forwarded-For": "10.0.0.1, 10.0.0.2",
        "Forwarded": "for=10.0.0.1",
    }

    assert resolver.client_ip(make_request(ATTACKER, spoofed)) == ATTACKER


def test_forwarding_headers_are_ignored_when_no_proxy_is_configured():
    resolver = ClientIPResolver(())

    request = make_request(PROXY, {"X-Real-IP": REAL_CLIENT})

    assert resolver.client_ip(request) == PROXY


def test_x_real_ip_from_a_trusted_proxy_is_used():
    resolver = ClientIPResolver((PROXY,))

    request = make_request(PROXY, {"X-Real-IP": REAL_CLIENT})

    assert resolver.client_ip(request) == REAL_CLIENT


def test_x_forwarded_for_is_never_read_even_from_a_trusted_proxy():
    resolver = ClientIPResolver((PROXY,))

    request = make_request(PROXY, {"X-Forwarded-For": REAL_CLIENT})

    assert resolver.client_ip(request) == PROXY


def test_invalid_x_real_ip_from_a_trusted_proxy_falls_back_to_the_peer():
    resolver = ClientIPResolver((PROXY,))

    for value in ("not-an-ip", "", "1.2.3.4, 5.6.7.8", "999.1.1.1"):
        request = make_request(PROXY, {"X-Real-IP": value})
        assert resolver.client_ip(request) == PROXY


def test_trusted_proxy_can_be_given_as_a_host_name():
    resolver = ClientIPResolver(
        ("frontend",),
        resolve_host=lambda host: {PROXY} if host == "frontend" else set(),
    )

    assert (
        resolver.client_ip(make_request(PROXY, {"X-Real-IP": REAL_CLIENT}))
        == REAL_CLIENT
    )
    assert (
        resolver.client_ip(make_request(ATTACKER, {"X-Real-IP": REAL_CLIENT}))
        == ATTACKER
    )


def test_host_name_that_does_not_resolve_trusts_nobody():
    resolver = ClientIPResolver(("frontend",), resolve_host=lambda _host: set())

    request = make_request(PROXY, {"X-Real-IP": REAL_CLIENT})

    assert resolver.client_ip(request) == PROXY


def test_proxy_addresses_are_cached_then_refreshed():
    now = [0.0]
    calls: list[str] = []
    addresses = {PROXY}

    def resolve(host: str) -> set[str]:
        calls.append(host)
        return set(addresses)

    resolver = ClientIPResolver(
        ("frontend",), resolve_host=resolve, clock=lambda: now[0]
    )
    request = make_request(PROXY, {"X-Real-IP": REAL_CLIENT})

    assert resolver.client_ip(request) == REAL_CLIENT
    assert resolver.client_ip(request) == REAL_CLIENT
    assert len(calls) == 1

    # The proxy container is recreated with a new address.
    addresses.clear()
    addresses.add("172.20.0.9")
    now[0] = PROXY_RESOLUTION_TTL_SECONDS + 1

    assert resolver.client_ip(request) == PROXY  # old address no longer trusted
    assert len(calls) == 2


def test_ipv4_mapped_ipv6_peer_is_the_same_client_as_its_ipv4_form():
    resolver = ClientIPResolver((PROXY,))

    assert resolver.client_ip(make_request(f"::ffff:{ATTACKER}")) == ATTACKER
    request = make_request(f"::ffff:{PROXY}", {"X-Real-IP": REAL_CLIENT})
    assert resolver.client_ip(request) == REAL_CLIENT


def test_missing_or_non_ip_peer_is_never_trusted():
    resolver = ClientIPResolver((PROXY, "testclient"))

    assert resolver.client_ip(make_request(None)) == UNKNOWN_CLIENT
    request = make_request("testclient", {"X-Real-IP": REAL_CLIENT})
    assert resolver.client_ip(request) == "testclient"
