import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from panel import Manager
from scheduled_backup import ScheduledBackup, unlock
from panel_common import Problem


class BackupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manager = Manager(True)
        self.backup = ScheduledBackup(self.root, self.manager, threading.Lock())
        self.name = "tehran-edge"
        self.password = "recovery-phrase-for-unit-test"
        self.backup.command(
            dict(action="enable", name=self.name, password=self.password, hours="6")
        )

    def test_roundtrip_and_tamper(self):
        [file] = self.backup.snapshots(self.name)
        bundle = self.backup.command(dict(action="download", file=file, name=self.name))
        self.assertEqual(
            self.manager.full_config(self.name)["yaml"], unlock(bundle, self.password)
        )
        with self.assertRaises(Problem):
            unlock(bundle, self.password + "x")
        with self.assertRaises(Problem):
            unlock({**bundle, "data": "ABCD" + bundle["data"][4:]}, self.password)
        for file in self.root.rglob("*.json"):
            self.assertNotIn(self.password, file.read_text())
            self.assertNotIn("example-demo-key", file.read_text())
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(Problem):
            self.backup.command(
                dict(action="download", file="../schedules.json", name=self.name)
            )

    def test_retention_and_pause_after_restart(self):
        restored = ScheduledBackup(self.root, self.manager, threading.Lock())
        self.assertEqual(restored.view()["rows"][self.name]["hours"], 6)
        for i in range(10):
            with patch("scheduled_backup.time.time", return_value=2000000000 + i):
                restored.command(dict(action="now", name=self.name))
        self.assertEqual(len(restored.snapshots(self.name)), 7)
        self.assertEqual(restored.view()["rows"][self.name]["due"], 2000000009 + 21600)
        restored.command(dict(action="disable", name=self.name))
        self.assertEqual(len(restored.snapshots(self.name)), 7)
        self.assertEqual(json.loads((self.root / "schedules.json").read_text()), {})
