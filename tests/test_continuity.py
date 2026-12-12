"""Public contract for the panel's isolated Resume instances."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import continuity as rs
from panel import Manager


class ResumePanel(unittest.TestCase):
    def setUp(self):
        self.manager = Manager(True)
        self.exit = {"action": "create", "role": "exit", "mode": "tcp", "name": "shop",
                     "listen": 19443, "target": 8080}

    def pair(self):
        code = rs.operate(self.manager, self.exit)["code"]
        return {"action": "create", "role": "entry", "mode": "tcp", "name": "shop-ir",
                "listen": 18080, "primary": "tehran-edge", "confirm": True, "code": code}

    def test_pair_redacts_credentials_and_reloads_limits(self):
        entry = self.pair()
        rs.operate(self.manager, entry)
        rs.operate(self.manager, {"action": "policy", "name": "shop-ir", "Sessions": 8, "Drain": True})
        items = rs.operate(self.manager)["items"]
        self.assertEqual(items[1]["policy"]["Sessions"], 8)
        self.assertTrue(items[1]["policy"]["Drain"])
        self.assertEqual(items[1]["Paths"][0]["Tunnel"], "tehran-edge")
        for key in ("Seed", "Token", "Root", "Key", "PQR2."):
            self.assertNotIn(key, json.dumps(items))

    def test_reject_expired_and_mismatched_invite(self):
        entry = self.pair()
        with patch.object(rs.time, "time", return_value=time.time() + 901):
            with self.assertRaises(rs.Problem):
                rs.operate(self.manager, entry)
        with self.assertRaises(rs.Problem):
            rs.operate(self.manager, dict(entry, mode="udp"))

    def test_rollback_on_duplicate_carrier(self):
        entry = self.pair()
        original = self.manager.full_config("tehran-edge")["yaml"]
        with self.assertRaises(rs.Problem):
            rs.operate(self.manager, dict(entry, backup=entry["primary"]))
        self.assertEqual(original, self.manager.full_config("tehran-edge")["yaml"])

    def test_validate_before_mutation(self):
        for invalid in ({"target": 8765}, {"name": "../x"}, {"Memory": 7}, {"Sessions": True},
                        {"Warm": "false"}, {"TTL": 2001}, {"Rate": -1}):
            with self.assertRaises(rs.Problem):
                rs.operate(self.manager, {**self.exit, **invalid})
        self.assertEqual(rs.operate(self.manager)["items"], [])

    def test_status_ignores_stale_data_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "old").write_text('{"time":0}')
            (d / "status.json").symlink_to("old")
            with self.assertRaises(OSError):
                rs.live_status(d)
            (d / "status.json").unlink()
            (d / "old").rename(d / "status.json")
            self.assertIsNone(rs.live_status(d))
