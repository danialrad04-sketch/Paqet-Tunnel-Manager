"""Manage a local Xray receiver or publish its two TCP forwards through Paqet."""

import ipaddress
import json
import logging
import re
import socket
import subprocess
import tempfile
import threading
import time
import uuid

import yaml

import panel_common as p
from tunnel_state import read_record, read_text, revision
from xray_config import host, http_path, http_probe, make_clients, make_profiles
from xray_install import BINARY, VERSION, install_xray, verify_xray

UNIT = "xray-paqet-panel.service"
FORMAT = "paqet-xray-pair-v1"
MODES = ("native", "xorpub")
FAILURES = (p.Problem, OSError, subprocess.SubprocessError)
LOGGER = logging.getLogger(__name__)


def ports(native, xorpub):
    result = [p.number(value, 1024, 65535, "پورت TCP") for value in (native, xorpub)]
    if result[0] == result[1]:
        raise p.Problem("دو پورت Xray باید متفاوت باشند.")
    return result


def pair_data(payload):
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise p.Problem("فایل اتصال Xray معتبر نیست.")
    try:
        outside = p.ipv4(payload.get("outside"))
        paqet_port = p.number(payload.get("paqet_port"), 1, 65535, "پورت Paqet")
        http_host = host(payload.get("http_host"))
        path = http_path(payload.get("path"))
        user = str(uuid.UUID(payload["user"]))
        route_ports = ports(*payload["ports"])
        encryption = [payload["encryption"][mode] for mode in MODES]
        if any(not isinstance(key, str) or not re.fullmatch(
            rf"mlkem768x25519plus\.{mode}\.0rtt\.[a-zA-Z0-9_-]{{43}}", key
        ) for mode, key in zip(MODES, encryption, strict=True)):
            raise ValueError()
    except (KeyError, AttributeError, TypeError, ValueError):
        raise p.Problem("محتوای فایل اتصال Xray معتبر نیست.") from None
    return outside, paqet_port, http_host, path, user, route_ports, encryption


def tunnel_info(row):
    local = row.get("local", "").rsplit(":", 1)[0]
    try:
        ip = ipaddress.IPv4Address(local)
        address = str(ip) if ip.is_global else ""
    except ValueError:
        address = ""
    return {"name": row["name"], "endpoint": row["endpoint"], "address": address}


def public_listener_address(value):
    address = host(value)
    if ":" in address:
        raise p.Problem("ورودی خودکار روی IPv4 شنود می‌کند. دامنه یا IPv4 همین ورودی را وارد کنید.")
    return address


