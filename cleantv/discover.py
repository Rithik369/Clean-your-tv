# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Find TVs on the home network with SSDP (the same discovery phones use to cast).

Safety rules:
* replies are accepted only from home-network addresses;
* a device description is fetched only over plain HTTP from the same address that
  replied, is capped in size, and XML with DOCTYPE or ENTITY declarations is refused.
"""

from __future__ import annotations

import http.client
import re
import socket
import time
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, Iterable, List, Optional
from xml.etree import ElementTree
from xml.parsers import expat

from cleantv.netutil import AddressError, require_local_address

SSDP_GROUP = ("239.255.255.250", 1900)
MAX_DESCRIPTION_BYTES = 64 * 1024
DEFAULT_TARGETS = (
    "ssdp:all",
    "urn:dial-multiscreen-org:service:dial:1",
    "roku:ecp",
)

_DESCRIPTION_FIELDS = {
    "friendlyName": "friendly_name",
    "manufacturer": "manufacturer",
    "modelName": "model_name",
    "modelNumber": "model_number",
}

# (needle, label); first match wins, so put specific vendors before generic ones.
_KINDS = (
    ("tizen", "Samsung TV (Tizen)"),
    ("samsung", "Samsung TV"),
    ("webos", "LG TV (webOS)"),
    ("lg electronics", "LG TV"),
    ("roku", "Roku"),
    ("sony", "Sony TV"),
    ("bravia", "Sony TV"),
    ("philips", "Philips TV"),
    ("hisense", "Hisense TV"),
    ("vidaa", "Hisense TV (VIDAA)"),
    ("tcl", "TCL TV"),
    ("vizio", "Vizio TV"),
    ("amazon", "Amazon Fire TV"),
    ("chromecast", "Google Cast device"),
    ("eureka", "Google Cast device"),
    ("google", "Google Cast device"),
    ("dial-multiscreen", "Smart TV or streaming device"),
    ("mediarenderer", "Media renderer (often a TV)"),
)


@dataclass
class Device:
    ip: str
    server: str = ""
    location: str = ""
    targets: List[str] = field(default_factory=list)
    friendly_name: str = ""
    manufacturer: str = ""
    model_name: str = ""
    model_number: str = ""
    description_error: str = ""

    @property
    def kind(self) -> str:
        return guess_kind(self)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["kind"] = self.kind
        return data


def build_msearch(target: str = "ssdp:all", mx: int = 2) -> bytes:
    return (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        f"MX: {mx}\r\n"
        f"ST: {target}\r\n"
        "\r\n"
    ).encode("ascii")


def parse_response(data: bytes) -> Optional[Dict[str, str]]:
    """Parse an SSDP search reply into upper-case headers, or None if it isn't one."""
    text = data[:8192].decode("utf-8", errors="replace")
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or not re.match(r"HTTP/1\.[01] 200\b", lines[0].strip(), re.IGNORECASE):
        return None
    headers: Dict[str, str] = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep and name.strip():
            headers[name.strip().upper()] = value.strip()[:512]
    return headers


def _refuse_dtd(*_args) -> None:
    raise ValueError("refusing a device description that declares a DOCTYPE or ENTITY")


def parse_description(body: bytes) -> Dict[str, str]:
    # Check with the parser itself, so a UTF-16 document can't hide its DOCTYPE.
    scanner = expat.ParserCreate()
    scanner.StartDoctypeDeclHandler = _refuse_dtd
    scanner.EntityDeclHandler = _refuse_dtd
    scanner.UnparsedEntityDeclHandler = _refuse_dtd
    try:
        scanner.Parse(body, True)
    except expat.ExpatError as exc:
        raise ValueError(f"the device description is not valid XML: {exc}") from None
    root = ElementTree.fromstring(body)
    result: Dict[str, str] = {}
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""
        key = _DESCRIPTION_FIELDS.get(tag)
        if key and key not in result and element.text and element.text.strip():
            result[key] = element.text.strip()[:200]
    return result


def fetch_description(
    location: str,
    responder_ip: str,
    timeout: float = 2.0,
    connection_factory: Callable[..., http.client.HTTPConnection] = http.client.HTTPConnection,
) -> Dict[str, str]:
    parts = urllib.parse.urlsplit(location)
    if parts.scheme != "http":
        raise ValueError("only plain-HTTP device descriptions on the home network are read")
    if parts.hostname is None or parts.hostname != responder_ip.split("%", 1)[0]:
        raise ValueError("the description URL points at a different host than the device")
    port = parts.port or 80
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    connection = connection_factory(parts.hostname, port, timeout=timeout)
    try:
        connection.request("GET", path, headers={"User-Agent": "cleantv"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"device answered HTTP {response.status}")
        body = response.read(MAX_DESCRIPTION_BYTES + 1)
    finally:
        connection.close()
    if len(body) > MAX_DESCRIPTION_BYTES:
        raise ValueError("device description is larger than 64 KB")
    return parse_description(body)


def guess_kind(device: Device) -> str:
    haystack = " ".join(
        [device.server, device.manufacturer, device.model_name, device.friendly_name,
         " ".join(device.targets)]
    ).lower()
    for needle, label in _KINDS:
        if needle in haystack:
            return label
    return "Other device"


def _default_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    # An ephemeral port, open only for the few seconds it takes to collect replies.
    sock.bind(("", 0))
    return sock


def discover(
    timeout: float = 3.0,
    describe: bool = True,
    targets: Iterable[str] = DEFAULT_TARGETS,
    socket_factory: Callable[[], socket.socket] = _default_socket,
    describer: Callable[[str, str], Dict[str, str]] = fetch_description,
    clock: Callable[[], float] = time.monotonic,
) -> List[Device]:
    devices: Dict[str, Device] = {}
    sock = socket_factory()
    try:
        sock.settimeout(0.5)
        for target in targets:
            sock.sendto(build_msearch(target), SSDP_GROUP)
        deadline = clock() + max(0.5, timeout)
        while clock() < deadline:
            try:
                data, address = sock.recvfrom(65507)
            except (socket.timeout, ConnectionResetError):
                # Windows reports an unrelated ICMP "port unreachable" as a reset.
                continue
            except OSError:
                break
            try:
                ip = require_local_address(address[0])
            except AddressError:
                continue
            headers = parse_response(data)
            if headers is None:
                continue
            device = devices.setdefault(ip, Device(ip=ip))
            device.server = device.server or headers.get("SERVER", "")
            device.location = device.location or headers.get("LOCATION", "")
            target = headers.get("ST", "")
            if target and target not in device.targets and len(device.targets) < 20:
                device.targets.append(target)
    finally:
        sock.close()

    if describe:
        for device in devices.values():
            if not device.location:
                continue
            try:
                for key, value in describer(device.location, device.ip).items():
                    setattr(device, key, value)
            except Exception as exc:  # a misbehaving device must not stop discovery
                device.description_error = str(exc)[:200]
    return sorted(devices.values(), key=lambda d: _sort_key(d.ip))


def _sort_key(ip: str):
    parts = ip.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return (0, tuple(int(p) for p in parts))
    return (1, ip)
