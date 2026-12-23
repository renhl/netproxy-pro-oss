"""Local network helpers used by proxy and certificate routes."""

from __future__ import annotations

import ipaddress
import socket
from typing import Optional


_ROUTE_PROBE_TARGET = ("192.0.2.1", 80)


def is_usable_lan_ipv4(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False

    return (
        parsed.version == 4
        and not parsed.is_loopback
        and not parsed.is_link_local
        and not parsed.is_multicast
        and not parsed.is_unspecified
        and not parsed.is_reserved
    )


def discover_local_ipv4(default: Optional[str] = None) -> Optional[str]:
    """Pick a local IPv4 without contacting a public resolver."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            # UDP connect only asks the OS routing table; TEST-NET keeps the target non-public.
            probe.connect(_ROUTE_PROBE_TARGET)
            candidate = probe.getsockname()[0]
            if is_usable_lan_ipv4(candidate):
                return candidate
    except (OSError, ValueError):
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_DGRAM):
            candidate = info[4][0]
            if is_usable_lan_ipv4(candidate):
                return candidate
    except (OSError, ValueError):
        pass

    return default
