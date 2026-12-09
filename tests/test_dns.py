# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT

import io
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone

from cleantv import dnslists


class DomainTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(dnslists.normalize_domain(" Ads.Example.COM. "), "ads.example.com")
        self.assertEqual(dnslists.normalize_domain("*.example.com"), "example.com")
        for bad in ("localhost", "1.2.3.4", "-bad.com", "a..b", "exa mple.com", "x" * 300):
            with self.assertRaises(ValueError, msg=bad):
                dnslists.normalize_domain(bad)

    def test_keep_conflicts(self):
        keeps = dnslists.KEEP
        self.assertIsNotNone(dnslists.keep_conflict("samsungcloudsolution.com", keeps))
        self.assertIsNotNone(dnslists.keep_conflict("time.samsungcloudsolution.com", keeps))
        self.assertIsNotNone(dnslists.keep_conflict("www.samsungotn.net", keeps))
        self.assertIsNotNone(dnslists.keep_conflict("pavv.co.kr", keeps))
        self.assertIsNone(dnslists.keep_conflict("acr0.samsungcloudsolution.com", keeps))
        self.assertIsNone(dnslists.keep_conflict("osb.samsungqbe.com", keeps))


class BuildTests(unittest.TestCase):
    def test_built_in_list_never_blocks_a_protected_name(self):
        result = dnslists.build(dnslists.BRANDS, include_optional=True)
        self.assertEqual(result.dropped, [])
        self.assertEqual(len(result.domains), len(set(result.domains)))

    def test_optional_entries_need_the_flag(self):
        core = dnslists.build(["samsung"]).domains
        full = dnslists.build(["samsung"], include_optional=True).domains
        self.assertNotIn("acr0.samsungcloudsolution.com", core)
        self.assertIn("acr0.samsungcloudsolution.com", full)
        self.assertIn("samsungacr.com", core)

    def test_merged_entries_that_break_updates_are_dropped(self):
        merged = ["samsungcloudsolution.com", "www.samsungotn.net", "pavv.co.kr",
                  "acr0.samsungcloudsolution.com", "tracker.example.com"]
        result = dnslists.build(["lg"], merged=merged, extra_keep=["example.com"])
        self.assertIn("acr0.samsungcloudsolution.com", result.domains)
        self.assertIn("lgsmartad.com", result.domains)
        dropped = [domain for domain, _ in result.dropped]
        self.assertEqual(dropped, ["samsungcloudsolution.com", "www.samsungotn.net",
                                   "pavv.co.kr", "tracker.example.com"])

    def test_unknown_brand(self):
        with self.assertRaises(ValueError):
            dnslists.build(["nokia"])


class RenderParseTests(unittest.TestCase):
    def setUp(self):
        self.result = dnslists.build(["roku"])
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def test_formats(self):
        hosts = dnslists.render(self.result, "hosts", self.now)
        self.assertIn("0.0.0.0 ads.roku.com", hosts)
        self.assertIn("2026-01-01 00:00 UTC", hosts)
        self.assertIn("address=/ads.roku.com/", dnslists.render(self.result, "dnsmasq"))
        adblock = dnslists.render(self.result, "adblock")
        self.assertIn("||ads.roku.com^", adblock)
        self.assertIn("@@||samsungotn.net^", adblock)
        self.assertTrue(adblock.startswith("! "))
        with self.assertRaises(ValueError):
            dnslists.render(self.result, "csv")

    def test_rendered_lists_parse_back(self):
        for fmt in dnslists.FORMATS:
            found, _ = dnslists.parse_list(dnslists.render(self.result, fmt))
            self.assertTrue(set(self.result.domains) <= set(found), fmt)

    def test_parse_mixed_input(self):
        text = "\n".join([
            "# comment", "! adblock comment", "[Adblock Plus]",
            "0.0.0.0 a.example.com b.example.com", "127.0.0.1 localhost",
            "||c.example.com^$important", "@@||d.example.com^", "e.example.com # note",
            "address=/f.example.com/", "*.g.example.com", "not a rule at all", "1.2.3.4",
            "youtube.com##.ad-banner", "example.org#@#.sponsor", "example.net#?#div:has(.ad)",
        ])
        found, skipped = dnslists.parse_list(text)
        self.assertEqual(found, ["a.example.com", "b.example.com", "c.example.com",
                                 "e.example.com", "f.example.com", "g.example.com"])
        self.assertEqual(skipped, 7)


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def __init__(self, body):
        self.body = body
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        return _Response(self.body)


class FetchTests(unittest.TestCase):
    def test_sources_are_https_on_the_allowed_host(self):
        for url in dnslists.FETCH_SOURCES.values():
            self.assertTrue(url.startswith("https://raw.githubusercontent.com/"), url)

    def test_fetch_reads_and_caps_size(self):
        opener = _Opener(b"ads.example.com\n")
        self.assertEqual(dnslists.fetch_list("hagezi-samsung", opener=opener),
                         "ads.example.com\n")
        self.assertIn("cleantv/", opener.requests[0].get_header("User-agent"))
        with self.assertRaises(ValueError):
            dnslists.fetch_list("hagezi-samsung",
                                opener=_Opener(b"x" * (dnslists.MAX_FETCH_BYTES + 1)))
        with self.assertRaises(ValueError):
            dnslists.fetch_list("somewhere-else", opener=opener)

    def test_redirects_are_refused(self):
        handler = dnslists._RefuseRedirects()
        request = urllib.request.Request("https://raw.githubusercontent.com/x")
        with self.assertRaises(urllib.error.HTTPError):
            handler.redirect_request(request, None, 302, "Found", {}, "https://evil.example/")

    def test_default_opener_verifies_certificates(self):
        captured = {}
        original = urllib.request.build_opener

        def spy(*handlers):
            captured["handlers"] = handlers
            raise OSError("stop before any network access")

        urllib.request.build_opener = spy
        try:
            with self.assertRaises(OSError):
                dnslists.fetch_list("hagezi-roku")
        finally:
            urllib.request.build_opener = original
        https = [h for h in captured["handlers"] if isinstance(h, urllib.request.HTTPSHandler)]
        context = https[0]._context
        import ssl
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)


if __name__ == "__main__":
    unittest.main()
