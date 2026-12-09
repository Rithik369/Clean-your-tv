# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Scan, plan, apply, restore and close: the safe debloat workflow.

Nothing changes on the TV until a reviewed plan is applied. Applying checks that
the plan belongs to the connected TV, re-checks every package against the
protection rules, writes a backup first, runs a health check afterwards and rolls
everything back automatically if the home screen, Settings or keyboard stops working.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from cleantv import __version__
from cleantv.android import backup as backups
from cleantv.android.adb import Adb, AdbError
from cleantv.android.catalog import CATALOG, classify
from cleantv.android.packages import UPDATER, Protection, protection_for, validate_package
from cleantv.netutil import OPEN, AddressError, parse_host_port, tcp_probe

PLAN_FORMAT = "cleantv-android-plan"
PLAN_VERSION = 1
PROFILES = ("safe", "balanced", "none")
BALANCED_CATEGORIES = frozenset(
    {"content recognition", "ads", "telemetry", "recommendations", "store demo"}
)
SETTINGS_APPS = frozenset(
    {"com.android.tv.settings", "com.android.settings", "com.amazon.tv.settings.v2"}
)
IDENTITY_KEYS = (
    "ro.product.manufacturer",
    "ro.product.brand",
    "ro.product.model",
    "ro.serialno",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.fingerprint",
)

Progress = Callable[[str], None]


class SafetyError(RuntimeError):
    """The requested change was refused to protect the TV."""


class PlanError(ValueError):
    pass


@dataclass
class Candidate:
    package: str
    label: str
    category: str
    risk: str
    effect: str
    guessed: bool
    protection: Optional[Protection]


@dataclass
class ScanResult:
    device: Dict[str, str]
    enabled: Set[str]
    disabled: Set[str]
    home: Set[str]
    ime: Set[str]
    candidates: List[Candidate]
    warnings: List[Tuple[str, str]]


@dataclass
class PlanItem:
    package: str
    label: str
    category: str
    risk: str
    effect: str
    guessed: bool = False


@dataclass
class Plan:
    device: Dict[str, str]
    profile: str
    items: List[PlanItem]
    refused: List[Dict[str, str]] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "format": PLAN_FORMAT,
            "version": PLAN_VERSION,
            "tool": f"cleantv {__version__}",
            "created_at": self.created_at,
            "profile": self.profile,
            "device": self.device,
            "items": [asdict(item) for item in self.items],
            "refused": self.refused,
        }


@dataclass
class ApplyResult:
    backup_path: Optional[Path] = None
    disabled: List[str] = field(default_factory=list)
    failed: List[Tuple[str, str]] = field(default_factory=list)
    skipped: List[Tuple[str, str]] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    rolled_back: List[str] = field(default_factory=list)

    @property
    def still_disabled(self) -> List[str]:
        """After a failed health check: packages the rollback could not enable again."""
        if not self.problems:
            return []
        return [p for p in self.disabled if p not in self.rolled_back]


@dataclass
class RestoreResult:
    enabled: List[str] = field(default_factory=list)
    already: List[str] = field(default_factory=list)
    failed: List[Tuple[str, str]] = field(default_factory=list)


@dataclass
class CloseResult:
    host: Optional[str]
    ports: Dict[int, str]
    usb_serial: Optional[str] = None
    usb_gone: Optional[bool] = None

    @property
    def open_ports(self) -> List[int]:
        return sorted(port for port, state in self.ports.items() if state == OPEN)

    @property
    def verified_closed(self) -> bool:
        if self.host is not None:
            return bool(self.ports) and not self.open_ports
        return bool(self.usb_gone)


def network_target(serial: str) -> Tuple[Optional[str], Optional[int]]:
    """Return (host, port) when the adb serial is a network address, else (None, None)."""
    if not serial or ":" not in serial:
        return None, None
    try:
        return parse_host_port(serial, 5555)
    except AddressError:
        return None, None


