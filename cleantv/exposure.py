# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Check which well-known TV services answer on the home network.

Only a TCP connection is attempted on a fixed list of ports on one address that
the user supplies. Nothing is sent and nothing on the TV is changed.
"""

from __future__ import annotations

import textwrap
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Dict, List, Sequence

from cleantv.netutil import OPEN, tcp_probe

HIGH = "high"
MEDIUM = "medium"
INFO = "info"
_RISK_ORDER = {HIGH: 0, MEDIUM: 1, INFO: 2}


@dataclass(frozen=True)
class PortInfo:
    port: int
    service: str
    seen_on: str
    risk: str
    advice: str


@dataclass(frozen=True)
class PortResult:
    info: PortInfo
    state: str

    @property
    def is_open(self) -> bool:
        return self.state == OPEN


KNOWN_PORTS: Sequence[PortInfo] = (
    PortInfo(22, "SSH remote shell", "not expected on retail TVs", HIGH,
             "A retail TV should not offer a login shell. Update the firmware or factory-reset "
             "the TV, and keep it off your main network until this port is closed."),
    PortInfo(23, "Telnet remote shell (unencrypted)", "not expected on retail TVs", HIGH,
             "A retail TV should not offer Telnet. Update the firmware or factory-reset the TV, "
             "and keep it off your main network until this port is closed."),
    PortInfo(5555, "Android Debug Bridge (ADB)", "Android TV, Google TV, Fire TV", HIGH,
             "While this is open, any device on your network may be able to control the TV. "
             "Turn off USB/network debugging in Developer options when you are done, or run "
             "'cleantv android close'."),
    PortInfo(55000, "Samsung legacy remote control", "Samsung, about 2010-2015 models", MEDIUM,
             "Older, unencrypted protocol. Deny 'Allow' prompts you don't recognise and remove "
             "unknown phones from the TV's list of allowed devices."),
    PortInfo(8060, "Roku External Control Protocol", "Roku and Roku TVs", MEDIUM,
             "Has no password: any device on your network can press remote buttons and launch "
             "channels. Limit it under Settings > System > Advanced system settings > Control "
             "by mobile apps."),
    PortInfo(36669, "Hisense remote control (MQTT)", "Hisense VIDAA and some Hisense TVs", MEDIUM,
             "Used by the phone remote app and protected only by well-known credentials. Keep "
             "the TV on a separate guest or IoT network."),
    PortInfo(8001, "Samsung remote control and Smart View API", "Samsung, 2014 and later", INFO,
             "Phones on your network can ask to control the TV; the TV shows an Allow prompt. "
             "Deny requests you don't recognise."),
    PortInfo(8002, "Samsung remote control API (TLS)", "Samsung, 2016 and later", INFO,
             "Same as 8001 over TLS. Deny Allow prompts you don't recognise."),
    PortInfo(7676, "UPnP / DLNA media service", "Samsung and others", INFO,
             "Lets devices on your network send media to the TV. Turn off media sharing if you "
             "never use it."),
    PortInfo(9197, "DLNA media renderer", "Samsung", INFO,
             "Lets devices on your network play media on the TV. Turn off media sharing if you "
             "never use it."),
    PortInfo(52235, "UPnP control service", "older Samsung TVs", INFO,
             "Used by older phone remote and media-sharing apps."),
    PortInfo(3000, "LG webOS remote API", "LG webOS", INFO,
             "The TV asks before pairing a new controller. Remove paired devices you don't "
             "recognise."),
    PortInfo(3001, "LG webOS remote API (TLS)", "LG webOS", INFO,
             "The TV asks before pairing a new controller. Remove paired devices you don't "
             "recognise."),
    PortInfo(1925, "Philips JointSPACE API", "Philips", INFO,
             "Remote-control API used by Philips phone apps."),
    PortInfo(1926, "Philips JointSPACE API (TLS)", "Philips Android TVs", INFO,
             "Remote-control API used by Philips phone apps; pairing is required."),
    PortInfo(8008, "Google Cast setup API", "Chromecast built-in, Google TV, Android TV", INFO,
             "Anyone on your network can cast to the TV. Put visitors on a guest network."),
    PortInfo(8009, "Google Cast control channel", "Chromecast built-in, Google TV, Android TV",
             INFO, "Anyone on your network can cast to the TV. Put visitors on a guest network."),
    PortInfo(8443, "Secure local API (often Google Cast)", "Google TV, Android TV and others",
             INFO, "Usually part of casting or a phone remote app."),
    PortInfo(7000, "AirPlay receiver", "TVs with AirPlay", INFO,
             "Devices on your network can AirPlay to the TV. You can require a code in the TV's "
             "AirPlay settings."),
    PortInfo(80, "Local web server", "many TVs", INFO,
             "Some TVs serve a local page or remote API here."),
    PortInfo(443, "Local web server (TLS)", "many TVs", INFO,
             "Some TVs serve a local page or remote API here."),
)

ProbeFn = Callable[[str, int, float], str]


def check(
    host: str,
    ports: Sequence[PortInfo] = KNOWN_PORTS,
    timeout: float = 1.0,
    probe: ProbeFn = tcp_probe,
    workers: int = 8,
) -> List[PortResult]:
    """Probe every port in ``ports`` on ``host``. ``host`` must already be validated."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        states = list(pool.map(lambda info: probe(host, info.port, timeout), ports))
    return [PortResult(info, state) for info, state in zip(ports, states)]


def summary(results: Sequence[PortResult]) -> Dict[str, int]:
    counts = {HIGH: 0, MEDIUM: 0, INFO: 0}
    for result in results:
        if result.is_open:
            counts[result.info.risk] += 1
    return counts


def to_dict(host: str, results: Sequence[PortResult]) -> dict:
    return {
        "host": host,
        "ports_checked": len(results),
        "open": [
            {
                "port": r.info.port,
                "service": r.info.service,
                "seen_on": r.info.seen_on,
                "risk": r.info.risk,
                "advice": r.info.advice,
            }
            for r in _open_sorted(results)
        ],
        "summary": summary(results),
    }


def format_report(host: str, results: Sequence[PortResult]) -> str:
    lines = [
        f"Exposure check for {host}",
        f"Checked {len(results)} well-known TV ports. Only a connection was attempted; "
        "nothing was sent or changed.",
        "",
    ]
    opened = _open_sorted(results)
    if not opened:
        lines.append("None of the known TV ports are open.")
        lines.append("If the TV is off or in standby, switch it on and run the check again.")
    else:
        lines.append("Open ports:")
        for result in opened:
            info = result.info
            lines.append(f"  [{info.risk.upper():6}] {info.port:<5} {info.service} ({info.seen_on})")
            lines.extend(textwrap.wrap(info.advice, width=88, initial_indent=" " * 17,
                                       subsequent_indent=" " * 17, break_on_hyphens=False))
        counts = summary(results)
        lines.append("")
        lines.append(f"Summary: {counts[HIGH]} high, {counts[MEDIUM]} medium, {counts[INFO]} info.")
    lines.append("")
    lines.extend(textwrap.wrap(
        "Tip: put the TV on a guest or IoT Wi-Fi network so it cannot reach your laptop and "
        "phone, and keep its software updates switched on.", width=88, break_on_hyphens=False))
    return "\n".join(lines)


def _open_sorted(results: Sequence[PortResult]) -> List[PortResult]:
    return sorted(
        (r for r in results if r.is_open),
        key=lambda r: (_RISK_ORDER[r.info.risk], r.info.port),
    )
