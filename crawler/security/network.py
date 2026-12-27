"""Server-side request forgery (SSRF) defenses for the collection client.

The guard operates at two layers:

1. **Policy layer** — before a request is issued, the host must be an exact
   member of the source's ``allowed_hosts`` and the URL must be HTTPS.
2. **Connect layer** — the DNS answer is resolved *by us*, filtered against
   every non-public address range (IPv4, IPv6, IPv4-mapped, 6to4, Teredo), and
   the socket then connects to that already-validated literal address. Because
   the connection target is the address we checked, a second DNS answer (the
   classic rebinding trick) cannot redirect the connection.

Hostname verification and certificate validation still use the original
hostname: the HTTP stack passes ``server_hostname`` to TLS independently of the
address we connect to.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field

IP = ipaddress.IPv4Address | ipaddress.IPv6Address

# Ranges that must never be reachable from the crawler.
_NON_PUBLIC_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8",  # "this" network
        "10.0.0.0/8",
        "100.64.0.0/10",  # CGNAT; used for cloud metadata on some platforms
        "127.0.0.0/8",
        "169.254.0.0/16",  # link-local, incl. 169.254.169.254
        "172.16.0.0/12",
        "192.0.0.0/24",  # IETF protocol assignments
        "192.0.2.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",  # benchmarking
        "198.51.100.0/24",
        "203.0.113.0/24",
        "224.0.0.0/4",  # multicast
        "240.0.0.0/4",  # reserved
        "::/128",
        "::1/128",
        "::ffff:0:0/96",  # IPv4-mapped IPv6
        "64:ff9b::/96",  # NAT64 — reaches an IPv4 target
        "100::/64",  # Discard-only
        "2001:db8::/32",
        "2002::/16",  # 6to4 — embeds an IPv4 destination
        "fc00::/7",  # unique local
        "fe80::/10",  # link local
        "ff00::/8",
    )
)

_LOCAL_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "metadata",
        "metadata.google.internal",
        "instance",
        "ip6-localhost",
        "ip6-loopback",
    }
)
_TLDLESS_RE = re.compile(r"^[^.]*$")


class BlockedTarget(RuntimeError):
    """Raised whenever a network target fails the egress policy."""


def parse_ip(text: str) -> IP:
    return ipaddress.ip_address(text.strip("[]"))


def embedded_v4(ip: IP) -> IP:
    """Unwrap tunnel/transition forms so an encoded private target cannot hide."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        packed = ip.packed
        if ip in ipaddress.ip_network("2002::/16"):
            return ipaddress.IPv4Address(packed[2:6])
        if ip in ipaddress.ip_network("2001::/32"):  # Teredo: client, then server IPv4 inverted
            return ipaddress.IPv4Address(bytes(~b for b in packed[12:16]))
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            return ipaddress.IPv4Address(packed[12:16])
    return ip


def is_public_ip(ip: IP | str) -> bool:
    """True only for globally routable unicast addresses."""
    addr = parse_ip(str(ip)) if isinstance(ip, str) else ip
    for candidate in {addr, embedded_v4(addr)}:
        if candidate.is_multicast or candidate.is_reserved or candidate.is_unspecified:
            return False
        if candidate.is_loopback or candidate.is_link_local or candidate.is_private:
            return False
        for net in _NON_PUBLIC_NETWORKS:
            if candidate.version == net.version and candidate in net:
                return False
        if isinstance(candidate, ipaddress.IPv4Address) and candidate.packed == b"\x00\x00\x00\x00":
            return False
    return True


def is_public_name(host: str) -> bool:
    lowered = host.lower().rstrip(".")
    if lowered in _LOCAL_HOSTNAMES:
        return False
    if lowered.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        return False
    if _TLDLESS_RE.match(lowered):
        return False
    if _looks_like_ip(lowered):
        return False
    return True


def _looks_like_ip(host: str) -> bool:
    try:
        parse_ip(host)
    except ValueError:
        return False
    return True


