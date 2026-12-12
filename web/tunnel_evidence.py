"""Bounded read-only sampling for interrupted Paqet transfers."""

import json
import re
import subprocess
import time
from pathlib import Path
from threading import Event, Lock, Thread

import panel_common as p

INTERVAL = 5
DURATION = 15 * 60
MAX_CAPTURES = 4
PROPERTIES = (
    "ActiveState",
    "SubState",
    "Result",
    "NRestarts",
    "MainPID",
    "ExecMainStatus",
    "MemoryCurrent",
    "CPUUsageNSec",
)
COUNTERS = (
    "rx_bytes",
    "tx_bytes",
    "rx_dropped",
    "tx_dropped",
    "rx_errors",
    "tx_errors",
)
LOG_TYPES = {
    "mtu": re.compile(
        r"message too (?:long|large)|fragmentation needed", re.IGNORECASE
    ),
    "timeout": re.compile(
        r"timed? out|deadline exceeded|keepalive timeout|i/o timeout|\btimeout\b",
        re.IGNORECASE,
    ),
    "reset": re.compile(r"connection reset|broken pipe|unexpected eof", re.IGNORECASE),
    "refused": re.compile(r"connection refused|no route to host", re.IGNORECASE),
    "socket_failure": re.compile(
        r"accept failed|kcp listener failed|failed to accept connection|capture stopped",
        re.IGNORECASE,
    ),
    "restart": re.compile(
        r"scheduled restart job|start request repeated too quickly|main process exited|failed with result",
        re.IGNORECASE,
    ),
    "resource": re.compile(
        r"oom.kill|out of memory|too many open files|no buffer space", re.IGNORECASE
    ),
}


def counter(value):
    return int(value) if re.fullmatch(r"[0-9]{1,20}", str(value)) else None


def sample(name, interface, demo=False):
    data = {"utc": int(time.time()), "unit": {}, "interface": {}}
    if demo:
        data["unit"] = {"ActiveState": "active", "SubState": "running", "NRestarts": 0}
        return data
    values = p.systemctl(
        "show", "-p", ",".join(PROPERTIES), p.unit(name), required=False
    )
    if values.returncode:
        data["error"] = "systemd_unavailable"
    for line in values.stdout.splitlines():
        key, _, value = line.partition("=")
        if key in PROPERTIES[:3] and re.fullmatch(r"[a-z0-9_-]{1,32}", value):
            data["unit"][key] = value
        elif key in PROPERTIES[3:]:
            data["unit"][key] = counter(value)
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", interface) and interface not in (
        ".",
        "..",
    ):
        for key in COUNTERS:
            try:
                path = Path("/sys/class/net") / interface / "statistics" / key
                data["interface"][key] = counter(path.read_text().strip())
            except OSError:
                continue
    return data


