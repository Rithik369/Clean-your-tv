# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cleantv.android import backup as backups
from cleantv.android import workflow
from cleantv.android.adb import Adb, AdbError, pick_serial
from cleantv.android.catalog import classify
from cleantv.android.packages import (CORE, HOME, INPUT, SECURITY, TV_INPUT, UPDATER,
                                      protection_for, validate_package)
from cleantv.netutil import CLOSED, OPEN, AddressError
from tests.fake_tv import FakeTV

BLOAT = [
    "com.google.android.tvrecommendations",
    "com.google.android.feedback",
    "com.google.android.katniss",
    "com.vendor.adservice",
    "com.xiaomi.mitv.updateservice",
    "com.google.android.gms",
    "com.android.vending",
]


def make_adb(tv: FakeTV) -> Adb:
    return Adb("adb", serial=tv.serial, runner=tv)


class ProtectionTests(unittest.TestCase):
    def test_core_security_and_tv_input_are_protected(self):
        self.assertEqual(protection_for("com.android.systemui").kind, CORE)
        self.assertEqual(protection_for("com.android.providers.tv").kind, CORE)
        self.assertEqual(protection_for("com.google.android.gms").kind, SECURITY)
        self.assertEqual(protection_for("com.android.vending").kind, SECURITY)
        self.assertEqual(protection_for("com.mediatek.tvinput").kind, TV_INPUT)

    def test_updaters_are_protected(self):
        for name in ("com.xiaomi.mitv.updateservice", "com.tcl.versionUpdateApp",
                     "com.hisense.tv.ota", "com.amazon.tv.forcedotaupdater.v2",
                     "com.mediatek.tv.systemupdater"):
            self.assertEqual(protection_for(name).kind, UPDATER, name)

    def test_home_and_keyboard_detected_on_device_are_protected(self):
        self.assertEqual(protection_for("com.example.launcher", home_packages=[
            "com.example.launcher"]).kind, HOME)
        self.assertEqual(protection_for("com.example.typing", ime_packages=[
            "com.example.typing"]).kind, INPUT)

    def test_ordinary_packages_are_not_protected(self):
        self.assertIsNone(protection_for("com.google.android.tvrecommendations"))
        self.assertIsNone(protection_for("com.android.rotationresolver"))


class CatalogTests(unittest.TestCase):
    def test_known_and_guessed(self):
        self.assertFalse(classify("com.google.android.feedback").guessed)
        guess = classify("com.vendor.adservice")
        self.assertTrue(guess.guessed)
        self.assertEqual(guess.category, "ads")
        self.assertEqual(classify("com.vendor.analytics").category, "telemetry")

    def test_short_words_do_not_match_as_prefixes(self):
        self.assertIsNone(classify("com.adobe.acrobat"))
        self.assertIsNone(classify("com.example.address"))


