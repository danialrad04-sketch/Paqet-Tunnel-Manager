"""Exercise managed Xray provisioning and Paqet pairing without modifying systemd."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from panel import Manager, Problem
from xray_service import MODES, UNIT, XrayService


class ManagedXrayTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        self.manager = Manager(demo=True)
        self.manager.create({"name": "xray-server", "role": "server", "port": 21234, "key": "fixture-key"})
        self.manager.create({"name": "xray-client", "role": "client", "port": 21234, "remote": "203.0.113.14",
                             "key": "fixture-key", "forwards": [{"listen": 14443, "target": 15443, "protocol": "tcp"}]})
        self.service = XrayService(self.path, self.manager)
        self.outside = {"action": "start", "mode": "outside", "address": "203.0.113.14", "tunnel": "xray-server"}
        self.entry = {"action": "connect", "address": "iran.example.test", "tunnel": "xray-client"}

    def pair(self):
        info = self.service.operation(self.outside)
        self.assertEqual(info["job"]["state"], "ready")
        self.assertTrue(info["receiver"]["active"])
        return self.service.exports("receiver")["pair"]

    def test_links_use_entry_address_but_forwards_target_outside_loopback(self):
        pair = self.pair()
        self.assertNotIn("decryption", json.dumps(pair))
        self.assertEqual(pair["ports"], [25565, 24443])
        original = self.manager.full_config("xray-client")["forwards"]
        report = self.service.operation({**self.entry, "pair": pair, "xor_port": 34443})
        self.assertTrue(report["entry"]["active"])
        links = [urlsplit(link) for link in self.service.exports("entry")["links"]]
        self.assertEqual({link.hostname for link in links}, {"iran.example.test"})
        self.assertEqual([link.port for link in links], [25565, 34443])
        self.assertEqual(self.manager.full_config("xray-client")["forwards"], [*original,
            {"listen": "0.0.0.0:25565", "target": "127.0.0.1:25565", "protocol": "tcp"},
            {"listen": "0.0.0.0:34443", "target": "127.0.0.1:24443", "protocol": "tcp"}])
        self.service.operation({"action": "disconnect"})
        self.assertEqual(self.manager.full_config("xray-client")["forwards"], original)

    def test_wrong_tunnel_and_failed_state_write_preserve_paqet_configuration(self):
        pair = self.pair()
        original = self.manager.full_config("xray-client")["forwards"]
        with self.assertRaisesRegex(Problem, "یکی نیست"):
            self.service.operation({**self.entry, "pair": {**pair, "outside": "203.0.113.18"}})
        with patch.object(self.service, "save", side_effect=OSError("test")), self.assertRaises(OSError):
            self.service.operation({**self.entry, "pair": pair})
        self.assertEqual(self.manager.full_config("xray-client")["forwards"], original)
        self.assertFalse(self.service.view()["entry"]["active"])

    def test_direct_receiver_is_public_and_restarts_without_rotating_keys(self):
        request = {"action": "start", "mode": "direct", "address": "edge.example.test"}
        self.service.operation(request)
        bundle = self.service.exports("receiver")
        self.assertTrue(all(config["listen"] == "0.0.0.0" for config in bundle["receiver"]["inbounds"]))
        self.assertEqual([config["tag"] for config in bundle["receiver"]["inbounds"]], list(MODES))
        self.service.operation({"action": "stop"})
        self.assertFalse(self.service.view()["receiver"]["active"])
        self.service.operation(request)
        self.assertEqual(self.service.exports("receiver"), bundle)
        with self.assertRaisesRegex(Problem, "کلید|لینک"):
            self.service.operation({**request, "address": "new.example.test"})

    def test_failed_receiver_start_restores_disk_configuration_and_enablement(self):
        self.service.demo = False
        self.service.directory.mkdir()
        self.service.config.write_text('{"previous": true}')
        record = {"ports": [25565, 24443], "bundle": {"receiver": {"inbounds": []}}}
        with (patch("xray_service.install_xray"), patch("xray_service.verify_xray"),
              patch.object(self.service, "running", return_value=True),
              patch.object(self.service, "wait_for_ports", side_effect=Problem("ports not ready")),
              patch("xray_service.p.systemctl") as systemctl, self.assertRaises(Problem)):
            systemctl.return_value.returncode = 0
            self.service.apply_receiver(record)
        self.assertEqual(self.service.config.read_text(), '{"previous": true}')
        self.assertEqual([call.args for call in systemctl.call_args_list], [
            ("is-enabled", "--quiet", UNIT), ("restart", UNIT), ("stop", UNIT), ("start", UNIT)])
        self.assertEqual(self.service.state["receiver"], {})
