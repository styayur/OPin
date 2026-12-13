"""Address and policy rules: what the connect layer is allowed to dial."""

from __future__ import annotations

import ipaddress

import pytest

from crawler.security.network import (
    BlockedTarget,
    GuardPolicy,
    embedded_v4,
    filter_addresses,
    is_public_ip,
    is_public_name,
    parse_cidrs,
)


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "127.0.0.53",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "100.64.0.1",
        "240.0.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "::",
    ],
)
def test_non_public_addresses_are_blocked(ip: str) -> None:
    assert is_public_ip(ip) is False


@pytest.mark.parametrize("ip", ["93.184.216.34", "2606:4700:4700::1111", "8.8.8.8"])
def test_public_addresses_pass(ip: str) -> None:
    assert is_public_ip(ip) is True


@pytest.mark.parametrize(
    "spelled",
    [
        "::ffff:127.0.0.1",
        "::127.0.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
        "::1",
    ],
)
def test_embedded_ipv4_is_unwrapped_before_trust(spelled: str) -> None:
    ip = ipaddress.ip_address(spelled)
    inner = embedded_v4(ip)
    assert is_public_ip(inner) is False


def test_ipv4_mapped_loopback_is_caught() -> None:
    assert is_public_ip("::ffff:169.254.169.254") is False


@pytest.mark.parametrize(
    "name",
    [
        "localhost",
        "intranet",
        "router",
        "server.local",
        "ci.internal",
        "box.lan",
        "127.0.0.1",
        "[::1]",
    ],
)
def test_non_public_host_names_are_rejected(name: str) -> None:
    assert is_public_name(name) is False


def test_public_host_names_pass() -> None:
    assert is_public_name("www.mlh.com") is True
    assert is_public_name("cie.org.cn") is True


def test_policy_requires_an_exact_allowlisted_host() -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"www.mlh.com"}))
    assert policy.check_host("www.mlh.com") == "www.mlh.com"
    with pytest.raises(BlockedTarget):
        policy.check_host("mlh.com")
    with pytest.raises(BlockedTarget):
        policy.check_host("evil-www.mlh.com")
    with pytest.raises(BlockedTarget):
        policy.check_host("attacker.example")


def test_policy_blocks_metadata_hosts_even_when_allowlisted() -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"169.254.169.254"}))
    with pytest.raises(BlockedTarget):
        policy.check_host("169.254.169.254")


def test_path_rules() -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"a.example.org"}), allowed_paths=("/news/",))
    policy.check_path("/news/2026/x.html")
    with pytest.raises(BlockedTarget):
        policy.check_path("/admin/delete")
    # Reading the site's terms is what makes the rest of the path rule legitimate.
    policy.check_path("/robots.txt")


def test_tunnel_grant_is_narrow_and_explicit() -> None:
    ranges = parse_cidrs(["198.18.0.0/15"])
    policy = GuardPolicy(allowed_hosts=frozenset({"a.example.org"}), tunnel_ranges=ranges)
    assert policy.classify(ipaddress.ip_address("198.18.0.42")) == "tunnel"
    assert policy.classify(ipaddress.ip_address("93.184.216.34")) == "public"
    assert policy.classify(ipaddress.ip_address("10.0.0.1")) == "denied"


def test_a_policy_without_a_grant_denies_the_fake_ip_pool() -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"a.example.org"}))
    assert policy.classify(ipaddress.ip_address("198.18.0.42")) == "denied"


@pytest.mark.parametrize(
    "greedy",
    [
        ["0.0.0.0/0"],
        ["::/0"],
        ["127.0.0.0/8"],
        ["10.0.0.0/8"],
        ["169.254.0.0/16"],
        ["198.18.0.0/8"],
        ["224.0.0.0/4"],
    ],
)
def test_overbroad_tunnel_ranges_are_refused(greedy: list[str]) -> None:
    with pytest.raises(BlockedTarget):
        parse_cidrs(greedy)


def test_unparseable_cidr_is_refused() -> None:
    with pytest.raises(BlockedTarget):
        parse_cidrs(["not-a-network"])


def test_filter_addresses_sorts_and_validates(monkeypatch: pytest.MonkeyPatch) -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"a.example.org"}))
    answers = [
        ("family", 2, 0, "", ("10.0.0.1", 443)),
        ("family", 2, 0, "", ("93.184.216.34", 443)),
        ("family", 2, 0, "", ("127.0.0.1", 443)),
    ]
    monkeypatch.setattr(
        "crawler.security.network.socket.getaddrinfo",
        lambda host, port, *a, **k: list(answers),
    )
    kept = filter_addresses("a.example.org", 443, policy)
    assert [s[4][0] for s in kept] == ["93.184.216.34"]


def test_filter_addresses_refuses_a_host_with_only_private_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({"a.example.org"}))
    monkeypatch.setattr(
        "crawler.security.network.socket.getaddrinfo",
        lambda host, port, *a, **k: [("family", 2, 0, "", ("192.168.9.9", 443))],
    )
    with pytest.raises(BlockedTarget):
        filter_addresses("a.example.org", 443, policy)


def test_filter_addresses_honours_a_tunnel_grant(monkeypatch: pytest.MonkeyPatch) -> None:
    policy = GuardPolicy(
        allowed_hosts=frozenset({"a.example.org"}),
        tunnel_ranges=parse_cidrs(["198.18.0.0/15"]),
    )
    monkeypatch.setattr(
        "crawler.security.network.socket.getaddrinfo",
        lambda host, port, *a, **k: [("family", 2, 0, "", ("198.18.0.11", 443))],
    )
    kept = filter_addresses("a.example.org", 443, policy)
    assert [s[4][0] for s in kept] == ["198.18.0.11"]
