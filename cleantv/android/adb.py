# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""A thin, strict wrapper around Google's official ``adb`` command.

* adb runs with an argument list, never through a shell on the computer;
* every argument sent to the TV's shell must match a small safe character set, so
  nothing from a plan or backup file can inject commands;
* only home-network addresses can be connected to.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from cleantv.android.packages import PACKAGE_RE
from cleantv.netutil import AddressError, parse_host_port

SAFE_ARG = re.compile(r"[A-Za-z0-9_.:/=@%+,-]+")
_HOME_INTENT = ("-a", "android.intent.action.MAIN", "-c", "android.intent.category.HOME")
INSTALL_HINT = (
    "adb was not found. Install Google's Android SDK Platform-Tools from "
    "https://developer.android.com/tools/releases/platform-tools, then put adb on your PATH, "
    "set CLEANTV_ADB to its full path, or pass --adb PATH."
)
DEVICE_PROPS = (
    "ro.product.manufacturer",
    "ro.product.brand",
    "ro.product.model",
    "ro.serialno",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.fingerprint",
    "ro.adb.secure",
    "persist.adb.tcp.port",
    "service.adb.tcp.port",
)

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


class AdbError(RuntimeError):
    pass


def find_adb(explicit: Optional[str] = None) -> str:
    candidate = explicit or os.environ.get("CLEANTV_ADB") or shutil.which("adb")
    if not candidate or not os.path.isfile(candidate):
        raise AdbError(INSTALL_HINT)
    return candidate


class Adb:
    def __init__(
        self,
        path: str,
        serial: Optional[str] = None,
        runner: Runner = subprocess.run,
        timeout: float = 60.0,
    ) -> None:
        self.path = path
        self.serial = serial
        self._runner = runner
        self._timeout = timeout

    def run(self, args: Sequence[str], check: bool = True, timeout: Optional[float] = None,
            use_serial: bool = True) -> str:
        command = [self.path]
        if self.serial and use_serial:
            command += ["-s", self.serial]
        command += list(args)
        try:
            proc = self._runner(
                command,
                capture_output=True,
                text=True,
                timeout=timeout or self._timeout,
                check=False,
            )
        except FileNotFoundError:
            raise AdbError(INSTALL_HINT) from None
        except subprocess.TimeoutExpired:
            raise AdbError(f"adb did not answer within {timeout or self._timeout:.0f} s") from None
        output = (proc.stdout or "") + (proc.stderr or "")
        if check and proc.returncode != 0:
            raise AdbError(output.strip() or f"adb exited with code {proc.returncode}")
        return proc.stdout or ""

    def shell(self, *args: str, check: bool = True) -> str:
        for arg in args:
            if not SAFE_ARG.fullmatch(arg):
                raise AdbError(f"refusing to send unsafe argument {arg!r} to the TV")
        return self.run(["shell", *args], check=check)

    # Devices and connections ------------------------------------------------

    def devices(self) -> List[Tuple[str, str]]:
        found = []
        for line in self.run(["devices"], use_serial=False).splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2:
                found.append((parts[0], parts[1]))
        return found

    def connect(self, address: str) -> str:
        host, port = parse_host_port(address, 5555)
        target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        out = self.run(["connect", target], check=False, use_serial=False).strip()
        lowered = out.lower()
        if "connected to" not in lowered or "failed" in lowered or "unable" in lowered:
            raise AdbError(out or f"could not connect to {target}")
        return target

    def pair(self, address: str, code: str) -> str:
        """Pair with Android 11+ wireless debugging, using the code shown on the TV."""
        host, port = parse_host_port(address, 0)
        if not port:
            raise AddressError(
                f"{address!r} has no port. Use the pairing address shown on the TV under "
                "'Wireless debugging > Pair device with pairing code', "
                "for example 192.168.1.20:37123."
            )
        if not re.fullmatch(r"\d{6}", code):
            raise AdbError("The pairing code is the six digits shown on the TV.")
        target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        # adb itself takes the code as an argument; it is never sent to the TV's shell.
        out = self.run(["pair", target, code], check=False, use_serial=False).strip()
        lowered = out.lower()
        if "successfully paired" not in lowered or "failed" in lowered:
            raise AdbError(out or f"could not pair with {target}")
        return target

    def disconnect(self, target: str) -> None:
        self.run(["disconnect", target], check=False, use_serial=False)

    # Reading state ------------------------------------------------------------

    def getprop(self, name: str) -> str:
        return self.shell("getprop", name, check=False).strip()

    def device_info(self) -> Dict[str, str]:
        info = {prop: self.getprop(prop) for prop in DEVICE_PROPS}
        info["adb.serial"] = self.serial or ""
        return info

    def packages(self, *flags: str) -> Set[str]:
        out = self.shell("pm", "list", "packages", *flags)
        names = set()
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                name = line[len("package:"):].strip()
                if PACKAGE_RE.fullmatch(name):
                    names.add(name)
        return names

    def home_packages(self) -> Set[str]:
        """The default home screen plus every other installed home-screen app."""
        names: Set[str] = set()
        for verb in ("resolve-activity", "query-activities"):
            out = self.shell("cmd", "package", verb, "--brief", *_HOME_INTENT, check=False)
            names |= _packages_from_components(out)
        # The system chooser appears when no default is set; it is not a home screen.
        names.discard("android")
        return names

    def default_home(self) -> Optional[str]:
        out = self.shell("cmd", "package", "resolve-activity", "--brief", *_HOME_INTENT,
                         check=False)
        names = _packages_from_components(out) - {"android"}
        return names.pop() if len(names) == 1 else None

    def start_home(self) -> None:
        self.shell("am", "start", "-W", *_HOME_INTENT, check=False)

    def is_running(self, package: str) -> Optional[bool]:
        """True or False from ``pidof``; None when the TV can't tell."""
        out = self.shell("pidof", package, check=False).strip()
        if re.fullmatch(r"\d+(?:\s+\d+)*", out):
            return True
        return False if out == "" else None

    def ime_packages(self) -> Set[str]:
        return _packages_from_components(self.shell("ime", "list", "-s", check=False))

    # Changing state -----------------------------------------------------------

    def disable(self, package: str) -> bool:
        out = self.shell("pm", "disable-user", "--user", "0", package, check=False)
        return "new state: disabled-user" in out.lower()

    def enable(self, package: str) -> bool:
        out = self.shell("pm", "enable", "--user", "0", package, check=False)
        return "new state: enabled" in out.lower()

    def put_global_setting(self, key: str, value: str) -> None:
        self.shell("settings", "put", "global", key, value, check=False)


def _packages_from_components(text: str) -> Set[str]:
    names = set()
    for line in text.splitlines():
        line = line.strip()
        if "/" in line:
            name = line.split("/", 1)[0]
            if PACKAGE_RE.fullmatch(name):
                names.add(name)
    return names


def pick_serial(adb: Adb) -> str:
    """Use the only connected device, or explain what to do."""
    devices = adb.devices()
    ready = [serial for serial, state in devices if state == "device"]
    if not ready:
        if any(state == "unauthorized" for _, state in devices):
            raise AdbError("The TV hasn't allowed this computer yet. Accept 'Allow USB "
                           "debugging?' on the TV, then try again.")
        raise AdbError(
            "No TV is connected. On the TV turn on USB or network debugging, then run "
            "'cleantv android connect <tv-ip>' and accept the prompt on the TV."
        )
    if len(ready) > 1:
        raise AdbError(f"Several devices are connected ({', '.join(ready)}); choose one with "
                       "--serial.")
    return ready[0]
