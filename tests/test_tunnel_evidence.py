"""Regression checks for bounded capture and privacy-safe journal reports."""

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from tunnel_evidence import Capture, journal_events


class TunnelEvidenceTest(unittest.TestCase):
    def test_capture_survives_view_and_has_only_telemetry(self):
        capture = Capture(lambda *_: {"utc": 123, "unit": {"NRestarts": 7}})
        capture.begin("safe-name", "eth0")
        until = time.monotonic() + 2
        while not capture.view("safe-name")["samples"] and time.monotonic() < until:
            time.sleep(0.01)
        again = capture.begin("safe-name", "different-interface")
        self.assertEqual(again["samples"], [{"utc": 123, "unit": {"NRestarts": 7}}])
        self.assertNotIn("eth0", json.dumps(again))
        capture.view("safe-name", stop=True)
        while capture.view("safe-name")["active"] and time.monotonic() < until:
            time.sleep(0.01)
        self.assertFalse(capture.view("safe-name")["active"])

    def test_journal_never_returns_raw_messages_or_credentials(self):
        private = "secret-token-12345"
        entries = [
            {
                "__REALTIME_TIMESTAMP": "12000001",
                "MESSAGE": f"write: message too long at 8.8.8.8 {private}",
            },
            {"__REALTIME_TIMESTAMP": "12000002", "MESSAGE": "write: message too long"},
            {"__REALTIME_TIMESTAMP": "14000000", "MESSAGE": "scheduled restart job"},
        ]
        output = "\n".join(map(json.dumps, entries)) + "\nmalformed"
        with patch(
            "tunnel_evidence.p.run",
            return_value=subprocess.CompletedProcess([], 0, output, ""),
        ) as run:
            report = journal_events("safe-name", 10)
        self.assertIn("--since=@10", run.call_args.args)
        self.assertEqual(
            report,
            [
                {"utc": 12, "category": "mtu", "count": 2},
                {"utc": 14, "category": "restart", "count": 1},
            ],
        )
        self.assertNotIn(private, json.dumps(report))

    def test_only_events_inside_completed_capture_are_returned(self):
        rows = [json.dumps({"__REALTIME_TIMESTAMP": str(t * 1000000), "MESSAGE": "timeout"})
                for t in (9, 10, 11, 12)]
        with patch("tunnel_evidence.p.run", return_value=subprocess.CompletedProcess([], 0, "\n".join(rows), "")) as run:
            report = journal_events("safe-name", 10, until=11)
        self.assertIn("--until=@12", run.call_args.args)
        self.assertEqual([row["utc"] for row in report], [10, 11])

    def test_marker_window_handles_counter_reset_and_missing_samples(self):
        from tunnel_evidence import analyze_capture

        def row(utc, drops, pid):
            return {"utc": utc, "interface": {"rx_dropped": drops}, "unit": {"MainPID": pid}}

        report = analyze_capture({
            "samples": [row(100, 4, 1), row(105, 7, 2), row(110, 0, 2), row(200, 400, 2)],
            "markers": [105],
        }, [{"utc": t, "category": "timeout", "count": 1} for t in (90, 120, 121)])
        self.assertEqual(report["counter_resets"], 1)
        self.assertEqual(report["gaps"], 1)
        self.assertEqual(report["observations"], [
            {"from": 100, "until": 105, "rx_dropped": 3, "process_changed": True}
        ])
        self.assertEqual(report["windows"], [
            {"utc": 105, "events": {"timeout": 2}, "samples": 3, "observations": [0]}
        ])

    def test_markers_are_bounded_and_not_mutable_via_snapshot(self):
        from panel_common import Problem

        capture = Capture(lambda *_: {"utc": 123})
        with self.assertRaises(Problem):
            capture.mark("safe-name")
        capture.begin("safe-name", "eth0")
        try:
            with patch("tunnel_evidence.time.time", return_value=100) as clock:
                capture.mark("safe-name")["markers"].clear()
                self.assertEqual(capture.mark("safe-name")["markers"], [100])
                for i in range(1, 30):
                    clock.return_value = 100 + i
                    capture.mark("safe-name")
                clock.return_value = 130
                with self.assertRaises(Problem):
                    capture.mark("safe-name")
        finally:
            capture.view("safe-name", stop=True)
        with self.assertRaises(Problem):
            capture.mark("safe-name")
