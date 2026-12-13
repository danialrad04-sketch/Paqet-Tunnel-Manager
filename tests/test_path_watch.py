import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from path_watch import PathWatch, assess, summarize, add_point, WINDOW
from panel_common import Problem


class WatchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "watch.json"
        self.row = dict(
            name="edge", role="client", tunable=True, state="active", enabled=True
        )
        self.m = Mock(demo=False)
        self.m.inventory.return_value = [self.row]
        self.m.full_config.return_value = {"revision": "a"}
        self.m.probe_core.return_value = dict(
            missed=0, median=60, jitter=6, samples=["super-secret"]
        )
        self.watch = PathWatch(self.file, self.m, threading.Lock())
        self.watch.change("edge", {"action": "enable"})
        self.watch.change("edge", {"action": "recovery", "enabled": True})
        self.rec = self.watch.records["edge"]
        self.watch.diagnostics = Mock()

    def tick(self, state="active", count=1):
        self.row["state"] = state
        for _ in range(count):
            self.watch.tick("edge", self.rec)

    def test_one_recovery_and_persistent_cooldown(self):
        self.tick()
        self.tick("failed", 2)
        self.m.action.assert_not_called()
        self.tick("failed", 4)
        self.m.action.assert_called_once_with("edge", "start")
        self.tick()
        self.assertIn("end", self.rec["events"][0])
        self.watch = PathWatch(self.file, self.m, threading.Lock())
        self.rec = self.watch.records["edge"]
        self.tick()
        self.tick("failed", 4)
        self.m.action.assert_called_once()
        data = json.dumps(self.watch.report("edge"))
        self.assertNotIn("super-secret", data)
        self.assertNotIn("edge", data)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_intentional_stop_missing_probe_and_packet_loss_never_restart(self):
        self.tick()
        self.tick("inactive")
        self.tick("failed", 4)
        self.tick()
        self.m.probe_core.return_value = dict(missed=5, median=None, jitter=None)
        self.tick(count=4)
        self.assertEqual(self.watch.view()["edge"]["state"], "down")
        self.m.probe_core.side_effect = Problem("missing")
        self.tick()
        self.assertEqual(self.watch.view()["edge"]["state"], "unknown")
        self.tick("failed", 4)
        self.m.action.assert_not_called()

    def test_disabled_unit_and_deleted_watch(self):
        self.tick()
        self.row["enabled"] = False
        self.tick("failed", 3)
        self.watch.change("edge", {"action": "disable"})
        self.row["enabled"] = True
        self.tick("failed")
        self.m.action.assert_not_called()
        self.assertEqual(self.watch.view(), {})
        with self.assertRaises(Problem):
            self.watch.report("edge")

    def test_changed_configuration_requires_new_success_before_recovery(self):
        self.tick()
        self.m.full_config.return_value = {"revision": "new"}
        self.tick("failed", 3)
        self.m.action.assert_not_called()

    def test_alert_needs_two_observations_in_each_direction(self):
        for state, expected in [
            ("down", None),
            ("down", "down"),
            ("unknown", "down"),
            ("ok", "down"),
            ("ok", "ok"),
        ]:
            add_point(self.rec, dict(at=1000, state=state))
            self.assertEqual(summarize(self.rec, 1000)["alert"], expected)

    def test_timeline_bounds_stale_state_and_gap(self):
        for i in range(WINDOW + 5):
            add_point(self.rec, dict(at=1000 + i * 60, state="down"))
        self.assertEqual(len(self.rec["history"]), WINDOW)
        self.assertEqual(summarize(self.rec, 100000)["state"], "stale")
        add_point(self.rec, dict(at=100000, state="ok"))
        self.assertTrue(self.rec["events"][-1]["interrupted"])
        self.assertNotIn("end", self.rec["events"][-1])
        self.assertEqual(assess(dict(missed=1, median=130, jitter=10))["score"], 75)

    def test_invalid_watch_does_not_arm_recovery(self):
        self.file.write_text("invalid")
        self.assertEqual(PathWatch(self.file, self.m, threading.Lock()).view(), {})
        with self.assertRaises(Problem):
            self.watch.change("other", {"action": "enable"})
        with patch("path_watch.atomic", side_effect=OSError):
            with self.assertRaises(OSError):
                self.watch.change("edge", {"action": "disable"})
        self.assertIn("edge", self.watch.view())
