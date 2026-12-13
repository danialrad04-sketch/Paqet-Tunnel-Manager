"""Short-lived receipts for tunnel operations that can interrupt the HTTP route."""

import hashlib
import json
import logging
import re
import subprocess
import threading
import time

from panel_common import Problem

ID = r"[a-f0-9]{32}"


class TunnelJobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.records = {}

    def recent(self):
        with self.lock:
            self.expire()
            return [
                {k: receipt[k] for k in ("at", "operation", "name", "status")}
                for _, _, receipt in list(self.records.values())[-10:][::-1]
            ]

    def get(self, key):
        with self.lock:
            self.expire()
            return self.records.get(key, (None, None, {"status": "unknown"}))[2].copy()

    def expire(self):
        cutoff = time.monotonic() - 900
        for key, (stamp, _, receipt) in list(self.records.items()):
            if stamp < cutoff and receipt["status"] != "running":
                del self.records[key]

    def submit(self, key, name, operation, data, task):
        if not isinstance(key, str) or not re.fullmatch(ID, key):
            raise Problem("شناسهٔ عملیات معتبر نیست.")
        digest = hashlib.sha256(
            json.dumps([name, operation, data], sort_keys=True).encode()
        ).digest()
        with self.lock:
            self.expire()
            if key in self.records:
                _, previous, receipt = self.records[key]
                if previous != digest:
                    raise Problem("شناسهٔ عملیات تکراری است.")
                return receipt.copy()
            if any(row[2]["status"] == "running" for row in self.records.values()):
                raise Problem(
                    "عملیات دیگری روی تونل‌ها در جریان است. کمی بعد دوباره تلاش کنید."
                )
            if len(self.records) >= 512:
                del self.records[next(iter(self.records))]
            receipt = {
                "at": int(time.time()),
                "name": name,
                "operation": data.get("action")
                if operation == "action"
                and data.get("action")
                in ("start", "restart", "stop", "enable", "disable")
                else operation,
                "status": "running",
            }
            self.records[key] = (time.monotonic(), digest, receipt)
            try:
                threading.Thread(
                    target=self.execute,
                    args=(key, task),
                    daemon=False,
                    name="tunnel-operation",
                ).start()
            except RuntimeError:
                del self.records[key]
                raise
            return receipt.copy()

    def execute(self, key, task):
        try:
            result = {"status": "done", "result": task() or {}}
        except Problem as exc:
            result = {"status": "error", "error": str(exc)[:3000]}
        except subprocess.TimeoutExpired:
            result = {
                "status": "error",
                "error": "مهلت پاسخ systemd تمام شد. پیش از تلاش دوباره وضعیت سرویس را بررسی کنید.",
            }
        except Exception:
            logging.exception("Tunnel operation failed: %s", key)
            result = {
                "status": "error",
                "error": "عملیات تونل ناموفق بود. شناسهٔ گزارش پنل " + key,
            }
        with self.lock:
            _, digest, receipt = self.records[key]
            self.records[key] = (time.monotonic(), digest, {**receipt, **result})
