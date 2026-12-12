"""Small persistent timeline for service checks. Never records credentials."""

import json
import math
import re
import time
from statistics import median
from pathlib import Path

from panel_common import atomic

CAPACITY = 96
MAX_FILE = 384 * 1024
KINDS = {"pasarguard", "ingress", "dns", "peer_link"}
SCOPES = {"local", "peer"}
SOURCES = {"manual", "scheduled", "peer"}
TARGET = re.compile(
    r"(?:(?:https?|tcp|tls|dns)://[a-zA-Z0-9.:-]+/?|127\.0\.0\.1:[0-9]{1,5})"
)


def compact(run):
    records = []
    peer = run.get("peer") or {}
    for scope, tests in (
        ("local", run.get("local") or []),
        ("peer", peer.get("tests") or []),
    ):
        for test in tests[:3]:
            if isinstance(test, dict):
                records.append(
                    {
                        "scope": scope,
                        "kind": test.get("kind"),
                        "target": test.get("target"),
                        "ok": test.get("ok"),
                        "ms": test.get("ms"),
                    }
                )
    if type(peer.get("ok")) is bool:
        records.append(
            {
                "scope": "peer",
                "kind": "peer_link",
                "target": run.get("peer_link", "loopback"),
                "ok": peer["ok"],
                "ms": peer.get("ms"),
            }
        )
    return clean({"started": run["started"], "source": run["source"], "tests": records})


def clean(record):
    if not isinstance(record, dict):
        return None
    started, source, tests = (
        record.get("started"),
        record.get("source"),
        record.get("tests"),
    )
    if (
        type(started) not in (int, float)
        or not 0 < started < 253402300800
        or not isinstance(source, str)
        or source not in SOURCES
        or not isinstance(tests, list)
    ):
        return None
    safe = []
    for row in tests[:7]:
        if not isinstance(row, dict):
            continue
        scope, kind, target = row.get("scope"), row.get("kind"), row.get("target")
        ok, ms = row.get("ok"), row.get("ms")
        if (
            isinstance(scope, str)
            and scope in SCOPES
            and isinstance(kind, str)
            and kind in KINDS
            and isinstance(target, str)
            and 0 < len(target) <= 320
            and TARGET.fullmatch(target)
            and type(ok) is bool
        ):
            safe.append(
                {
                    "scope": scope,
                    "kind": kind,
                    "target": target,
                    "ok": ok,
                    "ms": ms if type(ms) is int and 0 <= ms <= 120000 else None,
                }
            )
    return {"started": started, "source": source, "tests": safe}


def route_statistics(group, interval, now):
    """Estimate failed intervals only between adjacent observations, never across blind gaps."""
    max_gap = 2 * (interval or 300)
    values = sorted(row["ms"] for row in group if row["ok"] and row["ms"] is not None)
    passed = sum(row["ok"] for row in group)
    failures = 0
    downtime = 0
    recent = []
    previous = None
    for row in group:
        if previous is not None:
            gap = row["started"] - previous["started"]
            if gap > max_gap:
                failures = 0
                recent.clear()
            elif not previous["ok"]:
                downtime += gap
        failures = 0 if row["ok"] else failures + 1
        recent.append(row["ok"])
        previous = row
    window = recent[-12:]
    transitions = sum(a != b for a, b in zip(window, window[1:]))
    return group[-1] | {
        "samples": len(group),
        "passed": passed,
        "success_pct": round(100 * passed / len(group), 1),
        "median_ms": median(values) if values else None,
        "p95_ms": values[math.ceil(0.95 * len(values)) - 1] if values else None,
        "failures": failures,
        "flapping": transitions >= 3,
        "downtime_s": round(downtime),
        "stale": not 0 <= now - group[-1]["started"] <= max_gap,
        "recent": [{"ok": item["ok"], "started": item["started"]} for item in group[-24:]],
    }


class CheckHistory:
    def __init__(self, path: Path, demo=False):
        self.path, self.demo = path, demo
        self.records = []
        self.error = ""
        if demo:
            return
        try:
            with path.open("rb") as stream:
                raw = stream.read(MAX_FILE + 1)
            if len(raw) > MAX_FILE:
                raise ValueError()
            entries = json.loads(raw)
            if not isinstance(entries, list):
                raise TypeError()
            self.records = [
                item for entry in entries[:CAPACITY] if (item := clean(entry))
            ]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, RecursionError):
            self.error = "تاریخچهٔ پایش از دیسک خوانده نشد."

    def record(self, run):
        entry = compact(run)
        if not entry or not entry["tests"]:
            return
        self.records = [entry, *self.records[: CAPACITY - 1]]
        if not self.demo:
            try:
                atomic(
                    self.path, json.dumps(self.records, separators=(",", ":")), 0o600
                )
                self.error = ""
            except OSError:
                self.error = (
                    "ذخیرهٔ تاریخچه ناموفق بود. نتیجهٔ فعلی در حافظه در دسترس است."
                )

    def summary(self, interval=0):
        groups = {}
        events = []
        for record in sorted(reversed(self.records), key=lambda item: item["started"]):
            for row in record["tests"]:
                identity = (row["scope"], row["kind"], row["target"])
                group = groups.setdefault(identity, [])
                if group and group[-1]["ok"] != row["ok"]:
                    events.append({**row, "started": record["started"]})
                group.append(row | {"started": record["started"]})

        recent = sorted(
            groups.values(), key=lambda rows: rows[-1]["started"], reverse=True
        )
        now = time.time()
        series = [route_statistics(group, interval, now) for group in recent[:9]]
        return {
            "series": series,
            "events": list(reversed(events[-12:])),
            "samples": len(self.records),
            "error": self.error,
        }