def identity(info: Dict[str, str]) -> Dict[str, str]:
    return {key: info.get(key, "") for key in IDENTITY_KEYS}


def same_device(expected: Dict[str, str], actual: Dict[str, str],
                strict_build: bool) -> Optional[str]:
    """Return why ``actual`` is not the TV described by ``expected``, or None."""
    for key in ("ro.product.manufacturer", "ro.product.model"):
        if expected.get(key, "") != actual.get(key, ""):
            return (f"{key} is '{actual.get(key, '')}', expected "
                    f"'{expected.get(key, '')}'")
    want, have = expected.get("ro.serialno", ""), actual.get("ro.serialno", "")
    if want and have and want != have:
        return "the serial number is different, so this is another TV"
    if strict_build and expected.get("ro.build.fingerprint", "") != actual.get(
            "ro.build.fingerprint", ""):
        return "the TV's software changed since the plan was made; make a new plan"
    return None


def adb_warnings(info: Dict[str, str]) -> List[Tuple[str, str]]:
    warnings: List[Tuple[str, str]] = []
    if info.get("ro.adb.secure") == "0":
        warnings.append(("high", "This TV accepts debugging connections without asking for "
                                 "approval. While debugging is on, anyone on your network can "
                                 "control it. Run 'cleantv android close' when you finish."))
    for prop in ("persist.adb.tcp.port", "service.adb.tcp.port"):
        value = info.get(prop, "")
        if value and value not in ("-1", "0"):
            warnings.append(("medium", f"Network debugging is configured to stay on "
                                       f"({prop}={value}). Switch it off in Developer options "
                                       "and restart the TV when you finish."))
            break
    if network_target(info.get("adb.serial", ""))[0]:
        warnings.append(("info", "Connected over the network: adb traffic is not encrypted. "
                                 "Close debugging as soon as you finish."))
    return warnings


def scan(adb: Adb) -> ScanResult:
    info = adb.device_info()
    enabled = adb.packages("-e")
    disabled = adb.packages("-d")
    home = adb.home_packages()
    ime = adb.ime_packages()
    candidates = []
    for package in sorted(enabled):
        known = classify(package)
        if known is None:
            continue
        candidates.append(Candidate(
            package=package,
            label=known.label,
            category=known.category,
            risk=known.risk,
            effect=known.effect,
            guessed=known.guessed,
            protection=protection_for(package, home, ime),
        ))
    return ScanResult(info, enabled, disabled, home, ime, candidates, adb_warnings(info))


