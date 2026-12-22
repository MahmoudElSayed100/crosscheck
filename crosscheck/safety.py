"""Network guard: the page reader may only reach public addresses."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpcore

# IPv6 ranges that can carry a private IPv4 address inside them
EMBEDDING = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "::/96", "fec0::/10",
                                                 "2002::/16", "2001::/32")]


class Blocked(Exception):
    pass


def is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if addr.version == 6 and any(addr in net for net in EMBEDDING):
        return False
    return addr.is_global and not addr.is_multicast


async def resolve_public(host: str, port: int) -> str:
    """Return one address for host, refusing if any of its addresses is not public."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise Blocked(f"cannot resolve {host}") from e
    addresses = [info[4][0] for info in infos]
    if not addresses or not all(is_public(a) for a in addresses):
        raise Blocked(f"{host} is not a public address")
    return addresses[0]


def check_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise Blocked("only http and https are allowed")
    if not parts.hostname or parts.username or parts.password:
        raise Blocked("bad URL")
    if parts.port not in (None, 80, 443):
        raise Blocked("unusual port")
    try:
        ipaddress.ip_address(parts.hostname)
    except ValueError:
        return url
    if not is_public(parts.hostname):
        raise Blocked("private address")
    return url


class GuardedBackend(httpcore.AsyncNetworkBackend):
    """Resolves at connect time and connects to the checked address, so DNS rebinding cannot slip past."""

    def __init__(self) -> None:
        self._inner = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        ip = await resolve_public(host, port)
        return await self._inner.connect_tcp(ip, port, timeout, local_address, socket_options)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise Blocked("unix sockets are not allowed")

    async def sleep(self, seconds):
        await self._inner.sleep(seconds)
