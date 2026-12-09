# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Backups that make every change undoable.

A backup is written before anything changes and is updated after every single
package, so even an interrupted run can be restored. Loading validates the format,
every package name and a checksum that catches accidental corruption.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from cleantv import __version__
from cleantv.android.packages import validate_package

FORMAT = "cleantv-android-backup"
VERSION = 1
# "disabling" is written before each change and "disabled" or "unchanged" after it.
ACTIONS = ("disabling", "disabled", "unchanged", "enabled")
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def default_dir() -> Path:
    return Path.home() / ".cleantv" / "backups"


def _checksum(data: dict) -> str:
    body = {k: v for k, v in data.items() if k != "checksum"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _write(path: Path, data: dict) -> None:
    data["checksum"] = _checksum(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cleantv-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class Backup:
    def __init__(self, path: Path, data: dict) -> None:
        self.path = path
        self.data = data

    @property
    def device(self) -> Dict[str, str]:
        return self.data["device"]

    @property
    def changes(self) -> List[dict]:
        return self.data["changes"]

    def outstanding(self) -> List[str]:
        """Packages this tool may have left disabled, in the order they changed.

        A package recorded as "disabling" was being changed when the run stopped, so it
        counts as outstanding too.
        """
        state: Dict[str, str] = {}
        for change in self.changes:
            state[change["package"]] = change["action"]
        before = self.data["before"]
        return [
            package
            for package, action in state.items()
            if action in ("disabling", "disabled") and before.get(package) == "enabled"
        ]

    def record(self, package: str, action: str) -> None:
        validate_package(package)
        if action not in ACTIONS:
            raise ValueError(f"invalid action {action!r}")
        self.changes.append({
            "package": package,
            "action": action,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        _write(self.path, self.data)

    def mark_restored(self) -> None:
        self.data["restored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _write(self.path, self.data)


def create(device: Dict[str, str], before: Dict[str, str],
           directory: Optional[Path] = None) -> Backup:
    for name, state in before.items():
        validate_package(name)
        if state not in ("enabled", "disabled"):
            raise ValueError(f"invalid state {state!r} for {name}")
    stamp = datetime.now(timezone.utc)
    label = _SAFE_NAME.sub("-", f"{device.get('ro.product.manufacturer', 'tv')}-"
                                f"{device.get('ro.product.model', 'device')}").strip("-")
    folder = directory or default_dir()
    path = folder / f"{stamp.strftime('%Y%m%d-%H%M%S')}-{label or 'tv'}.json"
    counter = 1
    while path.exists():
        counter += 1
        path = folder / f"{stamp.strftime('%Y%m%d-%H%M%S')}-{label or 'tv'}-{counter}.json"
    data = {
        "format": FORMAT,
        "version": VERSION,
        "created_at": stamp.isoformat(timespec="seconds"),
        "tool": f"cleantv {__version__}",
        "device": dict(device),
        "before": dict(sorted(before.items())),
        "changes": [],
    }
    _write(path, data)
    return Backup(path, data)


def load(path: Path) -> Backup:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read backup {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"{path} is not a cleantv backup")
    if data.get("version") != VERSION:
        raise ValueError(f"{path} uses backup version {data.get('version')}, expected {VERSION}")
    if data.get("checksum") != _checksum(data):
        raise ValueError(f"{path} was modified or damaged (checksum mismatch)")
    if not isinstance(data.get("device"), dict) or not isinstance(data.get("before"), dict):
        raise ValueError(f"{path} is missing device or package information")
    if not isinstance(data.get("changes"), list):
        raise ValueError(f"{path} has no change list")
    for name in data["before"]:
        validate_package(name)
    for change in data["changes"]:
        if not isinstance(change, dict) or change.get("action") not in ACTIONS:
            raise ValueError(f"{path} contains an invalid change entry")
        validate_package(change.get("package", ""))
    return Backup(path, data)


def list_backups(directory: Optional[Path] = None) -> List[Path]:
    folder = directory or default_dir()
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.json"), reverse=True)