def make_plan(result: ScanResult, profile: str = "safe", add: Sequence[str] = (),
              skip: Sequence[str] = ()) -> Plan:
    if profile not in PROFILES:
        raise PlanError(f"unknown profile {profile!r}; choose from {', '.join(PROFILES)}")
    chosen: Dict[str, PlanItem] = {}
    refused: List[Dict[str, str]] = []
    for candidate in result.candidates:
        if candidate.protection:
            refused.append({"package": candidate.package,
                            "reason": f"{candidate.protection.kind}: "
                                      f"{candidate.protection.reason}"})
            continue
        safe = candidate.package in CATALOG and CATALOG[candidate.package].safe_default
        balanced = candidate.guessed and candidate.category in BALANCED_CATEGORIES
        if (profile == "safe" and safe) or (profile == "balanced" and (safe or balanced)):
            chosen[candidate.package] = _item(candidate.package, candidate.label,
                                              candidate.category, candidate.risk,
                                              candidate.effect, candidate.guessed)
    for package in add:
        validate_package(package)
        if package not in result.enabled:
            raise PlanError(f"{package} is not an enabled package on this TV")
        protection = protection_for(package, result.home, result.ime)
        if protection and protection.kind != UPDATER:
            raise PlanError(f"{package} is protected ({protection.reason}) and can't be added")
        if protection:
            chosen[package] = _item(package, "software or security updater", UPDATER, "high",
                                    "The TV stops receiving software and security updates.",
                                    False)
            continue
        known = classify(package)
        chosen[package] = _item(
            package,
            known.label if known else "added by you",
            known.category if known else "custom",
            known.risk if known else "medium",
            known.effect if known else "Unknown: you chose this package yourself.",
            known.guessed if known else False,
        )
    for package in skip:
        chosen.pop(package, None)
    return Plan(
        device=identity(result.device),
        profile=profile,
        items=[chosen[name] for name in sorted(chosen)],
        refused=refused,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def _item(package: str, label: str, category: str, risk: str, effect: str,
          guessed: bool) -> PlanItem:
    return PlanItem(package=package, label=label, category=category, risk=risk, effect=effect,
                    guessed=guessed)


def save_plan(plan: Plan, path: Path) -> None:
    Path(path).write_text(json.dumps(plan.to_dict(), indent=2) + "\n", encoding="utf-8")


def load_plan(path: Path) -> Plan:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"cannot read plan {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("format") != PLAN_FORMAT:
        raise PlanError(f"{path} is not a cleantv plan")
    if data.get("version") != PLAN_VERSION:
        raise PlanError(f"{path} uses plan version {data.get('version')}, expected {PLAN_VERSION}")
    device = data.get("device")
    items = data.get("items")
    if not isinstance(device, dict) or not isinstance(items, list):
        raise PlanError(f"{path} is missing device or package information")
    plan_items = []
    for raw in items:
        if not isinstance(raw, dict):
            raise PlanError(f"{path} contains an invalid item")
        try:
            package = validate_package(raw.get("package", ""))
        except ValueError as exc:
            raise PlanError(str(exc)) from None
        plan_items.append(PlanItem(
            package=package,
            label=str(raw.get("label", ""))[:200],
            category=str(raw.get("category", ""))[:60],
            risk=str(raw.get("risk", ""))[:20],
            effect=str(raw.get("effect", ""))[:400],
            guessed=bool(raw.get("guessed", False)),
        ))
    return Plan(
        device={str(k): str(v) for k, v in device.items()},
        profile=str(data.get("profile", "")),
        items=plan_items,
        refused=[r for r in data.get("refused", []) if isinstance(r, dict)],
        created_at=str(data.get("created_at", "")),
    )


def apply_plan(
    adb: Adb,
    plan: Plan,
    allow_updaters: bool = False,
    backup_dir: Optional[Path] = None,
    progress: Progress = lambda message: None,
    settle_seconds: float = 4.0,
    sleep: Optional[Callable[[float], None]] = None,
) -> ApplyResult:
    sleep = sleep or time.sleep
    info = adb.device_info()
    reason = same_device(plan.device, info, strict_build=True)
    if reason:
        raise SafetyError(f"This plan does not match the connected TV: {reason}.")
    enabled = adb.packages("-e")
    home = adb.home_packages()
    ime = adb.ime_packages()

    result = ApplyResult()
    targets: List[str] = []
    for item in plan.items:
        package = validate_package(item.package)
        if package not in enabled:
            result.skipped.append((package, "not installed, or already disabled"))
            continue
        protection = protection_for(package, home, ime)
        if protection and not (protection.kind == UPDATER and allow_updaters):
            result.skipped.append((package, f"protected: {protection.reason}"))
            continue
        targets.append(package)
    if not targets:
        return result

    record = backups.create(info, {package: "enabled" for package in targets}, backup_dir)
    result.backup_path = record.path
    progress(f"Backup saved to {record.path}")
    default_home = adb.default_home()
    home_was_running = home_running(adb, default_home, settle_seconds, sleep)
    for package in targets:
        progress(f"Disabling {package}")
        # Written first, so an interrupted run still knows this package may have changed.
        record.record(package, "disabling")
        if adb.disable(package):
            record.record(package, "disabled")
            result.disabled.append(package)
        else:
            record.record(package, "unchanged")
            result.failed.append((package, "the TV refused; some system apps can't be disabled"))

    if result.disabled:
        progress("Checking that the home screen, Settings and keyboard still work")
        result.problems = health_problems(adb, enabled, home, ime, default_home,
                                          home_was_running, settle_seconds, sleep)
        if result.problems:
            progress("Health check failed; undoing every change")
            for package in reversed(result.disabled):
                if adb.enable(package):
                    record.record(package, "enabled")
                    result.rolled_back.append(package)
    return result


def home_running(adb: Adb, package: Optional[str], settle_seconds: float,
                 sleep: Callable[[float], None]) -> Optional[bool]:
    """Open the home screen and report whether its app is running; None if unknown."""
    if not package:
        return None
    adb.start_home()
    sleep(settle_seconds)
    return adb.is_running(package)


def health_problems(
    adb: Adb,
    enabled_before: Iterable[str],
    home_before: Iterable[str],
    ime_before: Iterable[str],
    default_home: Optional[str] = None,
    home_was_running: Optional[bool] = None,
    settle_seconds: float = 4.0,
    sleep: Optional[Callable[[float], None]] = None,
) -> List[str]:
    """Things that must still work after a change."""
    sleep = sleep or time.sleep
    problems = []
    enabled_now = adb.packages("-e")
    if set(home_before) and not adb.home_packages():
        problems.append("no home screen app is available any more")
    elif home_was_running and home_running(adb, default_home, settle_seconds, sleep) is False:
        problems.append("the home screen app no longer starts")
    if SETTINGS_APPS & set(enabled_before) and not SETTINGS_APPS & enabled_now:
        problems.append("the Settings app is no longer available")
    if set(ime_before) and not adb.ime_packages():
        problems.append("no on-screen keyboard is enabled any more")
    return problems


def restore(adb: Adb, record: backups.Backup, force: bool = False,
            progress: Progress = lambda message: None) -> RestoreResult:
    info = adb.device_info()
    reason = same_device(record.device, info, strict_build=False)
    if reason and not force:
        raise SafetyError(f"This backup belongs to another TV: {reason}. Use --force only if "
                          "you are sure.")
    enabled_now = adb.packages("-e")
    result = RestoreResult()
    for package in record.outstanding():
        if package in enabled_now:
            record.record(package, "enabled")
            result.already.append(package)
            continue
        progress(f"Enabling {package}")
        if adb.enable(package):
            record.record(package, "enabled")
            result.enabled.append(package)
        else:
            result.failed.append((package, "the TV refused"))
    if not result.failed:
        record.mark_restored()
    return result


def close_debugging(
    adb: Adb,
    probe: Optional[Callable[[str, int, float], str]] = None,
    wait_seconds: float = 8.0,
    sleep: Optional[Callable[[float], None]] = None,
    clock: Optional[Callable[[], float]] = None,
) -> CloseResult:
    """Switch debugging off on the TV, then check that it really is off.

    USB debugging goes first: while wireless debugging is still on, the TV keeps a
    wireless session alive through it. Turning wireless debugging off then ends the
    session. Either write may fail once the connection drops, so success is judged
    only by the check afterwards.
    """
    probe = probe or tcp_probe
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    serial = adb.serial or ""
    host, port = network_target(serial)
    for key in ("adb_enabled", "adb_wifi_enabled"):
        try:
            adb.put_global_setting(key, "0")
        except AdbError:
            pass
    deadline = clock() + wait_seconds
    if host and port:
        adb.disconnect(serial)
        ports = sorted({port, 5555})
        while True:
            states = {p: probe(host, p, 1.0) for p in ports}
            if OPEN not in states.values() or clock() >= deadline:
                break
            sleep(1.0)
        return CloseResult(host=host, ports=states)
    while True:
        try:
            listed = dict(adb.devices())
        except AdbError:
            listed = {}
        gone = listed.get(serial) != "device"
        if gone or clock() >= deadline:
            break
        sleep(1.0)
    return CloseResult(host=None, ports={}, usb_serial=serial, usb_gone=gone)