@dataclass(slots=True)
class GuardPolicy:
    """Everything the connect layer is allowed to do."""

    allowed_hosts: frozenset[str] = frozenset()
    allowed_paths: tuple[str, ...] = ()
    require_https: bool = True
    max_port: int = 443
    blocked_reasons: list[str] = field(default_factory=list)
    # Networks belonging to a local transparent proxy that answers DNS with
    # synthetic addresses (fake-IP TUN mode). Empty by default. Granting one is a
    # deliberate, logged narrowing of the SSRF guarantee: the destination is then
    # chosen by that proxy rather than by an address we validated.
    tunnel_ranges: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = ()

    def check_host(self, host: str) -> str:
        lowered = host.lower().rstrip(".")
        if not is_public_name(lowered):
            raise BlockedTarget(f"host {lowered!r} is not a public hostname")
        if self.allowed_hosts and lowered not in self.allowed_hosts:
            raise BlockedTarget(f"host {lowered!r} is not in the approved allowlist")
        return lowered

    def check_path(self, path: str) -> None:
        if not self.allowed_paths:
            return
        # robots.txt is how a site states its terms, so it has to be readable even
        # when the review is scoped to a couple of channels.
        if path == "/robots.txt":
            return
        # A reviewed page is exact. Only directory entries authorize descendants.
        # A same-host redirect must not turn /competitions into /competitions-old.
        if not any(
            path == p or (p.endswith("/") and path.startswith(p)) for p in self.allowed_paths
        ):
            raise BlockedTarget(f"path {path!r} is outside the approved prefix set")

    def classify(self, ip: IP) -> str:
        """ "public", "tunnel" or "denied" for a resolved address."""
        if is_public_ip(ip):
            return "public"
        if any(ip.version == net.version and ip in net for net in self.tunnel_ranges):
            return "tunnel"
        return "denied"


def parse_cidrs(values: list[str]) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    """Parse configured tunnel networks, refusing ones that would widen the hole."""
    out = []
    for raw in values:
        try:
            net = ipaddress.ip_network(raw.strip(), strict=False)
        except ValueError as exc:
            raise BlockedTarget(f"invalid tunnel range {raw!r}: {exc}") from exc
        if net.version == 4 and net.prefixlen < 12:
            raise BlockedTarget(f"tunnel range {net} is too broad for a synthetic address pool")
        if net.version == 6 and net.prefixlen < 29:
            raise BlockedTarget(f"tunnel range {net} is too broad for a synthetic address pool")
        for forbidden in (
            "127.0.0.0/8",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "169.254.0.0/16",
            "100.64.0.0/10",
            "224.0.0.0/4",
            "240.0.0.0/4",
            "192.0.2.0/24",
            "198.51.100.0/24",
            "203.0.113.0/24",
            "::1/128",
            "fc00::/7",
            "fe80::/10",
        ):
            deny = ipaddress.ip_network(forbidden)
            if net.version == deny.version and (net.subnet_of(deny) or deny.subnet_of(net)):
                raise BlockedTarget(f"tunnel range {net} would re-permit {forbidden}")
        out.append(net)
    return tuple(out)


def filter_addresses(host: str, port: int, policy: GuardPolicy) -> list[tuple]:
    """Resolve and return only the sockaddrs that pass the egress policy."""
    checked_host = policy.check_host(host)
    try:
        infos = socket.getaddrinfo(checked_host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BlockedTarget(f"DNS resolution failed for {checked_host!r}: {exc.strerror}") from exc
    if not infos:
        raise BlockedTarget(f"no addresses for {checked_host!r}")

    accepted: list[tuple] = []
    rejected: list[str] = []
    for family, socktype, proto, _canon, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0].split("%", 1)[0])
        verdict = policy.classify(ip)
        if verdict == "denied":
            rejected.append(str(ip))
            continue
        accepted.append((family, socktype, proto, "", sockaddr))
    if not accepted:
        detail = ", ".join(rejected) or "none returned"
        raise BlockedTarget(f"{checked_host!r} resolved only to non-public addresses: {detail}")
    # Deterministic order, so a run pins the same candidate every time.
    accepted.sort(key=lambda item: (str(item[4][0]), item[0]))
    return accepted


DEFAULT_POLICY = GuardPolicy()

__all__ = [
    "DEFAULT_POLICY",
    "BlockedTarget",
    "GuardPolicy",
    "filter_addresses",
    "is_public_ip",
    "is_public_name",
]
