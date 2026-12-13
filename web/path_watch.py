"""Opt-in Paqet probe history. Never persist addresses, YAML or journal messages."""

import json
import logging
import re
import subprocess
import threading
import time
from copy import deepcopy
from statistics import median

import tunnel_evidence as evidence
from panel_common import EXISTING_NAME, Problem, atomic

INTERVAL = 60
MAX_WATCHES = 6
FRESH = 180
WINDOW = 180
COOLDOWN = 1800


def assess(probe):
    missed = probe["missed"]
    latency, jitter = probe["median"], probe["jitter"]
    if missed == 5:
        return dict(state="down", missed=5, score=0)
    penalty = min(20, int((jitter or 0) / 5)) + min(20, int(max(0, latency - 100) / 10))
    score = max(1, 100 - 20 * missed - penalty)
    return dict(
        state="weak" if missed or score < 85 else "ok",
        missed=missed,
        ms=latency,
        jitter=jitter,
        score=score,
    )


def add_point(record, point):
    history = record["history"]
    previous = history[-1] if history else {}
    gap = point["at"] - previous.get("at", 0)
    if not 0 <= gap <= FRESH:
        previous = {}
        record["streak"] = 0
        record["was_up"] = False
        if record["events"] and "end" not in record["events"][-1]:
            record["events"][-1]["interrupted"] = True
    state = point["state"]
    record["streak"] = record["streak"] + 1 if previous.get("state") == state else 1
    if state in ("stopped", "missing", "failed"):
        record.pop("alert", None)
    elif record["streak"] >= 2 and state in ("ok", "weak", "down"):
        record["alert"] = state
    if state in ("ok", "weak"):
        record["was_up"] = True
    elif state in ("stopped", "missing", "unknown"):
        record["was_up"] = False
    baseline = previous.get("counters", {})
    current = point.get("counters", {})
    if current and current.keys() == baseline.keys():
        delta = {key: value - baseline[key] for key, value in current.items()}
        if min(delta.values()) >= 0:
            point["drops"] = delta["rx_dropped"] + delta["tx_dropped"]
            point["errors"] = delta["rx_errors"] + delta["tx_errors"]
    history.append(point)
    del history[:-WINDOW]
    events = record["events"]
    current = (
        events[-1]
        if events and not ("end" in events[-1] or events[-1].get("interrupted"))
        else None
    )
    if current:
        if state in ("ok", "weak"):
            current["end"] = point["at"]
        elif state in ("missing", "stopped"):
            current["interrupted"] = True
    elif state in ("failed", "down") and record["streak"] == 2:
        events.append({"start": previous["at"], "state": state})
        del events[:-32]


def summarize(record, now):
    history = record["history"]
    last = history[-1] if history else {}
    state = last.get("state", "waiting")
    if last and not 0 <= now - last["at"] <= FRESH:
        state = "stale"
    recent = [p for p in history[-10:] if "missed" in p and 0 <= now - p["at"] <= 900]
    loss = sum(p["missed"] for p in recent) * 20 / len(recent) if recent else None
    hint = ""
    if state in ("ok", "weak", "down"):
        if "mtu" in last.get("signals", ()):
            hint = "mtu"
        elif len(recent) >= 3 and (
            loss >= 10 or median(p.get("jitter") or 0 for p in recent) >= 40
        ):
            hint = "resilient"
    return dict(
        state=state,
        alert=record.get("alert"),
        last=last,
        loss=loss,
        hint=hint,
        auto=record["auto"],
        events=record["events"][-5:],
        history=history[-40:],
        streak=record["streak"],
        next_attempt=record.get("next_attempt", 0),
    )