class AdbTests(unittest.TestCase):
    def test_shell_refuses_unsafe_arguments(self):
        tv = FakeTV(BLOAT)
        adb = make_adb(tv)
        for bad in ("pkg;reboot", "a b", "$(id)", "x|y", "`id`", "a\nb", "com.foo\n", ""):
            with self.assertRaises(AdbError):
                adb.shell("pm", "disable-user", bad)
        self.assertEqual(tv.calls, [])
        with self.assertRaises(ValueError):
            validate_package("com.foo\n")

    def test_commands_target_the_chosen_device(self):
        tv = FakeTV(BLOAT)
        make_adb(tv).packages("-e")
        self.assertEqual(tv.calls[0][:3], ["adb", "-s", tv.serial])

    def test_connect_only_to_home_network(self):
        adb = make_adb(FakeTV(BLOAT))
        with self.assertRaises(AddressError):
            adb.connect("8.8.8.8")
        self.assertEqual(adb.connect("192.168.1.20"), "192.168.1.20:5555")

    def test_pair_only_to_home_network_with_a_port_and_code(self):
        tv = FakeTV(BLOAT)
        adb = make_adb(tv)
        self.assertEqual(adb.pair("192.168.1.20:37123", "123456"), "192.168.1.20:37123")
        self.assertEqual(tv.calls[0], ["adb", "pair", "192.168.1.20:37123", "123456"])
        for address in ("8.8.8.8:37123", "192.168.1.20", "tv.local:37123"):
            with self.assertRaises(AddressError, msg=address):
                adb.pair(address, "123456")
        with self.assertRaises(AdbError):
            adb.pair("192.168.1.20:37123", "12ab")
        self.assertEqual(len(tv.calls), 1)

    def test_pair_failure_is_reported(self):
        with self.assertRaisesRegex(AdbError, "Wrong password"):
            make_adb(FakeTV(BLOAT)).pair("192.168.1.20:37123", "000000")

    def test_connect_failure_is_reported(self):
        def runner(command, **kwargs):
            import subprocess
            return subprocess.CompletedProcess(
                command, 0, stdout="failed to connect to '192.168.1.20:5555': refused\n",
                stderr="")
        with self.assertRaises(AdbError):
            Adb("adb", runner=runner).connect("192.168.1.20")

    def test_pick_serial(self):
        tv = FakeTV(BLOAT)
        self.assertEqual(pick_serial(Adb("adb", runner=tv)), tv.serial)
        waiting = FakeTV(BLOAT, state="unauthorized")
        with self.assertRaisesRegex(AdbError, "hasn't allowed"):
            pick_serial(Adb("adb", runner=waiting))

    def test_every_home_screen_is_protected(self):
        tv = FakeTV(BLOAT, extra_homes=["com.vendor.tvhome"], no_default_home=True)
        adb = make_adb(tv)
        self.assertEqual(adb.home_packages(),
                         {"com.google.android.tvlauncher", "com.vendor.tvhome"})
        with self.assertRaises(workflow.PlanError):
            workflow.make_plan(workflow.scan(adb), add=["com.vendor.tvhome"])


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        no_wait = mock.patch("cleantv.android.workflow.time.sleep", lambda seconds: None)
        no_wait.start()
        self.addCleanup(no_wait.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def scan_plan(self, tv, profile="safe", add=()):
        adb = make_adb(tv)
        return adb, workflow.make_plan(workflow.scan(adb), profile, add)

    def test_safe_profile_picks_only_documented_safe_packages(self):
        _, plan = self.scan_plan(FakeTV(BLOAT))
        self.assertEqual([i.package for i in plan.items], [
            "com.google.android.feedback", "com.google.android.tvrecommendations"])

    def test_balanced_profile_adds_name_guesses(self):
        _, plan = self.scan_plan(FakeTV(BLOAT), "balanced")
        self.assertIn("com.vendor.adservice", [i.package for i in plan.items])
        self.assertNotIn("com.google.android.katniss", [i.package for i in plan.items])

    def test_protected_packages_cannot_be_added(self):
        with self.assertRaises(workflow.PlanError):
            self.scan_plan(FakeTV(BLOAT), add=["com.google.android.gms"])
        _, plan = self.scan_plan(FakeTV(BLOAT), add=["com.xiaomi.mitv.updateservice"])
        item = [i for i in plan.items if i.package == "com.xiaomi.mitv.updateservice"][0]
        self.assertEqual((item.category, item.risk), (UPDATER, "high"))

    def test_apply_backs_up_then_disables(self):
        tv = FakeTV(BLOAT)
        adb, plan = self.scan_plan(tv)
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        self.assertEqual(sorted(result.disabled), [i.package for i in plan.items])
        self.assertFalse(tv.enabled("com.google.android.feedback"))
        record = backups.load(result.backup_path)
        self.assertEqual(sorted(record.outstanding()), sorted(result.disabled))
        self.assertEqual(result.problems, [])

    def test_apply_refuses_a_plan_for_another_tv(self):
        _, plan = self.scan_plan(FakeTV(BLOAT))
        other = FakeTV(BLOAT, props={"ro.serialno": "OTHER"})
        with self.assertRaises(workflow.SafetyError):
            workflow.apply_plan(make_adb(other), plan, backup_dir=self.dir)
        self.assertTrue(other.enabled("com.google.android.feedback"))

    def test_apply_rechecks_protection_for_edited_plans(self):
        tv = FakeTV(BLOAT)
        adb, plan = self.scan_plan(tv)
        plan.items.append(workflow.PlanItem("com.android.vending", "x", "app", "low", "x"))
        plan.items.append(workflow.PlanItem("com.xiaomi.mitv.updateservice", "x", UPDATER,
                                            "high", "x"))
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        skipped = dict(result.skipped)
        self.assertIn("com.android.vending", skipped)
        self.assertIn("com.xiaomi.mitv.updateservice", skipped)
        self.assertTrue(tv.enabled("com.android.vending"))

        allowed = workflow.apply_plan(adb, plan, allow_updaters=True, backup_dir=self.dir)
        self.assertIn("com.xiaomi.mitv.updateservice", allowed.disabled)

    def test_home_screen_that_stops_running_triggers_rollback(self):
        tv = FakeTV(BLOAT, home_needs=["com.vendor.adservice"])
        adb, plan = self.scan_plan(tv, "balanced")
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        self.assertEqual(result.problems, ["the home screen app no longer starts"])
        self.assertEqual(sorted(result.rolled_back), sorted(result.disabled))
        self.assertEqual(result.still_disabled, [])
        self.assertTrue(tv.enabled("com.vendor.adservice"))
        self.assertEqual(backups.load(result.backup_path).outstanding(), [])

    def test_unknown_process_state_never_triggers_rollback(self):
        tv = FakeTV(BLOAT, home_needs=["com.vendor.adservice"], pidof_supported=False)
        adb, plan = self.scan_plan(tv, "balanced")
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        self.assertEqual(result.problems, [])
        self.assertFalse(tv.enabled("com.vendor.adservice"))

    def test_incomplete_rollback_is_reported(self):
        tv = FakeTV(BLOAT, home_needs=["com.vendor.adservice"],
                    refuse_enable=["com.vendor.adservice"])
        adb, plan = self.scan_plan(tv, "balanced")
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        self.assertEqual(result.still_disabled, ["com.vendor.adservice"])
        self.assertEqual(backups.load(result.backup_path).outstanding(),
                         ["com.vendor.adservice"])

    def test_interrupted_apply_can_be_restored(self):
        tv = FakeTV(BLOAT, timeout_on=["com.google.android.tvrecommendations"])
        adb, plan = self.scan_plan(tv)
        with self.assertRaises(AdbError):
            workflow.apply_plan(adb, plan, backup_dir=self.dir)
        record = backups.load(backups.list_backups(self.dir)[0])
        self.assertEqual(record.outstanding(), ["com.google.android.feedback",
                                                "com.google.android.tvrecommendations"])
        restored = workflow.restore(adb, record)
        self.assertEqual(sorted(restored.enabled), ["com.google.android.feedback",
                                                    "com.google.android.tvrecommendations"])
        self.assertTrue(tv.enabled("com.google.android.tvrecommendations"))

    def test_restore_enables_what_was_disabled_once(self):
        tv = FakeTV(BLOAT, refuse=["com.google.android.feedback"])
        adb, plan = self.scan_plan(tv)
        result = workflow.apply_plan(adb, plan, backup_dir=self.dir)
        self.assertEqual(result.disabled, ["com.google.android.tvrecommendations"])
        self.assertEqual(len(result.failed), 1)
        record = backups.load(result.backup_path)
        restored = workflow.restore(adb, record)
        self.assertEqual(restored.enabled, ["com.google.android.tvrecommendations"])
        self.assertTrue(tv.enabled("com.google.android.tvrecommendations"))
        self.assertEqual(backups.load(result.backup_path).outstanding(), [])

    def test_plan_round_trip_and_validation(self):
        _, plan = self.scan_plan(FakeTV(BLOAT))
        path = self.dir / "plan.json"
        workflow.save_plan(plan, path)
        self.assertEqual(workflow.load_plan(path).items, plan.items)
        path.write_text(path.read_text().replace("com.google.android.feedback",
                                                 "com.x;reboot"), encoding="utf-8")
        with self.assertRaises(workflow.PlanError):
            workflow.load_plan(path)

    def test_adb_security_warnings(self):
        levels = [level for level, _ in workflow.adb_warnings({
            "ro.adb.secure": "0", "persist.adb.tcp.port": "5555",
            "adb.serial": "192.168.1.20:5555"})]
        self.assertEqual(levels, ["high", "medium", "info"])


class BackupTests(unittest.TestCase):
    def test_tampering_and_bad_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = backups.create({"ro.product.model": "TV"}, {"com.example.ads": "enabled"},
                                    Path(tmp))
            record.record("com.example.ads", "disabled")
            text = record.path.read_text(encoding="utf-8")
            record.path.write_text(text.replace('"disabled"', '"enabled"', 1), encoding="utf-8")
            with self.assertRaises(ValueError):
                backups.load(record.path)

            data = dict(record.data)
            data["changes"] = [{"package": "com.x;reboot", "action": "disabled", "at": ""}]
            backups._write(record.path, data)
            with self.assertRaises(ValueError):
                backups.load(record.path)


class CloseTests(unittest.TestCase):
    def test_close_switches_debugging_off_and_checks_the_port(self):
        tv = FakeTV(BLOAT)
        states = iter([OPEN, CLOSED])
        result = workflow.close_debugging(make_adb(tv), probe=lambda h, p, t: next(states),
                                          sleep=lambda s: None)
        self.assertEqual(tv.settings_order, ["adb_enabled", "adb_wifi_enabled"])
        self.assertIn(["adb", "disconnect", tv.serial], tv.calls)
        self.assertTrue(result.verified_closed)

    def test_close_checks_the_session_port_and_5555(self):
        probed = []
        tv = FakeTV(BLOAT, serial="192.168.1.20:37123")
        result = workflow.close_debugging(make_adb(tv), probe=lambda h, p, t: (
            probed.append(p) or CLOSED), sleep=lambda s: None)
        self.assertEqual(sorted(probed), [5555, 37123])
        self.assertTrue(result.verified_closed)

    def test_close_reports_a_port_that_stays_open(self):
        ticks = iter(range(100))
        result = workflow.close_debugging(make_adb(FakeTV(BLOAT)),
                                          probe=lambda h, p, t: OPEN, wait_seconds=3,
                                          sleep=lambda s: None, clock=lambda: next(ticks))
        self.assertFalse(result.verified_closed)
        self.assertEqual(result.open_ports, [5555])

    def test_usb_close_waits_for_the_device_to_disappear(self):
        tv = FakeTV(BLOAT, serial="USB123")
        self.assertTrue(workflow.close_debugging(make_adb(tv), sleep=lambda s: None)
                        .verified_closed)
        stubborn = FakeTV(BLOAT, serial="USB123", ignore_settings=True)
        ticks = iter(range(100))
        result = workflow.close_debugging(make_adb(stubborn), wait_seconds=3,
                                          sleep=lambda s: None, clock=lambda: next(ticks))
        self.assertFalse(result.verified_closed)


if __name__ == "__main__":
    unittest.main()
