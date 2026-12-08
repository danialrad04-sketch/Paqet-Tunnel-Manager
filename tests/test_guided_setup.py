import json
import unittest
from unittest.mock import patch

from panel import Manager, Problem



class GuidedSetupTest(unittest.TestCase):
    def setUp(self):
        self.manager = Manager(True)
        self.server = {"guided": True, "role": "server", "key": "local-test-key"}
        self.client = {"guided": True, "role": "client", "remote": "203.0.113.22", "port": 6589,
                       "service_port": 14105, "key": "local-test-key"}

    def test_automatic_port_and_stale_confirmation(self):
        preview = self.manager.create(self.server, preview=True)
        self.assertEqual(preview["endpoint"], ":6589")
        self.assertNotIn(self.server["key"], json.dumps(preview))
        self.assertNotIn(preview["name"], self.manager.samples)

        with patch.object(self.manager.operations, "listeners", return_value={"tcp": {6589: {"127.0.0.1"}}, "udp": {}}):
            with self.assertRaisesRegex(Problem, "پیش‌نمایش تغییر کرده"):
                self.manager.create({**self.server, "confirmed": preview})
            preview = self.manager.create(self.server, preview=True)
            self.assertEqual(preview["endpoint"], ":6590")
            result = self.manager.create({**self.server, "confirmed": preview})
        self.assertEqual(result["name"], preview["name"])

    def test_service_port_and_pairing_file(self):
        report = self.manager.create(self.client, preview=True)
        self.assertEqual(report["forward"], [{"listen": "0.0.0.0:14105", "target": "127.0.0.1:14105", "protocol": "tcp"}])
        with patch.object(self.manager.operations, "listeners", return_value={"tcp": {14105: {"127.0.0.1"}}, "udp": {}}):
            with self.assertRaisesRegex(Problem, "در حال استفاده"):
                self.manager.create(self.client, preview=True)

        report = self.manager.create(self.server, preview=True)
        name = self.manager.create({**self.server, "confirmed": report})["name"]
        operations = self.manager.operations
        profile = operations.peer_profile(name, "127.0.0.1:8765")
        self.assertNotIn("address", profile)
        self.assertEqual(profile["transport"]["kcp"]["key"], self.server["key"])
        self.assertEqual(operations.peer_profile(name, "8.8.8.8:8765")["address"], "8.8.8.8")

    def test_guided_mtu_uses_local_link_and_respects_manual_override(self):
        with patch.object(self.manager.operations, "link_mtu", return_value=1300):
            auto = self.manager.create(self.server, preview=True)
            manual = self.manager.create({**self.server, "auto_mtu": False}, preview=True)
        self.assertEqual(auto["kcp"]["mtu"], 1240)
        self.assertEqual(auto["kcp"]["link_limit"], 1240)
        self.assertEqual(manual["kcp"]["mtu"], 1350)

    def test_all_modes_and_inherited_manual_parameters(self):
        for mode in ("normal", "fast", "fast2", "fast3", "manual"):
            with self.subTest(mode=mode):
                report = self.manager.create({**self.server, "mode": mode}, preview=True)
                self.assertEqual(report["kcp"]["mode"], mode)
                self.assertEqual(report["kcp"]["conn"], 1)
        settings = {**self.server, "mode": "manual", "mtu": 1240, "conn": 2, "interval": 25,
                    "dshard": 10, "pshard": 2, "smuxkalive": 3, "smuxktimeout": 12}
        report = self.manager.create(settings, preview=True)
        name = self.manager.create({**settings, "confirmed": report})["name"]
        peer = self.manager.operations.peer_profile(name, "8.8.8.8:8765")["transport"]
        paired = self.manager.create({**self.client, "transport": peer}, preview=True)["kcp"]
        self.assertEqual((paired["mode"], paired["mtu"], paired["conn"]), ("manual", 1240, 2))
        self.assertEqual((paired["fec"], paired["timeout"]), ([10, 2], 12))
        self.assertEqual(paired["options"]["interval"], 25)
        self.assertEqual(paired["options"]["nocongestion"], 0)

    def test_invalid_fec_and_smux_are_rejected_before_save(self):
        report = self.manager.create(self.server, preview=True)
        name = self.manager.create({**self.server, "confirmed": report})["name"]
        before = self.manager.full_config(name)
        for changes in ({"dshard": 10}, {"dshard": 255, "pshard": 2},
                        {"smuxkalive": 10, "smuxktimeout": 5}, {"smuxbuf": 8192, "streambuf": 16384}):
            with self.subTest(changes=changes):
                with self.assertRaises(Problem):
                    self.manager.create({**self.client, **changes}, preview=True)
                with self.assertRaises(Problem):
                    self.manager.tune(name, {"mode": "fast", "mtu": 1350, "conn": 1, **changes})
        self.assertEqual(before, self.manager.full_config(name))

    def test_stability_preview_honors_path_ceiling_and_revision(self):
        report = self.manager.create(self.client, preview=True)
        name = self.manager.create({**self.client, "confirmed": report})["name"]
        before = self.manager.full_config(name)
        route = {"route": {"matches": True}, "interface_mtu": 1450, "suggested_mtu": 1220}
        with patch.object(self.manager.operations, "preflight", return_value=route):
            for preset, mode in (("low-overhead", "normal"), ("balanced", "fast"),
                                 ("resilient", "fast2"), ("low-latency", "fast3")):
                preview = self.manager.stability_profile(name, {"action": "preview", "preset": preset})
                self.assertEqual(preview["profile"]["mtu"], 1220)
                self.assertEqual(preview["profile"]["mode"], mode)
            self.assertEqual(before, self.manager.full_config(name))
            self.manager.stability_profile(name, preview)
            result = self.manager.parse_configuration(self.manager.full_config(name)["yaml"])
            self.assertEqual(result["transport"]["kcp"]["mode"], "fast3")
            with self.assertRaisesRegex(Problem, "پیش‌نمایش"):
                self.manager.stability_profile(name, preview)
