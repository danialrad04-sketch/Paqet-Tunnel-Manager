import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import quick_tunnel as q


class QuickTunnel(unittest.TestCase):
    @patch.object(q, "install")
    @patch.object(q, "origin_ready", return_value=False)
    def test_closed_origin(self, ready, install):
        with self.assertRaises(q.Problem):
            q.operate("start")
        install.assert_not_called()

    @patch.object(q, "SERVICE")
    @patch.object(q, "origin_ready", return_value=True)
    @patch.object(q, "run")
    def test_current_process_only(self, run, ready, service):
        invocation = "a" * 32
        run.side_effect = ["ActiveState=active\nInvocationID=" + invocation,
                           "| https://fresh-url.trycloudflare.com   |",
                           "ActiveState=inactive\nInvocationID=" + invocation]
        self.assertEqual(q.status()["host"], "fresh-url.trycloudflare.com")
        self.assertIn("_SYSTEMD_INVOCATION_ID=" + invocation, run.call_args.args)
        self.assertEqual(q.status()["host"], "")
        self.assertEqual(run.call_count, 3)

    def test_fixed_actions(self):
        with self.assertRaises(q.Problem):
            q.operate("restart ssh")