class XrayService:
    def __init__(self, directory, manager):
        self.directory = directory / "xray"
        self.path = self.directory / "state.json"
        self.config = self.directory / "receiver.json"
        self.manager = manager
        self.demo = manager.demo
        self.state = {"receiver": {}, "entry": {}}
        self.job = {"state": "idle"}
        if not self.demo:
            try:
                saved = read_record(self.path)
                if any(not isinstance(saved.get(key), dict) for key in self.state):
                    raise ValueError()
                self.state = saved
            except FileNotFoundError:
                pass
            except (p.Problem, OSError, ValueError):
                self.state = None
                LOGGER.warning("Could not load Xray service state")

    def require_state(self):
        if self.state is None:
            raise p.Problem("فایل وضعیت Xray خوانده نشد. وضعیت ذخیره‌شده را بررسی کنید.")
        return self.state

    def save(self, **fields):
        proposed = {**self.require_state(), **fields}
        if not self.demo:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            p.atomic(self.path, json.dumps(proposed), 0o600)
        self.state = proposed

    def running(self):
        if self.demo:
            return bool(self.state["receiver"].get("running"))
        return p.systemctl("is-active", "--quiet", UNIT, required=False).returncode == 0

    def active_tunnel(self, name, role):
        row = next((item for item in self.manager.inventory() if item["name"] == name), {})
        if row.get("role") != role or row.get("state") != "active":
            raise p.Problem("تونل فعال Paqet با نقش مناسب را انتخاب کنید.")
        return row

    def view(self):
        current = self.require_state()
        rows = self.manager.inventory()
        receiver = current["receiver"]
        options = receiver.get("options", {})
        entry = current["entry"]
        row = next((item for item in rows if item["name"] == entry.get("tunnel")), {})
        return {
            "job": self.job,
            "version": VERSION,
            "region": self.manager.region(),
            "tunnels": {role: [tunnel_info(item) for item in rows if item["role"] == role and item["state"] == "active"]
                        for role in ("server", "client")},
            "receiver": {**{key: receiver[key] for key in ("mode", "address", "ports") if key in receiver},
                         **{key: options[key] for key in ("http_host", "path", "probe_url", "tunnel") if key in options},
                         "active": bool(receiver and self.running())},
            "entry": {**{key: entry[key] for key in ("address", "ports", "tunnel", "probe_url") if key in entry},
                      "active": bool(entry and row.get("state") == "active" and
                                     all(rule in row.get("forwards", []) for rule in entry["rules"]))},
        }

    def receiver_options(self, data):
        mode = data.get("mode")
        if mode not in ("direct", "outside"):
            raise p.Problem("حالت گیرندهٔ Xray معتبر نیست.")
        address = p.ipv4(data.get("address")) if mode == "outside" else public_listener_address(data.get("address"))
        route_ports = ports(data.get("native_port") or 25565, data.get("xor_port") or 24443)
        if self.manager.panel_port in route_ports:
            raise p.Problem("پورت پنل برای Xray قابل استفاده نیست.")
        options = {"mode": mode, "address": address, "ports": route_ports,
                   "http_host": host(data.get("http_host") or address), "path": http_path(data.get("path", "/")),
                   "probe_url": http_probe(data.get("probe_url")), "paqet_port": None}
        if mode == "outside":
            row = self.active_tunnel(data.get("tunnel"), "server")
            options["paqet_port"] = p.endpoint(row["endpoint"], True)[1]
            options["tunnel"] = row["name"]
        return options

    def start_receiver(self, data):
        options = self.receiver_options(data)
        previous = self.require_state()["receiver"]
        if previous and previous.get("options") != options and data.get("replace") is not True:
            raise p.Problem("تغییر گیرنده، لینک‌های تازه صادر می‌کند. ساخت دوباره را تأیید کنید.")
        self.job = {"state": "running", "message": "در حال نصب، اعتبارسنجی و راه‌اندازی گیرنده…"}
        if self.demo:
            self.receiver_job(options, previous)
        else:
            threading.Thread(target=self.receiver_job, args=(options, previous), daemon=True).start()
        return self.view()

    def receiver_job(self, options, previous):
        try:
            if previous.get("options") == options:
                updated = {**previous, "running": True}
            else:
                native, xorpub = options["ports"]
                bundle = make_profiles({**options, "nodes": [options["address"]],
                                        "native_port": native, "xor_port": xorpub,
                                        "listen": "0.0.0.0" if options["mode"] == "direct" else "127.0.0.1"})
                updated = {"mode": options["mode"], "address": options["address"], "ports": options["ports"],
                           "options": options, "bundle": bundle, "running": True}
            self.apply_receiver(updated)
        except (p.Problem, ValueError) as error:
            self.job = {"state": "failed", "message": str(error)}
        except (OSError, subprocess.SubprocessError):
            LOGGER.exception("Managed Xray receiver provisioning failed")
            self.job = {"state": "failed", "message": "نصب یا راه‌اندازی Xray روی این میزبان کامل نشد."}
        else:
            self.job = {"state": "ready", "message": "گیرنده با هر دو پورت محلی آماده است."}

    def apply_receiver(self, record):
        if self.demo:
            self.save(receiver=record)
            return
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        install_xray()
        updated = json.dumps(record["bundle"]["receiver"])
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", dir=self.directory) as candidate:
            candidate.write(updated)
            candidate.flush()
            verify_xray(BINARY, "run", "-test", "-c", candidate.name)
        prior = read_text(self.config) if self.config.is_file() else None
        active = self.running()
        owned_ports = set(self.state["receiver"].get("ports", [])) if active else set()
        occupied = self.manager.operations.listeners()["tcp"]
        for port in record["ports"]:
            if port in occupied and port not in owned_ports:
                raise p.Problem(f"پورت TCP {port} روی این میزبان در حال استفاده است.")
        enabled = p.systemctl("is-enabled", "--quiet", UNIT, required=False).returncode == 0
        p.atomic(self.config, updated, 0o600)
        try:
            p.systemctl("restart", UNIT)
            self.wait_for_ports(record["ports"], check_service=True)
            p.systemctl("enable", UNIT)
            self.save(receiver=record)
        except FAILURES as error:
            try:
                p.systemctl("stop", UNIT)
                if prior is None:
                    self.config.unlink(missing_ok=True)
                else:
                    p.atomic(self.config, prior, 0o600)
                if not enabled:
                    p.systemctl("disable", UNIT)
                if active:
                    p.systemctl("start", UNIT)
            except FAILURES:
                LOGGER.exception("Could not roll back Xray receiver")
                raise p.Problem("راه‌اندازی ناموفق بود و بازیابی Xray به بررسی نیاز دارد.") from error
            raise p.Problem("گیرنده روی هر دو پورت بالا نیامد. وضعیت سرویس Xray و پورت‌ها را بررسی کنید.") from error

    def wait_for_ports(self, listen_ports, *, check_service=False):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if (not check_service or self.running()) and all(self.tcp_open(port) for port in listen_ports):
                return
            time.sleep(.15)
        raise p.Problem("پاسخ TCP از هر دو شنوندهٔ محلی دریافت نشد.")

    @staticmethod
    def tcp_open(port):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.4):
                return True
        except OSError:
            return False

    def stop_receiver(self):
        receiver = self.require_state()["receiver"]
        if receiver:
            if not self.demo:
                p.systemctl("disable", "--now", UNIT)
            self.save(receiver={**receiver, "running": False})
        self.job = {"state": "idle"}
        return self.view()

    def exports(self, role):
        current = self.require_state()
        if role == "entry" and current["entry"]:
            return current["entry"]["bundle"]
        receiver = current["receiver"]
        if role != "receiver" or not receiver:
            raise p.Problem("ابتدا Xray را راه‌اندازی کنید.")
        bundle = receiver["bundle"]
        if receiver["mode"] == "direct":
            return bundle
        options = receiver["options"]
        outbounds = bundle["client"]["outbounds"]
        pair = {"format": FORMAT, "outside": receiver["address"], "http_host": options["http_host"],
                "paqet_port": options["paqet_port"], "path": options["path"], "ports": receiver["ports"],
                "user": outbounds[0]["settings"]["id"],
                "encryption": {mode: outbound["settings"]["encryption"]
                               for mode, outbound in zip(MODES, outbounds, strict=True)}}
        return {"pair": pair}

    def connect_entry(self, data):
        outside, paqet_port, http_host, path, user, destination, encryption = pair_data(data.get("pair"))
        row = self.active_tunnel(data.get("tunnel"), "client")
        if p.endpoint(row["endpoint"], False) != (outside, paqet_port):
            raise p.Problem("IP یا پورت تونل کلاینت با گیرندهٔ خارج یکی نیست. تونل درست را انتخاب کنید.")
        address = public_listener_address(data.get("address"))
        incoming = ports(data.get("native_port") or destination[0], data.get("xor_port") or destination[1])
        if self.manager.panel_port in incoming:
            raise p.Problem("پورت پنل برای ورودی Xray قابل استفاده نیست.")
        probe_url = http_probe(data.get("probe_url"))
        name = row["name"]
        current = self.manager.full_config(name)
        config = self.manager.parse_configuration(current["yaml"])
        existing = config.get("forward") or []
        rules = [{"listen": f"0.0.0.0:{local}", "target": f"127.0.0.1:{remote}", "protocol": "tcp"}
                 for local, remote in zip(incoming, destination, strict=True)]
        previous = self.require_state()["entry"]
        if previous and (previous["tunnel"] != name or previous["rules"] != rules):
            raise p.Problem("برای تغییر تونل یا پورت، ابتدا ورودی فعلی Xray را جدا کنید.")
        added = [rule for rule in rules if rule not in existing]
        occupied = self.manager.operations.listeners()["tcp"]
        for rule in added:
            listen = p.endpoint(rule["listen"], True)[1]
            if listen in occupied or any(item["protocol"] == "tcp" and p.endpoint(item["listen"], True)[1] == listen
                                         for item in existing):
                raise p.Problem(f"پورت TCP {listen} روی ایران در حال استفاده است.")
        config["forward"] = [*existing, *added]
        state = {"address": address, "tunnel": name, "ports": incoming, "rules": rules, "probe_url": probe_url,
                 "managed": [*previous.get("managed", []), *added],
                 "bundle": make_clients([address], http_host, path, list(zip(MODES, incoming, encryption, strict=True)),
                                        user, probe_url=probe_url)}
        self.apply_entry(name, current, config, state, bool(added))
        return self.view()

    def apply_entry(self, name, current, config, state, changed):
        updated = yaml.safe_dump(config, sort_keys=False)
        if changed:
            self.manager.replace_config(name, {"yaml": updated, "revision": current["revision"]})
        try:
            if state and not self.demo:
                self.wait_for_ports(state["ports"])
            self.save(entry=state)
        except FAILURES as error:
            if changed:
                try:
                    self.manager.replace_config(name, {"yaml": current["yaml"], "revision": revision(updated)})
                except FAILURES:
                    LOGGER.exception("Could not roll back Xray forwards")
                    raise p.Problem("ثبت ورودی انجام نشد و بازگشت فورواردهای Xray نیاز به بررسی دارد.") from error
            raise

    def disconnect_entry(self):
        entry = self.require_state()["entry"]
        if entry:
            name = entry["tunnel"]
            current = self.manager.full_config(name)
            config = self.manager.parse_configuration(current["yaml"])
            existing = config.get("forward") or []
            config["forward"] = [rule for rule in existing if rule not in entry["managed"]]
            self.apply_entry(name, current, config, {}, config["forward"] != existing)
        return self.view()

    def operation(self, data):
        action = data.get("action")
        if self.job["state"] == "running" and action != "export":
            raise p.Problem("راه‌اندازی گیرنده هنوز در حال انجام است.")
        match action:
            case "start":
                return self.start_receiver(data)
            case "stop":
                return self.stop_receiver()
            case "connect":
                return self.connect_entry(data)
            case "disconnect":
                return self.disconnect_entry()
            case "export":
                return self.exports(data.get("role"))
            case _:
                raise p.Problem("عملیات Xray معتبر نیست.")
