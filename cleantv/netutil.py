# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Network helpers that only ever talk to devices on the user's own network."""

from __future__ import annotations

import ipaddress
import socket
from typing import Tuple

OPEN = "open"
CLOSED = "closed"
FILTERED = "filtered"

# Deliberately narrower than ipaddress.is_private, which also accepts loopback,
# documentation and reserved ranges. A TV is always on one of these.
_HOME_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "fc00::/7",
        "fe80::/10",
    )
)


class AddressError(ValueError):
    """The value is not an IP address on a home network."""


def require_local_address(value: str) -> str:
    """Return ``value`` as a normalised IP string, or raise AddressError.

    Host names are refused on purpose: resolving them could point the tool at a
    machine outside the home network.
    """
    text = value.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    base, _, zone = text.partition("%")
    try:
        address = ipaddress.ip_address(base)
    except ValueError:
        raise AddressError(
            f"{value!r} is not an IP address. Use the TV's IP address, for example "
            "192.168.1.20 (on the TV: Network > Network Status)."
        ) from None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
        zone = ""
    if not any(address in network for network in _HOME_NETWORKS):
        raise AddressError(
            f"{address} is not a home-network address. cleantv only talks to devices on "
            "your own network (10.x.x.x, 172.16-31.x.x, 192.168.x.x or link-local)."
        )
    if zone and isinstance(address, ipaddress.IPv6Address) and address.is_link_local:
        return f"{address}%{zone}"
    return str(address)


def parse_host_port(value: str, default_port: int) -> Tuple[str, int]:
    """Split ``host``, ``host:port`` or ``[ipv6]:port`` and validate both parts."""
    text = value.strip()
    host, port = text, default_port
    if text.startswith("["):
        end = text.find("]")
        if end == -1:
            raise AddressError(f"Invalid address {value!r}.")
        host, rest = text[1:end], text[end + 1:]
        if rest:
            if not rest.startswith(":"):
                raise AddressError(f"Invalid address {value!r}.")
            port = _parse_port(rest[1:])
    elif text.count(":") == 1:
        host, port_text = text.split(":")
        port = _parse_port(port_text)
    return require_local_address(host), port


def _parse_port(text: str) -> int:
    if not text.isdigit() or not 1 <= int(text) <= 65535:
        raise AddressError(f"Invalid port {text!r}: use a number from 1 to 65535.")
    return int(text)


def tcp_probe(host: str, port: int, timeout: float = 1.0) -> str:
    """Try one TCP connection and close it at once. Nothing is sent."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return OPEN
    except ConnectionRefusedError:
        return CLOSED
    except OSError:
        return FILTERED