class PathWatch:
    def __init__(self, path, manager, writes):
        self.path, self.manager, self.writes = path, manager, writes
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.records = {}
        self.due = {}
        self.verified = {}
        self.thread = threading.Thread(
            target=self.monitor, daemon=True, name="path-watch"
        )
        if not manager.demo and path.exists():
            try:
                saved = json.loads(path.read_text())
                if not isinstance(saved, dict) or len(saved) > MAX_WATCHES:
                    raise ValueError()
                for name, row in saved.items():
                    if not re.fullmatch(EXISTING_NAME, name) or not isinstance(
                        row, dict
                    ):
                        raise ValueError()
                    if type(row.get("auto")) is not bool or not all(
                        isinstance(row.get(k), list) for k in ("history", "events")
                    ):
                        raise ValueError()
                    row.update(streak=0, was_up=False)
                    summarize(row, time.time())
                self.records = saved
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                logging.warning("Ignoring invalid path monitor file")

    def persist(self):
        if not self.manager.demo:
            atomic(self.path, json.dumps(self.records, separators=(",", ":")), 0o600)

    def view(self):
        with self.lock:
            return deepcopy(
                {
                    name: summarize(rec, time.time())
                    for name, rec in self.records.items()
                }
            )

    def report(self, name):
        with self.lock:
            if name not in self.records:
                raise Problem("پایش این تونل فعال نیست.")
            row = self.records[name]
            return deepcopy(
                dict(
                    schema="paqet-watch-v1",
                    demo=self.manager.demo,
                    history=row["history"],
                    events=row["events"],
                )
            )

    def change(self, name, data):
        if not isinstance(name, str) or not re.fullmatch(EXISTING_NAME, name):
            raise Problem("نام تونل معتبر نیست.")
        action = data.get("action")
        if action == "enable":
            if not any(
                r["name"] == name and r["role"] == "client" and r["tunable"]
                for r in self.manager.inventory()
            ):
                raise Problem("یک کلاینت KCP با فایل مستقل انتخاب کنید.")
        with self.lock:
            old = self.records.get(name)
            if action == "enable" and old is None:
                if len(self.records) >= MAX_WATCHES:
                    raise Problem("حداکثر ۶ کلاینت هم‌زمان پایش می‌شوند.")
                self.records[name] = dict(
                    auto=False, history=[], events=[], streak=0, was_up=False
                )
            elif old is None:
                raise Problem("پایش فعال نیست.")
            elif action == "disable":
                del self.records[name]
            elif action == "recovery" and type(data.get("enabled")) is bool:
                self.records[name] = dict(
                    old, auto=data["enabled"], was_up=False, streak=0
                )
            elif action == "enable":
                return self.view()
            else:
                raise Problem("درخواست پایش معتبر نیست.")
            try:
                self.persist()
            except OSError:
                if old is None:
                    self.records.pop(name, None)
                else:
                    self.records[name] = old
                raise
            self.verified.pop(name, None)
            self.due.pop(name, None)
            self.wake.set()
            return self.view()

    def monitor(self):
        while not self.stop.is_set():
            self.wake.clear()
            with self.lock:
                pending = [
                    (n, r)
                    for n, r in self.records.items()
                    if self.due.get(n, 0) <= time.monotonic()
                ]
            for name, rec in pending:
                if self.stop.is_set():
                    return
                with self.lock:
                    if rec is not self.records.get(name):
                        continue
                    self.due[name] = time.monotonic() + INTERVAL
                try:
                    self.tick(name, rec)
                except Exception:
                    logging.exception("Path sample failed")
            self.wake.wait(2)

    def client(self, name):
        return next(
            (
                r
                for r in self.manager.inventory()
                if r["name"] == name and r["role"] == "client" and r["tunable"]
            ),
            None,
        )

    def measure(self, name, row):
        if not row:
            return dict(state="missing")
        if row["state"] != "active":
            return dict(
                state={"inactive": "stopped", "failed": "failed"}.get(
                    row["state"], "unknown"
                )
            )
        probe = self.manager.probe_core(name)
        if probe.get("demo"):
            probe = dict(missed=0, median=52, jitter=4)
        point = assess(probe)
        return point

    def diagnostics(self, name, row, point):
        stats = evidence.sample(name, row.get("interface", ""), self.manager.demo)
        point["restarts"] = stats["unit"].get("NRestarts")
        point["memory"] = stats["unit"].get("MemoryCurrent")
        counts = {
            key: stats["interface"].get(key)
            for key in ("rx_dropped", "tx_dropped", "rx_errors", "tx_errors")
        }
        if all(isinstance(value, int) for value in counts.values()):
            point["counters"] = counts
        if point["state"] in ("failed", "down", "weak"):
            events = evidence.journal_events(
                name, int(time.time()) - INTERVAL, self.manager.demo
            )
            point["signals"] = sorted({item["category"] for item in events or []})

    def tick(self, name, record):
        row = None
        revision = None
        try:
            row = self.client(name)
            if record["auto"] and row and row["state"] == "active":
                revision = self.manager.full_config(name)["revision"]
            point = self.measure(name, row)
        except (
            Problem,
            OSError,
            ValueError,
            KeyError,
            TypeError,
            subprocess.SubprocessError,
        ):
            point = dict(state="unknown")
        if row:
            try:
                self.diagnostics(name, row, point)
            except (OSError, Problem, subprocess.SubprocessError):
                point["diagnostics_unavailable"] = True
        now = int(time.time())
        point["at"] = now
        with self.lock:
            if self.records.get(name) is not record:
                return
            add_point(record, point)
            if revision and point["state"] in ("ok", "weak"):
                self.verified[name] = revision
            recover = (
                record["auto"]
                and record["was_up"]
                and point["state"] == "failed"
                and record["streak"] >= 3
                and now >= record.get("next_attempt", 0)
            )
            self.persist()
        if not recover or not self.writes.acquire(blocking=False):
            return
        try:
            row = self.client(name)
            if (
                not row
                or row["state"] != "failed"
                or not row["enabled"]
                or self.stop.is_set()
                or self.manager.full_config(name)["revision"] != self.verified.get(name)
            ):
                return
            with self.lock:
                if self.records.get(name) is not record:
                    return
                record.update(was_up=False, next_attempt=now + COOLDOWN)
                point["recovery"] = "requested"
                self.persist()
            try:
                self.manager.action(name, "start")
                outcome = "started"
            except (Problem, OSError):
                outcome = "failed"
            with self.lock:
                point["recovery"] = outcome
                self.persist()
        finally:
            self.writes.release()