def journal_events(name, since, demo=False, *, until=None):
    if demo:
        return []
    try:
        # Keep only category and UTC second. Raw messages may contain IP addresses and credentials.
        result = p.run(
            "journalctl",
            "--no-pager",
            "-q",
            "-o",
            "json",
            "--lines=1600",
            "--since=@" + str(since),
            *(["--until=@" + str(until + 1)] if until is not None else []),
            "-u",
            p.unit(name),
            required=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode:
        return None
    timeline = {}
    for line in result.stdout.splitlines():
        try:
            row = json.loads(line)
            timestamp = counter(row.get("__REALTIME_TIMESTAMP"))
            message = row.get("MESSAGE")
        except (ValueError, AttributeError, RecursionError):
            continue
        if timestamp is None or not isinstance(message, str):
            continue
        for category, pattern in LOG_TYPES.items():
            if pattern.search(message[:2048]):
                utc = timestamp // 1_000_000
                if utc < since or (until is not None and utc > until):
                    continue
                key = (utc, category)
                timeline[key] = timeline.get(key, 0) + 1
    return [
        {"utc": utc, "category": category, "count": count}
        for (utc, category), count in sorted(timeline.items())[-240:]
    ]


def analyze_capture(recorded, events):
    """Correlate observations without attributing interface-wide counters to a single tunnel."""
    if not recorded:
        return None
    samples = recorded["samples"]
    markers = recorded.get("markers", [])
    observations = []
    valid_pairs = 0
    gaps = 0
    resets = 0
    for before, after in zip(samples, samples[1:]):
        elapsed = after["utc"] - before["utc"]
        if not 0 < elapsed <= INTERVAL * 2:
            gaps += 1
            continue
        first, last = before.get("unit", {}), after.get("unit", {})
        delta = {}
        if first.get("ActiveState") and last.get("ActiveState") and first["ActiveState"] != last["ActiveState"]:
            delta["state"] = last["ActiveState"]
        if first.get("MainPID") and last.get("MainPID") and first["MainPID"] != last["MainPID"]:
            delta["process_changed"] = True
        old, new = first.get("NRestarts"), last.get("NRestarts")
        if old is not None and new is not None and new > old:
            delta["restarts"] = new - old
        left, right = before.get("interface", {}), after.get("interface", {})
        counters = {key: right[key] - left[key] for key in COUNTERS
                    if left.get(key) is not None and right.get(key) is not None}
        if any(value < 0 for value in counters.values()):
            resets += 1
        elif counters:
            valid_pairs += 1
            delta.update({key: value for key, value in counters.items() if value and not key.endswith("_bytes")})
        if delta:
            observations.append({"from": before["utc"], "until": after["utc"], **delta})

    windows = []
    for marker in markers:
        start, end = marker - 15, marker + 15
        categories = {}
        for event in events or []:
            if start <= event["utc"] <= end:
                category = event["category"]
                categories[category] = categories.get(category, 0) + event["count"]
        windows.append({
            "utc": marker,
            "samples": sum(start <= sample["utc"] <= end for sample in samples),
            "events": categories,
            "observations": [i for i, item in enumerate(observations)
                             if item["from"] <= end and item["until"] >= start],
        })
    return {
        "failed_samples": sum(bool(sample.get("error")) for sample in samples),
        "gaps": gaps, "counter_resets": resets, "interface_intervals": valid_pairs,
        "observations": observations, "windows": windows,
    }


class Capture:
    def __init__(self, reader=sample):
        self.reader = reader
        self.lock = Lock()
        self.captures = {}

    def begin(self, name, interface, demo=False):
        with self.lock:
            current = self.captures.get(name)
            if current and current["active"]:
                return self.snapshot(current)
            if len(self.captures) >= MAX_CAPTURES and current is None:
                expired = next(
                    (
                        key
                        for key, value in self.captures.items()
                        if not value["active"]
                    ),
                    None,
                )
                if expired is None:
                    raise p.Problem(
                        "چهار ثبت فعال است. یکی را توقف دهید و دوباره امتحان کنید."
                    )
                del self.captures[expired]
            current = {
                "active": True,
                "started": int(time.time()),
                "ended": None,
                "samples": [],
                "markers": [],
                "stop": Event(),
            }
            self.captures.pop(name, None)
            self.captures[name] = current
            Thread(
                target=self.collect,
                args=(name, interface, demo, current),
                daemon=True,
                name="tunnel-evidence",
            ).start()
            return self.snapshot(current)

    def collect(self, name, interface, demo, current):
        deadline = time.monotonic() + DURATION
        try:
            while not current["stop"].is_set() and time.monotonic() < deadline:
                started = time.monotonic()
                try:
                    row = self.reader(name, interface, demo)
                except (OSError, subprocess.SubprocessError):
                    row = {"utc": int(time.time()), "error": "sample_unavailable"}
                with self.lock:
                    current["samples"].append(row)
                current["stop"].wait(max(0, INTERVAL - (time.monotonic() - started)))
        finally:
            with self.lock:
                current["active"] = False
                current["ended"] = int(time.time())

    @staticmethod
    def snapshot(current):
        return {key: current[key] for key in ("active", "started", "ended")} | {
            "interval_seconds": INTERVAL,
            "limit_seconds": DURATION,
            "samples": current["samples"].copy(),
            "markers": current["markers"].copy(),
        }

    def mark(self, name):
        with self.lock:
            current = self.captures.get(name)
            if not current or not current["active"] or current["stop"].is_set():
                raise p.Problem("ابتدا ثبت را شروع کنید.")
            markers = current["markers"]
            now = int(time.time())
            if not markers or markers[-1] != now:
                if len(markers) >= 30:
                    raise p.Problem("در هر ثبت حداکثر ۳۰ علامت می‌توانید بگذارید.")
                markers.append(now)
            return self.snapshot(current)

    def view(self, name, stop=False):
        with self.lock:
            current = self.captures.get(name)
            if current is None:
                return None
            if stop:
                current["stop"].set()
            return self.snapshot(current)
