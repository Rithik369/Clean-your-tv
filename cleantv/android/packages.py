# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Package-name validation and the rules for packages that must never be disabled."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

PACKAGE_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")

CORE = "core"
SECURITY = "security"
UPDATER = "updater"
INPUT = "input"
HOME = "home"
TV_INPUT = "tv-input"

_CORE_EXACT = frozenset({
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.tv.settings",
    "com.android.shell",
    "com.android.bluetooth",
    "com.android.networkstack",
    "com.android.networkstack.tethering",
    "com.google.android.networkstack",
    "com.android.location.fused",
    "com.android.externalstorage",
    "com.android.inputdevices",
    "com.android.se",
    "com.android.server.telecom",
    "com.android.provision",
    "com.google.android.tv.frameworkpackagestubs",
    "com.google.android.tungsten.setupwraith",
    "com.google.android.setupwizard",
    "com.amazon.tv.settings.v2",
})
_CORE_PREFIXES = ("com.android.providers.", "com.android.server.", "com.android.internal.")
_CORE_TOKENS = ("overlay", "setupwizard", "setupwraith", "provision")

_SECURITY_EXACT = frozenset({
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.android.vending",
    "com.google.android.webview",
    "com.android.webview",
    "com.google.android.packageinstaller",
    "com.android.packageinstaller",
    "com.google.android.permissioncontroller",
    "com.android.permissioncontroller",
    "com.android.certinstaller",
    "com.android.keychain",
    "com.google.android.ext.services",
    "com.android.ext.services",
    "com.google.android.ext.shared",
    "com.android.ext.shared",
    "com.google.android.modulemetadata",
})
_SECURITY_TOKENS = ("security", "verifier", "webview", "keychain", "certinstaller",
                    "permissioncontroller", "packageinstaller", "gms", "gsf")

_UPDATER_EXACT = frozenset({"com.android.dynsystem"})
_UPDATER_WORDS = ("update", "upgrade", "firmware")
_UPDATER_TOKEN_PREFIXES = ("ota", "fota", "sota")

_INPUT_TOKENS = ("inputmethod", "keyboard", "ime")

_TV_INPUT_EXACT = frozenset({"com.android.tv", "com.google.android.tv"})
_TV_INPUT_WORDS = ("tvinput", "tvserver", "tvprovider", "hdmi", "tuner", "tvsystem", "tvservice")

# Disabling a home screen with no replacement leaves the TV without one.
KNOWN_LAUNCHERS = frozenset({
    "com.google.android.tvlauncher",
    "com.google.android.leanbacklauncher",
    "com.google.android.apps.tv.launcherx",
    "com.amazon.tv.launcher",
})


@dataclass(frozen=True)
class Protection:
    kind: str
    reason: str


def validate_package(name: str) -> str:
    if not isinstance(name, str) or len(name) > 255 or not PACKAGE_RE.fullmatch(name):
        raise ValueError(f"{name!r} is not a valid Android package name")
    return name


def _tokens(name: str):
    return [t for t in re.split(r"[._]", name.lower()) if t]


def is_updater(name: str) -> bool:
    lowered = name.lower()
    if name in _UPDATER_EXACT or any(word in lowered for word in _UPDATER_WORDS):
        return True
    return any(token.startswith(_UPDATER_TOKEN_PREFIXES) for token in _tokens(name))


def protection_for(
    name: str,
    home_packages: Iterable[str] = (),
    ime_packages: Iterable[str] = (),
) -> Optional[Protection]:
    """Explain why ``name`` must not be disabled, or return None if it may be."""
    lowered = name.lower()
    tokens = _tokens(name)
    if name in _CORE_EXACT or name.startswith(_CORE_PREFIXES) or any(
        t in tokens for t in _CORE_TOKENS
    ):
        return Protection(CORE, "part of the system; disabling it can stop the TV from working")
    if name in set(home_packages) or name in KNOWN_LAUNCHERS:
        return Protection(HOME, "the home screen; without a replacement the TV has no home")
    if name in set(ime_packages) or any(t in tokens for t in _INPUT_TOKENS) or any(
        t in lowered for t in ("inputmethod", "keyboard")
    ):
        return Protection(INPUT, "the on-screen keyboard; text entry would stop working")
    if name in _TV_INPUT_EXACT or any(word in lowered for word in _TV_INPUT_WORDS):
        return Protection(TV_INPUT, "antenna, HDMI or live-TV input")
    if name in _SECURITY_EXACT or any(t in tokens for t in _SECURITY_TOKENS) or any(
        word in lowered for word in ("security", "verifier", "webview")
    ):
        return Protection(SECURITY, "security, app installs or Google Play services")
    if is_updater(name):
        return Protection(UPDATER, "software or security updates for the TV")
    return None
