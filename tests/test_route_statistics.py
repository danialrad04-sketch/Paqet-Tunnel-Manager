import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from check_history import route_statistics


class RouteStatisticsTests(unittest.TestCase):
    def test_interruption_and_recovery(self):
        rows = [dict(started=60*i, ok=ms is not None, ms=ms)
                for i, ms in enumerate([20, None, 10, None, None])]
        result = route_statistics(rows, 60, 245)
        self.assertEqual(result["median_ms"], 15)
        self.assertEqual(result["p95_ms"], 20)
        self.assertEqual(result["success_pct"], 40)
        self.assertEqual(result["failures"], 2)
        self.assertEqual(result["downtime_s"], 120)
        self.assertTrue(result["flapping"])
        self.assertFalse(result["stale"])

    def test_no_inferred_downtime_or_streak_over_blind_gap(self):
        rows = [dict(started=t, ok=False, ms=None) for t in (1, 2000)]
        result = route_statistics(rows, 60, 3000)
        self.assertTrue(result["stale"])
        self.assertEqual(result["downtime_s"], 0)
        self.assertEqual(result["failures"], 1)
        self.assertIsNone(result["median_ms"])
