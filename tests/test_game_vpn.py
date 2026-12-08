"""Verify game VPN profile generation, Paqet pairing and peer lifecycle."""
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_relay import relay
import panel
import game_vpn as vpn


class GameVPNTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.manager = panel.Manager(True, 8765)
        self.vpn = vpn.GameVPN(Path(directory.name), self.manager)
        self.gateway = {"tunnel": "frankfurt-core", "address": "8.8.8.8", "protocols": ["wireguard", "openvpn"]}
        self.vpn.gateway(self.gateway)

    def test_pairing_adds_and_only_removes_owned_udp_forwards(self):
        name = "tehran-edge"
        before = self.manager.full_config(name)
        pair = self.vpn.gateway_file()
        self.assertNotIn("wg_private", pair)
        self.assertNotIn("server_key", pair)
        data = {"tunnel": name, "address": "vpn.example.org", "profile": pair, "openvpn": 21194}
        with patch.object(self.vpn, "demo", False):
            with self.assertRaisesRegex(relay.p.Problem, "مطابقت"):
                self.vpn.ingress(data)
        paired = self.vpn.ingress(data)
        self.assertTrue(paired["ingress"]["active"])
        expected = [*before["forwards"],
                    {"listen": "0.0.0.0:51820", "target": "127.0.0.1:51820", "protocol": "udp"},
                    {"listen": "0.0.0.0:21194", "target": "127.0.0.1:1194", "protocol": "udp"}]
        self.assertEqual(self.manager.full_config(name)["forwards"], expected)
        self.vpn.ingress(data)
        self.assertEqual(self.manager.full_config(name)["forwards"], expected)
        self.vpn.disconnect()
        self.assertEqual(self.manager.full_config(name)["forwards"], before["forwards"])

    def test_client_profiles_are_importable_and_keys_are_private(self):
        basic = {"label": "Console", "address": "vpn.example.org", "routes": "1.0.0.1"}
        wg = self.vpn.issue_client({**basic, "protocol": "wireguard", "port": "51120"})
        self.assertIn("Endpoint = vpn.example.org:51120", wg["config"])
        self.assertIn("AllowedIPs = 1.0.0.1/32, 10.77.42.1/32, 1.1.1.1/32", wg["config"])
        key_value = wg["config"].split("PrivateKey = ", 1)[1].splitlines()[0]
        self.assertEqual(len(base64.b64decode(key_value)), 32)
        ovpn = self.vpn.issue_client({**basic, "protocol": "openvpn", "routes": ""})
        self.assertIn("redirect-gateway def1", ovpn["config"])
        self.assertIn("<tls-crypt>", ovpn["config"])
        self.assertIn("remote-cert-tls server", ovpn["config"])
        rows = self.vpn.view()["clients"]
        self.assertEqual(len(rows), 2)
        self.assertNotIn(key_value, str(self.vpn.view()))
        self.vpn.revoke_client(rows[0]["id"])
        self.vpn.stop_gateway()
        self.assertEqual(len(self.vpn.view()["clients"]), 1)
        self.assertEqual(self.vpn.services(), {"wireguard": False, "openvpn": False})
        self.vpn.gateway(self.gateway)
        self.assertEqual(len(self.vpn.view()["clients"]), 1)

    def test_game_catalog_and_explicit_routes(self):
        from dns_catalog import GAME_ROWS, GAME_TITLES, SERVICES, catalog, game_catalog

        library = game_catalog()
        self.assertEqual(len(GAME_TITLES), sum(len(rows) for rows in GAME_ROWS.values()))
        self.assertEqual(len(library["titles"]), len(GAME_TITLES))
        self.assertTrue(all(set(title["bundles"]) <= set(SERVICES) for title in library["titles"]))
        steam = next(item for item in catalog() if item["id"] == "steam")
        self.assertTrue(any("کانتر" in alias for alias in steam["aliases"]))
        args = {"address": "vpn.example.org", "game": "cs2"}
        result = self.vpn.issue_client({**args, "protocol": "wireguard", "routing": "auto"})
        self.assertIn("AllowedIPs = 0.0.0.0/0", result["config"])
        self.assertEqual(self.vpn.view()["clients"][0]["game"], "Counter-Strike 2")
        result = self.vpn.issue_client({**args, "protocol": "openvpn", "routing": "split", "routes": "1.0.0.1"})
        self.assertIn("route 1.0.0.1 255.255.255.255", result["config"])
        self.assertNotIn("redirect-gateway", result["config"])
        for bad in ({"game": "missing"}, {"routing": "split"}, {"routing": "split", "routes": "0.0.0.0/0"},
                    {"routing": "auto", "routes": "1.0.0.1"}):
            with self.assertRaises(relay.p.Problem):
                self.vpn.issue_client({**args, "protocol": "wireguard", **bad})

    def test_valve_routes_are_relay_only_and_public(self):
        routes = vpn.valve_relay_routes({"success": True, "pops": {
            "test": {"relays": [{"ipv4": "155.133.248.36"}, {"ipv4": "155.133.248.37"}]},
            "ipv6": {"relays": [{"ipv6": "::1"}]},
        }})
        self.assertEqual(routes, ["155.133.248.36/31"])
        with self.assertRaises(relay.p.Problem):
            vpn.valve_relay_routes({"success": True, "pops": {"test": {"relays": [{"ipv4": "192.168.1.1"}]}}})
        args = {"address": "vpn.example.org", "game": "cs2", "protocol": "wireguard", "routing": "sdr"}
        result = self.vpn.issue_client(args)
        self.assertIn("AllowedIPs = 155.133.248.36/32", result["config"])
        self.assertNotIn("0.0.0.0/0", result["config"])
        with self.assertRaises(relay.p.Problem):
            self.vpn.issue_client({**args, "game": "efootball"})

    def test_kcp_stability_profile_preserves_other_settings(self):
        manager = self.manager
        name = "tehran-edge"
        initial = manager.parse_configuration(manager.full_config(name)["yaml"])
        report = manager.stability_profile(name)
        self.assertEqual(report["profile"]["mtu"], min(initial["transport"]["kcp"]["mtu"], 1280))
        manager.stability_profile(name, report)
        changed = manager.parse_configuration(manager.full_config(name)["yaml"])
        initial["transport"]["kcp"].update(report["profile"])
        self.assertEqual(changed, initial)
        with self.assertRaises(relay.p.Problem):
            manager.stability_profile(name, report)
