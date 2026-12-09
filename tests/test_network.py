# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT

import socket
import unittest

from cleantv import discover, exposure
from cleantv.netutil import (CLOSED, OPEN, AddressError, parse_host_port,
                             require_local_address, tcp_probe)


class AddressTests(unittest.TestCase):
    def test_home_network_addresses_only(self):
        for good in ("192.168.1.20", "10.0.0.5", "172.16.4.1", "169.254.3.3", "fe80::1",
                     "fd00::5", "[fe80::1%eth0]"):
            require_local_address(good)
        for bad in ("8.8.8.8", "127.0.0.1", "100.64.0.1", "0.0.0.0", "172.32.0.1",
                    "2001:4860:4860::8888", "tv.local", "", "192.168.1.300"):
            with self.assertRaises(AddressError, msg=bad):
                require_local_address(bad)

    def test_parse_host_port(self):
        self.assertEqual(parse_host_port("192.168.1.20", 5555), ("192.168.1.20", 5555))
        self.assertEqual(parse_host_port("192.168.1.20:4321", 5555), ("192.168.1.20", 4321))
        self.assertEqual(parse_host_port("[fe80::1]:5555", 1), ("fe80::1", 5555))
        for bad in ("192.168.1.20:0", "192.168.1.20:99999", "192.168.1.20:x"):
            with self.assertRaises(AddressError, msg=bad):
                parse_host_port(bad, 5555)

    def test_tcp_probe(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            self.assertEqual(tcp_probe("127.0.0.1", port, 2.0), OPEN)
        self.assertIn(tcp_probe("127.0.0.1", port, 2.0), (CLOSED, "filtered"))


class ExposureTests(unittest.TestCase):
    def test_report(self):
        open_ports = {5555, 8001}
        results = exposure.check("192.168.1.20", probe=lambda h, p, t: (
            OPEN if p in open_ports else CLOSED))
        self.assertEqual(exposure.summary(results), {"high": 1, "medium": 0, "info": 1})
        report = exposure.format_report("192.168.1.20", results)
        self.assertLess(report.index("5555"), report.index("8001"))
        self.assertIn("cleantv android close", report)
        data = exposure.to_dict("192.168.1.20", results)
        self.assertEqual([p["port"] for p in data["open"]], [5555, 8001])

    def test_nothing_open(self):
        results = exposure.check("192.168.1.20", probe=lambda h, p, t: CLOSED)
        self.assertIn("None of the known TV ports are open",
                      exposure.format_report("192.168.1.20", results))


DESCRIPTION = b"""<?xml version="1.0"?>
<root xmlns="urn:schemas-upnp-org:device-1-0"><device>
<friendlyName>[TV] Living Room</friendlyName><manufacturer>Samsung Electronics</manufacturer>
<modelName>UA32H4500</modelName><modelNumber>AllShare1.0</modelNumber></device></root>"""

REPLY = (b"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\n"
         b"LOCATION: http://192.168.1.20:7676/dmr\r\nSERVER: SHP, UPnP/1.0, Samsung UPnP SDK/1.0"
         b"\r\nST: urn:dial-multiscreen-org:service:dial:1\r\n\r\n")


class _FakeSocket:
    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.closed = False

    def settimeout(self, value):
        pass

    def sendto(self, data, address):
        self.sent.append((data, address))

    def recvfrom(self, size):
        if self.replies:
            return self.replies.pop(0)
        raise socket.timeout()

    def close(self):
        self.closed = True


class DiscoverTests(unittest.TestCase):
    def test_parse_reply_and_description(self):
        headers = discover.parse_response(REPLY)
        self.assertEqual(headers["LOCATION"], "http://192.168.1.20:7676/dmr")
        self.assertIsNotNone(discover.parse_response(b"HTTP/1.0 200 OK\r\nST: x\r\n\r\n"))
        self.assertIsNone(discover.parse_response(b"NOTIFY * HTTP/1.1\r\n\r\n"))
        fields = discover.parse_description(DESCRIPTION)
        self.assertEqual(fields["model_name"], "UA32H4500")
        self.assertEqual(fields["manufacturer"], "Samsung Electronics")

    def test_unsafe_descriptions_are_refused(self):
        dtd = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><root>&a;</root>'
        for body in (dtd.encode("utf-8"),
                     dtd.replace('"1.0"', '"1.0" encoding="UTF-16"').encode("utf-16")):
            with self.assertRaises(ValueError):
                discover.parse_description(body)
        with self.assertRaises(ValueError):
            discover.fetch_description("http://192.168.1.99/desc.xml", "192.168.1.20")
        with self.assertRaises(ValueError):
            discover.fetch_description("https://192.168.1.20/desc.xml", "192.168.1.20")

    def test_discover_keeps_home_network_replies_only(self):
        fake = _FakeSocket([
            (REPLY, ("192.168.1.20", 1900)),
            (REPLY.replace(b"dial:1", b"dial:2"), ("192.168.1.20", 1900)),
            (REPLY, ("203.0.113.9", 1900)),
            (b"garbage", ("192.168.1.30", 1900)),
        ])
        ticks = iter(range(100))
        described = []

        def describer(location, ip):
            described.append((location, ip))
            return discover.parse_description(DESCRIPTION)

        devices = discover.discover(timeout=5, socket_factory=lambda: fake,
                                    describer=describer, clock=lambda: next(ticks))
        self.assertTrue(fake.closed)
        self.assertEqual(len(fake.sent), len(discover.DEFAULT_TARGETS))
        self.assertEqual([d.ip for d in devices], ["192.168.1.20"])
        device = devices[0]
        self.assertEqual(len(device.targets), 2)
        self.assertEqual(device.kind, "Samsung TV")
        self.assertEqual(described, [("http://192.168.1.20:7676/dmr", "192.168.1.20")])

    def test_describer_errors_do_not_stop_discovery(self):
        fake = _FakeSocket([(REPLY, ("192.168.1.20", 1900))])
        ticks = iter(range(100))

        def broken(location, ip):
            raise ValueError("bad xml")

        devices = discover.discover(timeout=3, socket_factory=lambda: fake, describer=broken,
                                    clock=lambda: next(ticks))
        self.assertEqual(devices[0].description_error, "bad xml")


if __name__ == "__main__":
    unittest.main()
