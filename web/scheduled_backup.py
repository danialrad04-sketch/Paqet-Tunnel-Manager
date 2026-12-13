"""Public-key snapshots. The scheduler needs no decryption credential."""

import base64
import json
import logging
import re
import secrets
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from panel_common import EXISTING_NAME, Problem, atomic
from recovery import derive
from tunnel_state import read_record, MAX_CONFIG

FORMAT = "paqet-yaml-backup-v1"
KEEP = 7


def public(private):
    return (
        private.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )


def derive_key(secret, salt):
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=salt, info=FORMAT.encode()
    ).derive(secret)


def protect(text, settings):
    sender = X25519PrivateKey.generate()
    recipient = X25519PublicKey.from_public_bytes(bytes.fromhex(settings["public"]))
    salt = bytes.fromhex(settings["salt"])
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(derive_key(sender.exchange(recipient), salt))
    encrypted = cipher.encrypt(nonce, text.encode(), FORMAT.encode())
    return dict(
        format=FORMAT,
        salt=settings["salt"],
        sender=public(sender),
        nonce=nonce.hex(),
        data=base64.b64encode(encrypted).decode(),
    )


def unlock(bundle, password):
    try:
        if not isinstance(bundle, dict) or bundle.get("format") != FORMAT:
            raise ValueError
        salt = bytes.fromhex(bundle["salt"])
        nonce = bytes.fromhex(bundle["nonce"])
        sender = X25519PublicKey.from_public_bytes(bytes.fromhex(bundle["sender"]))
        encrypted = base64.b64decode(bundle["data"], validate=True)
        if (
            len(salt) != 16
            or len(nonce) != 12
            or not 16 < len(encrypted) <= MAX_CONFIG + 16
        ):
            raise ValueError
        private = X25519PrivateKey.from_private_bytes(derive(password, salt))
        cipher = AESGCM(derive_key(private.exchange(sender), salt))
        return cipher.decrypt(nonce, encrypted, FORMAT.encode()).decode()
    except (TypeError, KeyError, ValueError, InvalidTag):
        raise Problem("عبارت بازیابی یا فایل پشتیبان معتبر نیست.") from None


class ScheduledBackup:
    def __init__(self, root, manager, writes):
        self.root, self.manager, self.writes = root, manager, writes
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=self.monitor, daemon=True, name="yaml-backup"
        )
        self.schedules = {}
        self.errors = set()
        self.blocked = False
        if root.exists():
            try:
                rows = (
                    read_record(root / "schedules.json")
                    if (root / "schedules.json").exists()
                    else {}
                )
                for name, row in rows.items():
                    self.validate_name(name)
                    if row["hours"] not in (6, 12, 24) or type(row["next"]) is not int:
                        raise ValueError
                    if (
                        len(bytes.fromhex(row["salt"])) != 16
                        or len(bytes.fromhex(row["public"])) != 32
                    ):
                        raise ValueError
                self.schedules = rows
            except (Problem, TypeError, ValueError, OSError, KeyError):
                self.blocked = True
                logging.error("Backup schedule file cannot be loaded")

    @staticmethod
    def validate_name(name):
        if not isinstance(name, str) or not re.fullmatch(EXISTING_NAME, name):
            raise Problem("نام تونل معتبر نیست.")

    def snapshots(self, name):
        directory = self.root / name
        if directory.is_symlink():
            raise Problem("مسیر پشتیبان معتبر نیست.")
        return sorted(
            (
                p.name
                for p in directory.glob("*.json")
                if re.fullmatch(r"[0-9]{10,12}-[a-f0-9]{12}\.json", p.name)
                and not p.is_symlink()
            ),
            reverse=True,
        )

    def store(self, rows):
        if self.blocked:
            raise Problem("ابتدا فایل زمان‌بندی را بررسی کنید.")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic(self.root / "schedules.json", json.dumps(rows), 0o600)
        self.schedules = rows

    def snapshot(self, name, settings):
        old = self.snapshots(name)
        directory = self.root / name
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        text = self.manager.full_config(name)["yaml"]
        bundle = protect(text, settings)
        now = int(time.time())
        suffix = f"{time.time_ns() % 1_000_000_000:09d}{secrets.token_hex(2)[:3]}"
        path = directory / f"{now}-{suffix}.json"
        atomic(path, json.dumps(bundle), 0o600, replace=False)
        self.store(
            {
                **self.schedules,
                name: {**settings, "next": now + settings["hours"] * 3600},
            }
        )
        for expired in old[KEEP - 1 :]:
            (directory / expired).unlink(missing_ok=True)
        self.errors.discard(name)

    def view(self):
        names = set(self.schedules)
        if self.root.is_dir():
            names.update(
                p.name
                for p in self.root.iterdir()
                if p.is_dir()
                and not p.is_symlink()
                and re.fullmatch(EXISTING_NAME, p.name)
            )
        rows = {}
        for name in sorted(names):
            settings = self.schedules.get(name, {})
            rows[name] = dict(
                hours=settings.get("hours"),
                due=settings.get("next"),
                error=name in self.errors,
                files=self.snapshots(name),
            )
        return dict(rows=rows, blocked=self.blocked)

    def command(self, data):
        action = data.get("action")
        if action == "unlock":
            return {"yaml": unlock(data.get("bundle"), data.get("password"))}
        name = data.get("name")
        self.validate_name(name)
        if action == "download" and data.get("file") in self.snapshots(name):
            return read_record(self.root / name / data["file"])
        if self.blocked:
            raise Problem("فایل زمان‌بندی قابل خواندن نیست.")
        if action == "enable":
            if name not in self.schedules and len(self.schedules) >= 6:
                raise Problem("حداکثر ۶ زمان‌بندی هم‌زمان مجاز است.")
            hours = data.get("hours")
            if hours not in ("6", "12", "24"):
                raise Problem("فاصلهٔ پشتیبان‌گیری معتبر نیست.")
            salt = secrets.token_bytes(16)
            private = X25519PrivateKey.from_private_bytes(
                derive(data.get("password"), salt)
            )
            settings = dict(salt=salt.hex(), public=public(private), hours=int(hours))
            self.snapshot(name, settings)
        elif action == "disable" and name in self.schedules:
            self.store({k: v for k, v in self.schedules.items() if k != name})
            self.errors.discard(name)
        elif action == "now" and name in self.schedules:
            self.snapshot(name, self.schedules[name])
        else:
            raise Problem("درخواست پشتیبان‌گیری معتبر نیست.")
        return self.view()

    def monitor(self):
        while not self.stop.wait(60):
            for name in list(self.schedules):
                if self.stop.is_set() or not self.writes.acquire(blocking=False):
                    break
                try:
                    settings = self.schedules.get(name)
                    if settings and time.time() >= settings["next"]:
                        self.snapshot(name, settings)
                except Exception:
                    self.errors.add(name)
                    logging.warning("Scheduled snapshot failed for %s", name)
                finally:
                    self.writes.release()
