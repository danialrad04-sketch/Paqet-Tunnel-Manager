"""Verify game VPN profile generation, Paqet pairing and peer lifecycle."""
import base64
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import game_vpn as vpn
import panel
from panel_common import Problem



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
            with self.assertRaisesRegex(Problem, "مطابقت"):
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
            with self.assertRaises(Problem):
                self.vpn.issue_client({**args, "protocol": "wireguard", **bad})

    def test_valve_routes_are_relay_only_and_public(self):
        routes = vpn.valve_relay_routes({"success": True, "pops": {
            "test": {"relays": [{"ipv4": "155.133.248.36"}, {"ipv4": "155.133.248.37"}]},
            "ipv6": {"relays": [{"ipv6": "::1"}]},
        }})
        self.assertEqual(routes, ["155.133.248.36/31"])
        with self.assertRaises(Problem):
            vpn.valve_relay_routes({"success": True, "pops": {"test": {"relays": [{"ipv4": "192.168.1.1"}]}}})
        args = {"address": "vpn.example.org", "game": "cs2", "protocol": "wireguard", "routing": "sdr"}
        result = self.vpn.issue_client(args)
        self.assertIn("AllowedIPs = 155.133.248.36/32", result["config"])
        self.assertNotIn("0.0.0.0/0", result["config"])
        with self.assertRaises(Problem):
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
        with self.assertRaises(Problem):
            manager.stability_profile(name, report)


class GameVPNRollbackTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.manager = panel.Manager(True)
        self.vpn = vpn.GameVPN(Path(directory.name), self.manager)
        self.vpn.demo = False
        self.vpn.check_resources = Mock()
        self.vpn.handshakes = Mock(return_value=({}, set()))
        self.units = {
            kind: {"active": False, "enabled": "disabled"} for kind in vpn.PORTS
        }
        self.calls = []
        self.failure = None
        systemctl = patch.object(vpn.p, "systemctl", side_effect=self.systemctl)
        systemctl.start()
        self.addCleanup(systemctl.stop)
        self.gateway = {"tunnel": "frankfurt-core", "address": "8.8.8.8"}

    def systemctl(self, action, *arguments, required=True):
        kind = arguments[-1].removeprefix("paqet-game-").removesuffix(".service")
        self.calls.append((kind, action))
        state = self.units[kind]
        if (kind, action) == self.failure:
            raise OSError("systemd call failed")
        if action == "is-active":
            status = "active" if state["active"] else "inactive"
            return Mock(stdout=status + "\n", returncode=0 if state["active"] else 3)
        if action == "is-enabled":
            return Mock(stdout=state["enabled"] + "\n", returncode=0 if "enabled" in state["enabled"] else 1)
        if action == "enable":
            state["enabled"] = "enabled-runtime" if "--runtime" in arguments else "enabled"
        elif action == "disable":
            state["enabled"] = "disabled"
        elif action in ("start", "restart"):
            state["active"] = True
        elif action == "stop":
            state["active"] = False
        else:
            raise AssertionError(f"Unexpected systemctl action {action}")
        return Mock(stdout="", returncode=0)

    def test_corrupt_state_keeps_its_file_and_does_not_prevent_panel_startup(self):
        self.vpn.directory.mkdir()
        contents = b"{broken JSON"
        self.vpn.path.write_bytes(contents)
        with patch.object(self.manager, "demo", False), self.assertLogs("game_vpn"):
            degraded = vpn.GameVPN(self.vpn.directory.parent, self.manager)
        with self.assertRaisesRegex(Problem, "وضعیت ذخیره‌شده"):
            degraded.view()
        with self.assertRaisesRegex(Problem, "وضعیت ذخیره‌شده"):
            degraded.issue_client({"protocol": "wireguard", "label": "Console", "address": "vpn.example.org"})
        self.assertEqual(self.vpn.path.read_bytes(), contents)
        self.assertEqual(self.calls, [])

    def test_second_protocol_failure_rolls_back_first_start_and_new_files(self):
        self.failure = ("openvpn", "start")
        with self.assertRaisesRegex(OSError, "systemd call failed"):
            self.vpn.gateway({**self.gateway, "protocols": ["wireguard", "openvpn"]})
        self.assertEqual(self.vpn.state["gateway"], {})
        self.assertFalse(self.vpn.path.exists())
        self.assertFalse((self.vpn.directory / "paqetwg.conf").exists())
        self.assertFalse((self.vpn.directory / "server.key").exists())
        self.assertTrue(all(not state["active"] and state["enabled"] == "disabled" for state in self.units.values()))

    def test_failed_gateway_state_write_restores_previous_unit_enablement(self):
        self.vpn.gateway({**self.gateway, "protocols": ["wireguard"]})
        self.units["wireguard"]["enabled"] = "enabled-runtime"
        previous = self.vpn.path.read_bytes()
        wireguard_file = (self.vpn.directory / "paqetwg.conf").read_bytes()
        with patch.object(self.vpn, "commit", side_effect=OSError("state write failed")):
            with self.assertRaisesRegex(OSError, "state write failed"):
                self.vpn.gateway({**self.gateway, "protocols": ["openvpn"]})
        self.assertEqual(self.vpn.path.read_bytes(), previous)
        self.assertEqual((self.vpn.directory / "paqetwg.conf").read_bytes(), wireguard_file)
        self.assertEqual(self.units["wireguard"], {"active": True, "enabled": "enabled-runtime"})
        self.assertEqual(self.units["openvpn"], {"active": False, "enabled": "disabled"})
        self.assertFalse((self.vpn.directory / "openvpn.conf").exists())

    def test_wireguard_peer_issue_rolls_back_runtime_and_config(self):
        self.vpn.gateway({**self.gateway, "protocols": ["wireguard"]})
        configuration = self.vpn.directory / "paqetwg.conf"
        previous = configuration.read_bytes()
        calls = []

        def update(public, *, slot):
            calls.append((public, slot, public in configuration.read_text()))

        with (
            patch.object(self.vpn, "commit", side_effect=OSError("state write failed")),
            patch.object(self.vpn, "update_wireguard_peer", side_effect=update),
        ):
            with self.assertRaisesRegex(OSError, "state write failed"):
                self.vpn.issue_client({"protocol": "wireguard", "label": "Console", "address": "vpn.example.org"})
        self.assertEqual(configuration.read_bytes(), previous)
        self.assertEqual(self.vpn.state["clients"], {})
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls, [(calls[0][0], 10, True), (calls[0][0], None, False)])

    def test_openvpn_revoke_restores_its_file_and_leaves_manual_entries(self):
        self.vpn.gateway({**self.gateway, "protocols": ["openvpn"]})
        openvpn = self.vpn.directory / "openvpn.conf"
        local_config = openvpn.read_bytes() + b"\n# local administrator tuning\n"
        openvpn.write_bytes(local_config)
        client = self.vpn.issue_client({"protocol": "openvpn", "label": "Console", "address": "vpn.example.org"})
        identifier = client["name"].removesuffix(".ovpn")
        ccd = self.vpn.directory / "ccd"
        profile = ccd / identifier
        previous = profile.read_bytes()
        manual = ccd / "local-admin"
        manual.write_text("manual profile\n")
        with patch.object(self.vpn, "commit", side_effect=OSError("state write failed")):
            with self.assertRaisesRegex(OSError, "state write failed"):
                self.vpn.revoke_client(identifier)
        self.assertEqual(profile.read_bytes(), previous)
        self.assertEqual(openvpn.read_bytes(), local_config)
        self.assertIn(identifier, self.vpn.state["clients"])
        self.assertEqual(manual.read_text(), "manual profile\n")
        self.assertEqual(self.calls.count(("openvpn", "restart")), 2)

    def test_ingress_rollback_does_not_replace_a_concurrent_tunnel_edit(self):
        self.vpn.demo = True
        self.vpn.gateway({**self.gateway, "protocols": ["wireguard"]})
        name = "tehran-edge"

        def fail_commit(_state):
            current = self.manager.full_config(name)
            content = self.manager.parse_configuration(current["yaml"])
            content.setdefault("log", {})["level"] = "info"
            self.manager.replace_config(name, {
                "yaml": yaml.safe_dump(content, sort_keys=False),
                "revision": current["revision"],
            })
            raise OSError("state write failed")

        with (
            patch.object(self.vpn, "commit", side_effect=fail_commit),
            self.assertLogs("game_vpn"),
            self.assertRaisesRegex(Problem, "بازگشت فورواردهای تونل"),
        ):
            self.vpn.ingress({"tunnel": name, "address": "vpn.example.org", "profile": self.vpn.gateway_file()})
        updated = self.manager.parse_configuration(self.manager.full_config(name)["yaml"])
        self.assertEqual(updated["log"]["level"], "info")
        self.assertEqual(self.vpn.state["ingress"], {})
