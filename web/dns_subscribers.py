"""Subscriber access options and node-local DNS gateway accounting."""

import json
import logging
import re
import secrets
import time
from pathlib import Path

from panel_common import Problem, atomic

ACCESS = ("dns", "doh", "https", "game")
MAX_QUOTA = 1024**4
MAX_LEDGER_BYTES = 192 * 1024
FLUSH_INTERVAL = 5
IDENTIFIER = re.compile(r"[a-f0-9]{16}")
LOGGER = logging.getLogger(__name__)


def picked(values, choices):
    if not isinstance(values, list) or len(values) > len(choices) or any(
        not isinstance(value, str) or value not in choices for value in values
    ):
        raise Problem("تنظیمات دسترسی مشتری معتبر نیست.")
    return [value for value in choices if value in values]


def valid_quota(value):
    return value is None or (type(value) is int and 1 <= value <= MAX_QUOTA)


def subscriber_options(data, previous, packages):
    quota = data.get("quota_bytes", previous.get("quota_bytes"))
    if not valid_quota(quota):
        raise Problem("سقف حجم باید تا یک TiB و بیشتر از صفر باشد.")
    access = picked(data.get("access", previous.get("access", list(ACCESS))), ACCESS)
    scopes = data.get("packages", previous.get("packages"))
    if scopes is not None:
        scopes = picked(scopes, (*packages, "custom"))
    reset = data.get("reset_usage", False)
    if type(reset) is not bool:
        raise Problem("درخواست صفر کردن مصرف معتبر نیست.")
    return {
        "quota_bytes": quota,
        "access": access,
        "packages": scopes,
        "usage_epoch": secrets.token_hex(8) if reset else previous.get("usage_epoch", ""),
    }


def validate_saved_options(row, packages):
    if not valid_quota(row.get("quota_bytes")):
        raise ValueError("invalid quota")
    picked(row.get("access", list(ACCESS)), ACCESS)
    if row.get("packages") is not None:
        picked(row["packages"], (*packages, "custom"))
    epoch = row.get("usage_epoch", "")
    if not isinstance(epoch, str) or (epoch and not IDENTIFIER.fullmatch(epoch)):
        raise ValueError("invalid usage epoch")


class UsageLedger:
    def __init__(self, path: Path, loop, *, demo=False):
        self.path = path
        self.loop = loop
        self.demo = demo
        self.rows = {}
        self.timer = None
        self.ready = True
        self.error = ""
        if demo:
            return
        try:
            with path.open("rb") as stream:
                data = stream.read(MAX_LEDGER_BYTES + 1)
            if len(data) > MAX_LEDGER_BYTES:
                raise ValueError("usage file size")
            self.rows = self.load(json.loads(data))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, RecursionError):
            self.ready = False
            self.error = "فایل مصرف خوانده نشد. دسترسی اشتراک‌های حجمی تا بررسی فایل متوقف است."
            LOGGER.warning("Could not read gaming DNS usage accounting")

    @staticmethod
    def load(data):
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("rows"), dict):
            raise ValueError("usage file structure")
        rows = data["rows"]
        if len(rows) > 250:
            raise ValueError("usage file rows")
        for key, row in rows.items():
            epoch = row.get("epoch") if isinstance(row, dict) else None
            if (not IDENTIFIER.fullmatch(key) or not isinstance(epoch, str)
                    or (epoch and not IDENTIFIER.fullmatch(epoch))
                    or not all(type(row.get(field)) is int and row[field] >= 0
                               for field in (*ACCESS, "queries", "last_seen"))):
                raise ValueError("usage file record")
        return rows

    def current(self, key, customer):
        usage = self.rows.get(key)
        if usage and usage["epoch"] == customer.get("usage_epoch", ""):
            return usage
        return None

    def spent(self, key, customer):
        row = self.current(key, customer)
        return sum(row[channel] for channel in ACCESS) if row else 0

    def view(self, key, customer):
        row = self.current(key, customer) or {}
        channels = {channel: row.get(channel, 0) for channel in ACCESS}
        limit = customer.get("quota_bytes")
        used = sum(channels.values())
        return {
            "bytes": used,
            "channels": channels,
            "queries": row.get("queries", 0),
            "last_seen": row.get("last_seen", 0),
            "remaining_bytes": None if limit is None else max(0, limit - used),
            "available": self.ready,
        }

    def consume(self, key, customer, channel, size, *, query=False):
        limit = customer.get("quota_bytes")
        if not self.ready:
            return limit is None
        usage = self.current(key, customer)
        spent = sum(usage[name] for name in ACCESS) if usage else 0
        if limit is not None and spent + size > limit:
            return False
        if usage is None:
            usage = {"epoch": customer.get("usage_epoch", ""), **dict.fromkeys(ACCESS, 0),
                     "queries": 0, "last_seen": 0}
            self.rows[key] = usage
        usage[channel] += size
        usage["queries"] += int(query)
        usage["last_seen"] = int(time.time())
        self.schedule_flush()
        return True

    def reconcile(self, customers):
        obsolete = [key for key, row in self.rows.items()
                    if key not in customers or row["epoch"] != customers[key].get("usage_epoch", "")]
        for key in obsolete:
            del self.rows[key]
        if obsolete:
            self.schedule_flush()

    def schedule_flush(self):
        if self.ready and not self.demo and self.timer is None:
            self.timer = self.loop.call_later(FLUSH_INTERVAL, self.flush)

    def flush(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        if self.demo or not self.ready:
            return
        try:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            atomic(self.path, json.dumps({"version": 1, "rows": self.rows}), 0o600)
            self.error = ""
        except OSError:
            self.error = "ذخیرهٔ آخرین آمار مصرف روی دیسک انجام نشد."
            LOGGER.warning("Could not persist gaming DNS usage accounting")
            self.schedule_flush()
