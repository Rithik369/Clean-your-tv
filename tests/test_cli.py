# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cleantv import cli
from cleantv.android import backup as backups
from cleantv.android.adb import Adb
from tests.fake_tv import FakeTV


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_identify(self):
        code, out, _ = run("identify", "UA32H4500FUXXL")
        self.assertEqual(code, 0)
        self.assertIn("Year:       2014", out)
        self.assertIn("Sold in:    India", out)
        self.assertEqual(run("identify", "ABC123")[0], 1)

    def test_guide_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "guide.md"
            code, _, _ = run("guide", "UA32H4500FUXXL", "--format", "markdown", "--out",
                             str(target))
            self.assertEqual(code, 0)
            self.assertIn("# Samsung Smart TV 2011-2014", target.read_text(encoding="utf-8"))
        self.assertEqual(run("guide", "ABC123")[0], 1)

    def test_dns_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "list.txt"
            code, out, _ = run("dns", "--brand", "samsung,lg", "--out", str(target))
            self.assertEqual(code, 0)
            text = target.read_text(encoding="utf-8")
            self.assertIn("0.0.0.0 samsungacr.com", text)
            self.assertIn("0.0.0.0 lgsmartad.com", text)
            self.assertNotIn("roku", text.split("\n\n", 1)[1])

    def test_dns_merge_reports_dropped_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "other.txt"
            source.write_text("samsungcloudsolution.com\ntracker.example.com\n", encoding="utf-8")
            code, out, err = run("dns", "--brand", "samsung", "--merge", str(source))
        self.assertEqual(code, 0)
        self.assertIn("tracker.example.com", out)
        self.assertIn("samsungcloudsolution.com: would block", err)

    def test_exposure_refuses_addresses_outside_the_home(self):
        code, _, err = run("exposure", "8.8.8.8")
        self.assertEqual(code, 1)
        self.assertIn("not a home-network address", err)


class AndroidCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.tv = FakeTV(["com.google.android.tvrecommendations", "com.google.android.feedback"])
        patches = [
            mock.patch.object(cli, "find_adb", lambda explicit=None: "adb"),
            mock.patch.object(cli, "Adb", lambda path, serial=None: Adb(path, serial, self.tv)),
            mock.patch.object(backups, "default_dir", lambda: self.dir / "backups"),
            mock.patch("cleantv.android.workflow.time.sleep", lambda seconds: None),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_plan_apply_restore(self):
        plan = self.dir / "plan.json"
        code, out, _ = run("android", "plan", "--out", str(plan))
        self.assertEqual(code, 0, out)
        self.assertIn("2 package(s) to disable", out)
        self.assertEqual(run("android", "plan", "--out", str(plan))[0], 1)  # no overwrite

        with mock.patch("builtins.input", return_value="no"):
            code, out, _ = run("android", "apply", str(plan))
        self.assertIn("Cancelled", out)
        self.assertTrue(self.tv.enabled("com.google.android.feedback"))

        code, out, _ = run("android", "apply", str(plan), "--yes", "--keep-adb-open")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.tv.enabled("com.google.android.feedback"))
        self.assertIn("Health check passed", out)

        backup_file = backups.list_backups()[0]
        code, out, _ = run("android", "restore", str(backup_file), "--yes", "--keep-adb-open")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.tv.enabled("com.google.android.feedback"))
        self.assertIn("Nothing to restore", run("android", "restore", str(backup_file))[1])

    def test_pair_with_wireless_debugging(self):
        code, out, _ = run("android", "pair", "192.168.1.20:37123", "--code", "123456")
        self.assertEqual(code, 0, out)
        self.assertIn("Paired with 192.168.1.20:37123", out)
        with mock.patch("builtins.input", return_value="123456"):
            code, out, _ = run("android", "pair", "192.168.1.20:37123")
        self.assertEqual(code, 0, out)
        code, _, err = run("android", "pair", "192.168.1.20:37123", "--code", "000000")
        self.assertEqual(code, 1)
        self.assertIn("Wrong password", err)
        self.assertEqual(run("android", "pair", "8.8.8.8:37123", "--code", "123456")[0], 1)

    def test_incomplete_rollback_keeps_debugging_on(self):
        self.tv = FakeTV(["com.vendor.adservice"], home_needs=["com.vendor.adservice"],
                         refuse_enable=["com.vendor.adservice"])
        plan = self.dir / "plan.json"
        self.assertEqual(run("android", "plan", "--profile", "balanced", "--out", str(plan))[0], 0)
        code, out, _ = run("android", "apply", str(plan), "--yes")
        self.assertEqual(code, 3, out)
        self.assertIn("Debugging is left ON", out)
        self.assertEqual(self.tv.settings, {})


if __name__ == "__main__":
    unittest.main()
