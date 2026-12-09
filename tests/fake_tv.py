# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""A fake TV that answers the adb commands cleantv sends, for tests.

Like real Android, a home-screen app whose dependency is disabled still resolves
as the home screen; it just doesn't stay running (``home_needs``).
"""

from __future__ import annotations

import subprocess
from typing import Dict, Iterable, List, Optional


class FakeTV:
    def __init__(
        self,
        packages: Iterable[str],
        serial: str = "192.168.1.20:5555",
        props: Optional[Dict[str, str]] = None,
        home: str = "com.google.android.tvlauncher",
        ime: str = "com.google.android.inputmethod.latin",
        refuse: Iterable[str] = (),
        refuse_enable: Iterable[str] = (),
        home_needs: Iterable[str] = (),
        extra_homes: Iterable[str] = (),
        no_default_home: bool = False,
        state: str = "device",
        pidof_supported: bool = True,
        timeout_on: Iterable[str] = (),
        ignore_settings: bool = False,
        pair_code: str = "123456",
    ) -> None:
        self.state = {name: "enabled" for name in packages}
        for name in (home, ime, "com.android.tv.settings", *extra_homes):
            self.state.setdefault(name, "enabled")
        self.serial = serial
        self.device_state = state
        self.props = {
            "ro.product.manufacturer": "Sony",
            "ro.product.brand": "Sony",
            "ro.product.model": "BRAVIA 4K VH2",
            "ro.serialno": "SN123",
            "ro.build.version.release": "10",
            "ro.build.version.sdk": "29",
            "ro.build.fingerprint": "Sony/BRAVIA/10:user/release-keys",
            "ro.adb.secure": "1",
        }
        self.props.update(props or {})
        self.home = home
        self.ime = ime
        self.refuse = set(refuse)
        self.refuse_enable = set(refuse_enable)
        self.home_needs = set(home_needs)
        self.extra_homes = list(extra_homes)
        self.no_default_home = no_default_home
        self.pidof_supported = pidof_supported
        self.timeout_on = set(timeout_on)
        self.ignore_settings = ignore_settings
        self.pair_code = pair_code
        self.settings: Dict[str, str] = {}
        self.settings_order: List[str] = []
        self.calls: List[List[str]] = []

    def enabled(self, name: str) -> bool:
        return self.state.get(name) == "enabled"

    def home_alive(self) -> bool:
        return self.enabled(self.home) and all(self.enabled(n) for n in self.home_needs)

    def __call__(self, command, **kwargs):
        assert isinstance(command, list), "adb must be called with an argument list"
        assert not kwargs.get("shell"), "adb must never run through a shell"
        self.calls.append(command)
        args = command[1:]
        if args[:1] == ["-s"]:
            args = args[2:]
        return subprocess.CompletedProcess(command, 0, stdout=self._answer(args, command),
                                           stderr="")

    def _answer(self, args: List[str], command: List[str]) -> str:
        if args == ["devices"]:
            gone = self.settings.get("adb_enabled") == "0" and ":" not in self.serial
            listed = "" if gone else f"{self.serial}\t{self.device_state}\n"
            return f"List of devices attached\n{listed}\n"
        if args[0] == "pair":
            if len(args) == 3 and args[2] == self.pair_code:
                return f"Successfully paired to {args[1]} [guid=adb-fake]\n"
            return "Failed: Wrong password\n"
        if args[0] == "connect":
            return f"connected to {args[1]}\n"
        if args[0] == "disconnect":
            return f"disconnected {args[1]}\n"
        if args[0] != "shell":
            return ""
        sh = args[1:]
        if sh[0] == "getprop":
            return self.props.get(sh[1], "") + "\n"
        if sh[:3] == ["pm", "list", "packages"]:
            flag = sh[3] if len(sh) > 3 else None
            names = [
                name for name, state in sorted(self.state.items())
                if flag is None or (flag == "-e" and state == "enabled")
                or (flag == "-d" and state == "disabled")
            ]
            return "".join(f"package:{name}\n" for name in names)
        if sh[:2] == ["cmd", "package"]:
            homes = [self.home] if self.enabled(self.home) else []
            homes += [name for name in self.extra_homes if self.enabled(name)]
            if sh[2] == "query-activities":
                return f"{len(homes)} activities found:\n" + "".join(
                    f"  {name}/.Home\n" for name in homes)
            header = "priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"
            if self.no_default_home and len(homes) > 1:
                return header + "android/com.android.internal.app.ResolverActivity\n"
            return header + (f"{homes[0]}/.MainActivity\n" if homes else "No activity found\n")
        if sh[:2] == ["am", "start"]:
            return "Starting: Intent { act=android.intent.action.MAIN }\nStatus: ok\n"
        if sh[0] == "pidof":
            if not self.pidof_supported:
                return "/system/bin/sh: pidof: not found\n"
            return "4242\n" if sh[1] == self.home and self.home_alive() else ""
        if sh[:2] == ["ime", "list"]:
            return f"{self.ime}/.LatinIME\n" if self.enabled(self.ime) else ""
        if sh[:2] == ["pm", "disable-user"]:
            name = sh[-1]
            if name in self.refuse:
                return f"Error: java.lang.SecurityException: Shell cannot change component " \
                       f"state for {name}\n"
            self.state[name] = "disabled"
            if name in self.timeout_on:
                raise subprocess.TimeoutExpired(command, 60)
            return f"Package {name} new state: disabled-user\n"
        if sh[:2] == ["pm", "enable"]:
            name = sh[-1]
            if name in self.refuse_enable:
                return f"Error: could not enable {name}\n"
            self.state[name] = "enabled"
            return f"Package {name} new state: enabled\n"
        if sh[:3] == ["settings", "put", "global"]:
            self.settings_order.append(sh[3])
            if not self.ignore_settings:
                self.settings[sh[3]] = sh[4]
            return ""
        return ""
