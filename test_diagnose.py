"""Automated tests that simulate each fault. They work on any computer.

Run with: python -m unittest -v
"""

import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import diagnose

HEALTHY = {
    "adapters": [{"Name": "Wi-Fi", "Status": "Up"}],
    "ips": ["192.168.1.20"],
    "gateways": ["192.168.1.1"],
    "dns_servers": ["192.168.1.1"],
}
ALL_REPLY = ["192.168.1.1", "8.8.8.8", "1.1.1.1"]


def fake_output(text="", returncode=0, stderr=""):
    """Imitate the result of subprocess.run()."""
    return SimpleNamespace(stdout=text, returncode=returncode, stderr=stderr)


class TestLayers(unittest.TestCase):
    def run_with(self, replies=ALL_REPLY, dns_works=True, **changes):
        """Run the checks on a simulated PC and return the results."""
        def fake_lookup(name):
            if not dns_works:
                raise OSError("lookup failed")
            return "203.0.113.5"

        with patch("diagnose.ping", lambda address: address in replies), \
                patch("diagnose.socket.gethostbyname", fake_lookup), \
                patch("builtins.print"):
            return diagnose.run_checks({**HEALTHY, **changes})

    def assert_stops_at(self, results, name):
        """Only the last check failed, and it was the expected one."""
        self.assertEqual(results[-1][:2], (name, False))
        self.assertTrue(all(passed for _, passed, _ in results[:-1]))

    def test_healthy(self):
        results = self.run_with()
        self.assertEqual(len(results), 5)
        self.assertTrue(all(passed for _, passed, _ in results))
        self.assertEqual(diagnose.get_advice(results), diagnose.NO_FAULT_ADVICE)

    def test_adapter_disconnected(self):
        adapters = [{"Name": "Wi-Fi", "Status": "Disconnected"}]
        self.assert_stops_at(self.run_with(adapters=adapters), "Network adapter")

    def test_no_adapter(self):
        self.assert_stops_at(self.run_with(adapters=[]), "Network adapter")

    def test_apipa_address(self):
        self.assert_stops_at(self.run_with(ips=["169.254.1.1"]), "IP address")

    def test_no_ip_address(self):
        self.assert_stops_at(self.run_with(ips=[]), "IP address")

    def test_no_gateway(self):
        self.assert_stops_at(self.run_with(gateways=[]), "Router")

    def test_router_silent(self):
        self.assert_stops_at(self.run_with(replies=[]), "Router")

    def test_internet_down(self):
        self.assert_stops_at(self.run_with(replies=["192.168.1.1"]), "Internet")

    def test_second_internet_address_is_enough(self):
        results = self.run_with(replies=["192.168.1.1", "1.1.1.1"])
        self.assertTrue(results[-1][1])

    def test_dns_down(self):
        self.assert_stops_at(self.run_with(dns_works=False), "DNS")


class TestReadingWindows(unittest.TestCase):
    def ping_with(self, text):
        with patch("diagnose.subprocess.run", return_value=fake_output(text)):
            return diagnose.ping("192.168.1.1")

    def test_ping_reply(self):
        self.assertTrue(self.ping_with("Reply from 192.168.1.1: time=2ms TTL=64"))

    def test_ping_unreachable_is_not_a_reply(self):
        self.assertFalse(self.ping_with(
            "Reply from 192.168.1.20: Destination host unreachable."))

    def test_only_connected_adapters_count(self):
        addresses = [
            {"InterfaceAlias": "Wi-Fi", "IPAddress": "192.168.1.20"},
            {"InterfaceAlias": "Ethernet", "IPAddress": "169.254.9.9"},
        ]
        self.assertEqual(diagnose.get_ips(addresses, ["Wi-Fi"]), ["192.168.1.20"])

    def test_vpn_gateway_is_ignored(self):
        routes = [
            {"InterfaceAlias": "VPN", "NextHop": "10.0.0.1"},
            {"InterfaceAlias": "Wi-Fi", "NextHop": "192.168.1.1"},
        ]
        self.assertEqual(diagnose.get_gateways(routes, ["Wi-Fi"]), ["192.168.1.1"])

    def test_powershell_problems_give_clear_errors(self):
        problems = [
            {"side_effect": FileNotFoundError},
            {"side_effect": subprocess.TimeoutExpired("powershell", 30)},
            {"return_value": fake_output(returncode=1, stderr="denied")},
            {"return_value": fake_output("not json")},
        ]
        for problem in problems:
            with self.subTest(problem=problem), \
                    patch("diagnose.subprocess.run", **problem), \
                    self.assertRaises(RuntimeError):
                diagnose.run_powershell("anything")


class TestTicket(unittest.TestCase):
    def test_ticket_is_saved_with_all_fields(self):
        now = datetime(2026, 1, 15, 10, 30, 0)
        results = [("Network adapter", True, "ok"), ("IP address", False, "bad")]
        text = diagnose.build_ticket(HEALTHY, results, now)
        with tempfile.TemporaryDirectory() as folder, \
                patch("diagnose.TICKET_FOLDER", Path(folder) / "tickets"):
            path = diagnose.save_ticket(text, now)
            saved = path.read_text(encoding="utf-8")

        self.assertEqual(path.name, "ticket_2026-01-15_10-30-00.txt")
        for part in ("2026-01-15 10:30:00", "Computer name:", "192.168.1.20",
                     "Gateway:       192.168.1.1", "DNS servers:   192.168.1.1",
                     "[FAIL] IP address: bad", *diagnose.ADVICE["IP address"]):
            self.assertIn(part, saved)


if __name__ == "__main__":
    unittest.main()
