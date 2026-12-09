# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Command-line interface: ``cleantv <command>``."""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path
from typing import List, Optional, Sequence

from cleantv import __version__, dnslists, exposure, guides
from cleantv import discover as discovery
from cleantv.android import backup as backups
from cleantv.android import workflow
from cleantv.android.adb import Adb, AdbError, find_adb, pick_serial
from cleantv.android.packages import UPDATER
from cleantv.identify import TVInfo, identify
from cleantv.netutil import AddressError, require_local_address

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_REFUSED = 3


def _say(text: str = "", indent: int = 0, hanging: Optional[int] = None) -> None:
    if not text:
        print()
        return
    rest = indent if hanging is None else hanging
    for line in textwrap.wrap(text, 88, initial_indent=" " * indent,
                              subsequent_indent=" " * rest, break_on_hyphens=False,
                              break_long_words=False):
        print(line)


def _err(text: str) -> None:
    print(f"cleantv: {text}", file=sys.stderr)


def _json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=True))


def _write(text: str, path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _confirm(prompt: str, word: str) -> bool:
    try:
        return input(prompt).strip() == word
    except EOFError:
        return False


def _split(values: Optional[List[str]]) -> List[str]:
    result: List[str] = []
    for value in values or []:
        result.extend(part.strip().lower() for part in value.split(",") if part.strip())
    return result


# --- identify / guide ----------------------------------------------------------

def _print_info(info: TVInfo) -> None:
    rows = [
        ("Model", info.model),
        ("Brand", info.brand or "not recognised"),
        ("Year", info.year_text),
        ("Size", f"{info.size_inches} in ({info.size_cm} cm)" if info.size_inches else ""),
        ("Panel", info.panel or ""),
        ("Series", info.series or ""),
        ("Sold in", info.country or info.market or ""),
        ("Platform", info.platform or ""),
        ("Guide", info.guide or ""),
        ("Confidence", info.confidence),
    ]
    for label, value in rows:
        if value:
            print(f"{label + ':':12}{value}")
    for note in info.notes:
        _say(f"Note: {note}", hanging=6)


def cmd_identify(args: argparse.Namespace) -> int:
    info = identify(args.model, args.brand)
    if args.json:
        _json(info.to_dict())
    else:
        _print_info(info)
        if info.guide:
            print()
            print(f"Next: cleantv guide {args.model}")
    return EXIT_OK if info.brand else EXIT_ERROR


def _print_guide_list() -> None:
    for guide_id, guide in sorted(guides.GUIDES.items()):
        _say(f"{guide_id:20} {guide.applies_to}", hanging=21)


def cmd_guide(args: argparse.Namespace) -> int:
    if args.list:
        _print_guide_list()
        return EXIT_OK
    info = identify(args.model, args.brand) if args.model else None
    guide = guides.resolve(info, args.platform)
    if guide is None:
        if info:
            _say(info.summary())
        _err("couldn't choose a guide for this model. Pick one with --platform:")
        _print_guide_list()
        return EXIT_ERROR
    if args.format == "markdown":
        text = guides.render_markdown(guide, info)
    elif args.format == "json":
        text = guides.render_json(guide, info)
    else:
        text = guides.render_text(guide, info)
    if args.out:
        _write(text, args.out)
        print(f"Saved the guide to {args.out}")
    else:
        sys.stdout.write(text)
    return EXIT_OK


# --- network commands ------------------------------------------------------------

def cmd_discover(args: argparse.Namespace) -> int:
    _say("Looking for TVs on this network (SSDP, a few seconds)...")
    devices = discovery.discover(timeout=args.timeout, describe=not args.no_describe)
    if args.json:
        _json([device.to_dict() for device in devices])
        return EXIT_OK
    if not devices:
        _say("Nothing answered. Check that this computer is on the same Wi-Fi as the TV and "
             "that the TV is switched on.")
        return EXIT_OK
    devices.sort(key=lambda d: (d.kind == "Other device", d.kind))
    for device in devices:
        print(f"{device.ip:16}{device.kind}")
        details = " / ".join(x for x in (device.friendly_name, device.manufacturer,
                                         device.model_name, device.model_number) if x)
        if details:
            print(f"{'':16}{details}")
        if device.server:
            print(f"{'':16}{device.server}")
    print()
    _say("Next: 'cleantv identify <model number>' for the guide, or 'cleantv exposure <ip>' "
         "to see what a TV exposes.")
    return EXIT_OK


def cmd_exposure(args: argparse.Namespace) -> int:
    host = require_local_address(args.address)
    results = exposure.check(host, timeout=args.timeout)
    if args.json:
        _json(exposure.to_dict(host, results))
    else:
        print(exposure.format_report(host, results))
    return EXIT_OK


def cmd_dns(args: argparse.Namespace) -> int:
    if args.list_keep:
        _say("These names are never blocked, whatever the source list says:")
        for keep in dnslists.KEEP:
            scope = "and subdomains" if keep.with_subdomains else "itself and its parents"
            print(f"  {keep.domain:38} {keep.reason} ({scope})")
        return EXIT_OK
    brands = _split(args.brand) or ["all"]
    if "all" in brands:
        brands = list(dnslists.BRANDS)
    merged: List[str] = []
    sources: List[str] = []
    for name in args.fetch or []:
        try:
            text = dnslists.fetch_list(name)
        except OSError as exc:
            _err(f"downloading {name} failed: {exc}")
            return EXIT_ERROR
        found, _skipped = dnslists.parse_list(text)
        merged.extend(found)
        sources.append(dnslists.FETCH_SOURCES[name])
        print(f"Downloaded {name}: {len(found)} domains", file=sys.stderr)
    for path in args.merge or []:
        found, _skipped = dnslists.parse_list(
            Path(path).read_text(encoding="utf-8", errors="replace"))
        merged.extend(found)
        sources.append(f"the file {Path(path).name}")
    result = dnslists.build(brands, args.include_optional, args.add or [], args.keep or [],
                            merged, sources)
    text = dnslists.render(result, args.format)
    if args.out:
        _write(text, args.out)
        print(f"Wrote {len(result.domains)} domains to {args.out} ({args.format} format).")
    else:
        sys.stdout.write(text)
    if result.dropped:
        print(f"Left out {len(result.dropped)} entries that would break updates or core "
              "services:", file=sys.stderr)
        for domain, reason in result.dropped[:15]:
            print(f"  {domain}: {reason}", file=sys.stderr)
        if len(result.dropped) > 15:
            print(f"  ... and {len(result.dropped) - 15} more", file=sys.stderr)
    return EXIT_OK


# --- android ----------------------------------------------------------------------

def _adb(args: argparse.Namespace) -> Adb:
    adb = Adb(find_adb(args.adb), serial=args.serial)
    if not adb.serial:
        adb.serial = pick_serial(adb)
    return adb


def _print_close(result: workflow.CloseResult) -> bool:
    revoke = ("To finish, choose 'Revoke USB debugging authorizations' in the TV's Developer "
              "options so it forgets this computer's key.")
    if result.verified_closed:
        if result.host:
            ports = ", ".join(str(p) for p in sorted(result.ports))
            _say(f"Debugging is off: {result.host} no longer accepts debugging connections "
                 f"(checked port {ports}).")
        else:
            _say("Debugging is off: the TV has dropped its USB debugging connection.")
        _say(revoke)
        return True
    if result.host:
        ports = ", ".join(str(p) for p in result.open_ports)
        _say(f"WARNING: {result.host} still accepts connections on port {ports}. On the TV, open "
             "Developer options, switch off USB and network debugging, and restart the TV. Then "
             f"check with 'cleantv exposure {result.host}'.")
    else:
        _say("WARNING: the TV still has USB debugging on. Switch it off in the TV's Developer "
             "options.")
    return False


def cmd_android_pair(args: argparse.Namespace) -> int:
    adb = Adb(find_adb(args.adb))
    code = args.code or input("Pairing code shown on the TV: ").strip()
    target = adb.pair(args.address, code)
    print(f"Paired with {target}.")
    _say("Next, connect with the IP address and port shown under 'Wireless debugging' "
         "(they differ from the pairing port): cleantv android connect <ip:port>")
    return EXIT_OK


def cmd_android_connect(args: argparse.Namespace) -> int:
    adb = Adb(find_adb(args.adb))
    target = adb.connect(args.address)
    print(f"Connected to {target}.")
    _say("If the TV asks 'Allow USB debugging?', choose Allow. Tick 'Always allow from this "
         "computer' only on your own computer.")
    _say("Debugging over the network is not encrypted. When you finish, run "
         "'cleantv android close'.")
    print("Next: cleantv android scan")
    return EXIT_OK


def _scan_dict(result: workflow.ScanResult) -> dict:
    return {
        "device": result.device,
        "enabled": len(result.enabled),
        "disabled": len(result.disabled),
        "home": sorted(result.home),
        "keyboards": sorted(result.ime),
        "warnings": [{"level": level, "message": message} for level, message in result.warnings],
        "candidates": [
            {
                "package": c.package,
                "label": c.label,
                "category": c.category,
                "risk": c.risk,
                "effect": c.effect,
                "guessed": c.guessed,
                "protected": c.protection.kind if c.protection else None,
                "protected_reason": c.protection.reason if c.protection else None,
            }
            for c in result.candidates
        ],
    }


def cmd_android_scan(args: argparse.Namespace) -> int:
    result = workflow.scan(_adb(args))
    if args.json:
        _json(_scan_dict(result))
        return EXIT_OK
    device = result.device
    print(f"TV: {device.get('ro.product.manufacturer')} {device.get('ro.product.model')} "
          f"(Android {device.get('ro.build.version.release')}, "
          f"SDK {device.get('ro.build.version.sdk')}), connected as {device.get('adb.serial')}")
    print(f"Packages: {len(result.enabled)} enabled, {len(result.disabled)} disabled")
    for level, message in result.warnings:
        _say(f"[{level.upper()}] {message}")
    groups = [
        ("Safe to disable (the 'safe' profile picks these):",
         [c for c in result.candidates if not c.protection and not c.guessed
          and c.package in workflow.CATALOG and workflow.CATALOG[c.package].safe_default]),
        ("Optional apps (add with --add if you never use them):",
         [c for c in result.candidates if not c.protection and not c.guessed
          and not (c.package in workflow.CATALOG and workflow.CATALOG[c.package].safe_default)]),
        ("Guessed from the name (the 'balanced' profile picks these; check them first):",
         [c for c in result.candidates if not c.protection and c.guessed]),
        ("Protected: cleantv never disables these:",
         [c for c in result.candidates if c.protection]),
    ]
    for title, items in groups:
        if not items:
            continue
        print()
        print(title)
        for c in items:
            print(f"  {c.package}")
            if c.protection:
                _say(f"{c.protection.kind}: {c.protection.reason}", indent=6)
            else:
                _say(f"{c.label} [{c.category}, {c.risk} risk]. {c.effect}", indent=6)
    print()
    print("Next: cleantv android plan --out plan.json")
    return EXIT_OK


def cmd_android_plan(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if out.exists() and not args.force:
        _err(f"{out} already exists; choose another name or add --force")
        return EXIT_ERROR
    result = workflow.scan(_adb(args))
    plan = workflow.make_plan(result, args.profile, _split_packages(args.add),
                              _split_packages(args.skip))
    workflow.save_plan(plan, out)
    _print_plan(plan)
    print()
    print(f"Plan saved to {out}. Read it, then run: cleantv android apply {out}")
    return EXIT_OK


def _split_packages(values: Optional[List[str]]) -> List[str]:
    result: List[str] = []
    for value in values or []:
        result.extend(part.strip() for part in value.split(",") if part.strip())
    return result


def _print_plan(plan: workflow.Plan) -> None:
    device = plan.device
    print(f"Plan for {device.get('ro.product.manufacturer')} {device.get('ro.product.model')} "
          f"(profile '{plan.profile}'): {len(plan.items)} package(s) to disable")
    for item in plan.items:
        guess = ", guessed" if item.guessed else ""
        print(f"  - {item.package} [{item.category}, {item.risk} risk{guess}]")
        _say(item.effect, indent=6)
    if plan.refused:
        print(f"  ({len(plan.refused)} matching package(s) are protected and were left out.)")


def cmd_android_apply(args: argparse.Namespace) -> int:
    plan = workflow.load_plan(Path(args.plan))
    if not plan.items:
        print("The plan is empty: nothing to do.")
        return EXIT_OK
    adb = _adb(args)
    _print_plan(plan)
    updaters = [item for item in plan.items if item.category == UPDATER]
    if updaters and not args.allow_updaters:
        _say("Updater packages in this plan will be skipped: they keep the TV's security "
             "updates working. Add --allow-updaters only if you accept that risk.")
    print()
    _say("A backup is saved before anything changes; 'cleantv android restore <backup>' "
         "undoes it.")
    if not args.yes:
        if not _confirm("Type APPLY to continue (anything else cancels): ", "APPLY"):
            print("Cancelled. Nothing was changed.")
            return EXIT_OK
        if updaters and args.allow_updaters and not _confirm(
                "Type UPDATES to also switch off software updaters: ", "UPDATES"):
            print("Cancelled. Nothing was changed.")
            return EXIT_OK
    result = workflow.apply_plan(adb, plan, allow_updaters=args.allow_updaters,
                                 progress=lambda message: print(f"  {message}"))
    print()
    if result.backup_path:
        print(f"Backup: {result.backup_path}")
    print(f"Disabled: {len(result.disabled) - len(result.rolled_back)}")
    for package, reason in result.skipped:
        print(f"  skipped {package}: {reason}")
    for package, reason in result.failed:
        print(f"  failed {package}: {reason}")
    status = EXIT_OK
    if result.still_disabled:
        _say(f"Health check failed ({'; '.join(result.problems)}), and these packages could not "
             f"be enabled again: {', '.join(result.still_disabled)}.")
        _say("Debugging is left ON so you can fix this. Run 'cleantv android restore "
             f"{result.backup_path}' now, or enable the packages in the TV's Apps settings.")
        return EXIT_REFUSED
    if result.problems:
        _say(f"Health check failed ({'; '.join(result.problems)}). Every change was undone "
             "automatically.")
        status = EXIT_REFUSED
    elif result.disabled:
        _say("Health check passed: the home screen, Settings and the keyboard still work.")
    _finish(adb, args)
    return status


def cmd_android_restore(args: argparse.Namespace) -> int:
    record = backups.load(Path(args.backup))
    pending = record.outstanding()
    if not pending:
        print("Nothing to restore: everything in this backup is already enabled.")
        return EXIT_OK
    adb = _adb(args)
    print(f"Packages to enable again ({len(pending)}):")
    for package in pending:
        print(f"  - {package}")
    if not args.yes and not _confirm("Type RESTORE to continue (anything else cancels): ",
                                     "RESTORE"):
        print("Cancelled. Nothing was changed.")
        return EXIT_OK
    result = workflow.restore(adb, record, force=args.force,
                              progress=lambda message: print(f"  {message}"))
    print(f"Enabled: {len(result.enabled)}; already enabled: {len(result.already)}")
    for package, reason in result.failed:
        print(f"  failed {package}: {reason}")
    _finish(adb, args)
    return EXIT_ERROR if result.failed else EXIT_OK


def _finish(adb: Adb, args: argparse.Namespace) -> None:
    print()
    if args.keep_adb_open:
        _say("Debugging is still on, as requested. Run 'cleantv android close' when you finish.")
        return
    _print_close(workflow.close_debugging(adb))


def cmd_android_close(args: argparse.Namespace) -> int:
    return EXIT_OK if _print_close(workflow.close_debugging(_adb(args))) else EXIT_ERROR


def cmd_android_backups(args: argparse.Namespace) -> int:
    paths = backups.list_backups()
    if not paths:
        print(f"No backups in {backups.default_dir()}")
        return EXIT_OK
    for path in paths:
        try:
            record = backups.load(path)
        except ValueError as exc:
            print(f"{path}  (unreadable: {exc})")
            continue
        device = record.device
        print(f"{path}")
        print(f"    {device.get('ro.product.manufacturer')} {device.get('ro.product.model')}, "
              f"{len(record.outstanding())} package(s) still disabled")
    return EXIT_OK


# --- parser -----------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cleantv",
        description="Privacy clean-up and safe debloating for smart TVs. Nothing on the TV "
                    "changes unless you apply a plan you have read.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p = sub.add_parser("identify", help="decode a TV model number")
    p.add_argument("model", help="model number from the back label, e.g. UA32H4500FUXXL")
    p.add_argument("--brand", help="limit decoding to one brand (samsung, lg, sony)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(func=cmd_identify)

    p = sub.add_parser("guide", help="step-by-step privacy clean-up with the remote")
    p.add_argument("model", nargs="?", help="model number; picks the right guide")
    p.add_argument("--platform", choices=sorted(guides.GUIDES), help="choose a guide directly")
    p.add_argument("--brand", help="brand, if the model number isn't recognised")
    p.add_argument("--list", action="store_true", help="list the available guides")
    p.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    p.add_argument("--out", metavar="FILE", help="save to a file instead of printing")
    p.set_defaults(func=cmd_guide)

    p = sub.add_parser("discover", help="find TVs on this network")
    p.add_argument("--timeout", type=float, default=3.0, help="seconds to listen (default 3)")
    p.add_argument("--no-describe", action="store_true",
                   help="don't read device descriptions, only list who answered")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("exposure", help="check which remote-control and debug services a TV "
                                        "exposes")
    p.add_argument("address", help="the TV's IP address, e.g. 192.168.1.20")
    p.add_argument("--timeout", type=float, default=1.0, help="seconds per port (default 1)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_exposure)

    p = sub.add_parser("dns", help="build a DNS blocklist for TV trackers")
    p.add_argument("--brand", action="append",
                   help=f"one or more of: {', '.join(dnslists.BRANDS)}, all (default all)")
    p.add_argument("--format", choices=dnslists.FORMATS, default="hosts")
    p.add_argument("--include-optional", action="store_true",
                   help="also block entries that can affect some features")
    p.add_argument("--fetch", action="append", choices=sorted(dnslists.FETCH_SOURCES),
                   help="also download a maintained list (HTTPS, certificate checked)")
    p.add_argument("--merge", action="append", metavar="FILE", help="also merge a list file")
    p.add_argument("--add", action="append", metavar="DOMAIN", help="block an extra domain")
    p.add_argument("--keep", action="append", metavar="DOMAIN",
                   help="never block this domain or its subdomains")
    p.add_argument("--list-keep", action="store_true", help="show the never-block list")
    p.add_argument("--out", metavar="FILE", help="save to a file instead of printing")
    p.set_defaults(func=cmd_dns)

    android = sub.add_parser("android", help="safe debloat for Android TV, Google TV and Fire "
                                             "TV (needs adb)")
    actions = android.add_subparsers(dest="action", metavar="ACTION")
    actions.required = True
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--adb", metavar="PATH", help="path to adb (default: PATH or CLEANTV_ADB)")
    common.add_argument("--serial", help="which device, when more than one is connected")

    p = actions.add_parser("pair", parents=[common],
                           help="pair with Android 11+ wireless debugging")
    p.add_argument("address", help="IP:port shown under 'Pair device with pairing code'")
    p.add_argument("--code", help="the six-digit code shown on the TV (asked for if omitted)")
    p.set_defaults(func=cmd_android_pair)

    p = actions.add_parser("connect", parents=[common], help="connect to a TV over the network")
    p.add_argument("address", help="the TV's IP address, optionally with :port")
    p.set_defaults(func=cmd_android_connect)

    p = actions.add_parser("scan", parents=[common], help="read-only: list what could be "
                                                          "disabled")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_android_scan)

    p = actions.add_parser("plan", parents=[common], help="write a reviewable plan file")
    p.add_argument("--out", required=True, metavar="FILE")
    p.add_argument("--profile", choices=workflow.PROFILES, default="safe")
    p.add_argument("--add", action="append", metavar="PACKAGE", help="also disable this package")
    p.add_argument("--skip", action="append", metavar="PACKAGE", help="leave this package alone")
    p.add_argument("--force", action="store_true", help="overwrite an existing plan file")
    p.set_defaults(func=cmd_android_plan)

    p = actions.add_parser("apply", parents=[common], help="apply a plan (backup first)")
    p.add_argument("plan", metavar="PLAN")
    p.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    p.add_argument("--allow-updaters", action="store_true",
                   help="allow disabling software updaters listed in the plan (not recommended)")
    p.add_argument("--keep-adb-open", action="store_true",
                   help="leave debugging on afterwards (not recommended)")
    p.set_defaults(func=cmd_android_apply)

    p = actions.add_parser("restore", parents=[common], help="undo a run from its backup")
    p.add_argument("backup", metavar="BACKUP")
    p.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    p.add_argument("--force", action="store_true",
                   help="restore even if the backup seems to belong to another TV")
    p.add_argument("--keep-adb-open", action="store_true",
                   help="leave debugging on afterwards (not recommended)")
    p.set_defaults(func=cmd_android_restore)

    p = actions.add_parser("close", parents=[common],
                           help="switch debugging off and check the port is closed")
    p.set_defaults(func=cmd_android_close)

    p = actions.add_parser("backups", help="list saved backups")
    p.set_defaults(func=cmd_android_backups)
    return parser


def _configure_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_output()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except workflow.SafetyError as exc:
        _err(str(exc))
        return EXIT_REFUSED
    except (AdbError, AddressError, workflow.PlanError, ValueError, OSError) as exc:
        _err(str(exc))
        return EXIT_ERROR
    except KeyboardInterrupt:
        _err("interrupted")
        return 130
