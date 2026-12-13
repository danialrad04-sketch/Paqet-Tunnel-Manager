"""Local Paqet administration and isolated UI demo."""
import argparse
import asyncio
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import socket
import ssl
import subprocess
import time
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from itertools import pairwise
from pathlib import Path
from statistics import median

import yaml
from host_stats import system_sample
from panel_common import (
    CONFIG,
    CORE,
    EXISTING_NAME,
    NAME,
    PROBE_CORE,
    STATE,
    UNITS,
    Problem,
    atomic,
    endpoint,
    ipv4,
    mapping,
    network,
    number,
    route_to,
    run,
    systemctl,
    unit,
)
from tunnel_config import (
    DEFAULT_MTU,
    KCP_PROFILES,
    KCP_BLOCKS,
    MIN_GUIDED_MTU,
    MODES,
    config_role,
    coordinates,
    parse_configuration,
    service_config_path,
    set_kcp_options,
    summary,
    validate,
    validate_configuration,
    validate_kcp,
)
from tunnel_state import (
    TunnelFiles,
    TunnelServices,
    ensure_current,
    read_record,
    read_text,
    revision,
    tunnel_write_lock,
)

ACTIONS = ("start", "stop", "restart")
MAX_JOURNAL_CHARS = 512 * 1024


class Manager:
    def __init__(self, demo, panel_port=8765):
        self.demo = demo
        self.panel_port = panel_port
        from operations import Operations
        self.operations = Operations(self)
        self.services = TunnelServices(systemctl, self.failure_detail)
        self.samples, self.demo_backups, self.demo_archive, self.demo_hosts = {}, {}, {}, []
        self.demo_region = "ir"
        if demo:
            for name, role, state, address in [
                ("tehran-edge", "client", "active", "203.0.113.14:443"),
                ("frankfurt-core", "server", "active", ":443"),
                ("ams-backup", "server", "inactive", ":8443"),
                ("office-relay", "client", "failed", "198.51.100.27:443"),
            ]:
                config = {"role": role, "listen" if role == "server" else "server": {"addr": address},
                          "transport": {"protocol": "kcp", "conn": 1, "kcp": {"key": "example-demo-key", "block": "aes", "mode": "fast", "mtu": 1350}}}
                if role == "client":
                    config["socks5"] = [{"listen": "127.0.0.1:1080"}]
                    config["forward"] = [{"listen":"0.0.0.0:8443", "target":"127.0.0.1:443", "protocol":"tcp"}]
                self.samples[name] = (config, state, state != "inactive")

    def names(self):
        if self.demo:
            return sorted(self.samples)
        # A pattern with no matching unit can return a failure on older systemd.
        output = systemctl("list-unit-files", "--type=service", "--no-legend").stdout
        return sorted({match.group(1) for line in output.splitlines()
                       if (match := re.match(rf"^paqet-({EXISTING_NAME})\.service\s", line))})

    def config(self, name, path=None):
        path = path or CONFIG / f"{name}.yaml"
        try:
            return parse_configuration(read_text(path.resolve()), allow_aliases=True)
        except (OSError, Problem, RuntimeError):
            return {}

    def inventory(self):
        names = self.names()
        if self.demo:
            return [dict(summary(name, *self.samples[name]), archivable=True) for name in names]
        rows, config_references = {}, {}
        for offset in range(0, len(names), 100):
            output = systemctl("show", "-p",
                               "Id,ActiveState,UnitFileState,ExecStart,NRestarts,MainPID,Result,ActiveEnterTimestamp,FragmentPath,DropInPaths",
                               *(unit(name) for name in names[offset:offset + 100])).stdout
            for block in output.strip().split("\n\n"):
                values = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
                match = re.fullmatch(rf"paqet-({EXISTING_NAME})\.service", values.get("Id", ""))
                if not match:
                    continue
                name = match.group(1)
                default = CONFIG / f"{name}.yaml"
                command = values.get("ExecStart", "")
                path = service_config_path(command)
                accessible = path and path.parent == CONFIG and path.suffix in (".yaml", ".yml")
                source = "default" if path == default else "alternate" if accessible else "unresolved"
                config_references[name] = (path.resolve() if accessible else None)
                rows[name] = summary(name, self.config(name, path) if accessible else {},
                                     values.get("ActiveState", "unknown"),
                                     values.get("UnitFileState") in ("enabled", "enabled-runtime"), values, source)
                fragment = UNITS / unit(name)
                rows[name]["config_file"] = path.name if accessible and path.is_file() and not path.is_symlink() else ""
                rows[name]["archivable"] = (
                    source == "default" and default.is_file() and not default.is_symlink()
                    and values.get("FragmentPath") == str(fragment) and fragment.is_file()
                    and not fragment.is_symlink() and not values.get("DropInPaths")
                    and values.get("UnitFileState") in ("enabled", "disabled")
                    and rows[name]["state"] in ("active", "inactive", "failed"))
        references = Counter(config_references.values())
        for name, row in rows.items():
            if references[config_references[name]] != 1:
                row["archivable"] = False
                row["config_file"] = ""
            row["tunable"] = row["tunable"] and bool(row["config_file"])
        for path in sorted(CONFIG.glob("*.y*ml")):
            if path.suffix in (".yaml", ".yml") and re.fullmatch(EXISTING_NAME, path.stem) and path.stem not in rows and path.resolve() not in references:
                config = self.config(path.stem, path)
                if "role" in config or config_role(config)[0] != "unknown":
                    rows[path.stem] = summary(path.stem, config, "unregistered", False, source="file")
                    rows[path.stem]["config_file"] = path.name if not path.is_symlink() else ""
        return [rows[name] for name in sorted(rows)]

    def region(self):
        if self.demo:
            return self.demo_region
        try:
            value = (STATE / "region").read_text().strip()
        except FileNotFoundError:
            return ""
        return value if value in ("ir", "foreign") else ""

    def set_region(self, region):
        if region not in ("", "ir", "foreign"):
            raise Problem("موقعیت انتخاب‌شده معتبر نیست.")
        if self.demo:
            self.demo_region = region
        else:
            atomic(STATE / "region", region + "\n", 0o600)

    def backup_path(self, name):
        return STATE / "restore-points" / f"{name}.json"

    def has_backup(self, name):
        return name in self.demo_backups if self.demo else self.backup_path(name).is_file()

    def restore(self, name):
        if not self.has_backup(name):
            raise Problem("نقطهٔ بازیابی پیدا نشد.")
        if self.demo:
            self.operations.remember(name, self.full_config(name)["yaml"], "restore")
            config, status, enabled = self.samples[name]
            config = self.demo_backups.pop(name)
            self.samples[name] = (config, status, enabled)
            return
        with tunnel_write_lock(CONFIG):
            row = next((row for row in self.inventory() if row["name"] == name), {})
            if not row.get("config_file"):
                raise Problem("فایل کنونی سرویس برای بازیابی قابل تأیید نیست.")
            backup = self.backup_path(name)
            path = self.editor_path(name)
            current = read_text(path)
            point = read_record(backup)
            previous = point.get("original")
            if not isinstance(previous, str) or revision(current) != point.get("updated"):
                raise Problem("تنظیمات پس از ساخت نقطهٔ بازیابی تغییر کرده است.")
            self.operations.remember(name, current, "restore")
            with self.services.change_config(name, path, current, previous, active=row["state"] == "active"):
                backup.unlink()

    def check_name_available(self, name):
        if self.demo:
            taken = name in self.samples or name in self.demo_archive
        else:
            existing = (CONFIG / f"{name}.yaml", CONFIG / f"{name}.yml", UNITS / unit(name))
            taken = name in self.archives() or any(os.path.lexists(path) for path in existing) or name in self.names()
        if taken:
            raise Problem("این نام قبلاً در تنظیمات یا systemd ثبت شده است.")

    def create(self, data, *, preview=False):
        guided = data.get("guided") is True and "yaml" not in data
        if preview and not guided:
            raise Problem("این پیش‌نمایش برای فرم راه‌اندازی است.")
        if guided:
            sockets = self.operations.listeners()
            data = self.operations.guided_defaults(data, sockets)
        if "yaml" in data:
            name = data.get("name", "")
            if not isinstance(name, str) or not re.fullmatch(NAME, name):
                raise Problem("نام تونل معتبر نیست.")
            config = self.parse_configuration(data["yaml"])
            side = mapping(config.get("listen") if config.get("role") == "server" else config.get("server"))
            port = number(str(side.get("addr", "")).rsplit(":", 1)[-1], 1, 65535, "پورت")
        else:
            name, port, config = validate(data)
        self.check_configuration(name, config)
        self.check_name_available(name)
        if guided:
            self.set_create_network(config, port)
            link_limit = self.operations.kcp_link_limit(self.operations.link_mtu(config["network"]["interface"]))
            kcp = config["transport"]["kcp"]
            if data.get("auto_mtu", True) is True and link_limit is not None:
                if link_limit < MIN_GUIDED_MTU:
                    raise Problem("ظرفیت MTU رابط برای ساخت خودکار تونل کافی نیست.")
                kcp["mtu"] = min(kcp["mtu"], link_limit)
            report = self.operations.review_creation(name, port, config, sockets, link_limit)
            if preview:
                return report
            if data.get("confirmed") != report:
                raise Problem("پیش‌نمایش تغییر کرده است. دوباره پیش‌نمایش بگیرید.")
        result = {"name": name}
        if config["role"] == "server":
            result["key"] = config["transport"]["kcp"]["key"]
        if self.demo:
            self.samples[name] = (config, "active", True)
            return result
        if not os.access(CORE, os.X_OK):
            raise Problem("هسته Paqet نصب نشده است.")
        files = self.tunnel_files(name)
        server = config["role"] == "server"
        if not config.get("network"):
            self.set_create_network(config, port)
        if not guided:
            self.operations.native_validation(config)
        hooks = ""
        if server:
            helper = "/opt/paqet-panel/packet-rules.sh"
            hooks = (f"ExecStartPre={helper} add {name} {port}\n"
                     f"ExecStopPost={helper} remove {name} {port}\n")
        definition = f"""[Unit]
Description=Paqet Tunnel ({name})
Wants=network-online.target
After=network-online.target

[Service]
Type=exec
{hooks}ExecStart={CORE} run -c {files.config}
Restart=on-failure
RestartSec=5
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
"""
        CONFIG.mkdir(mode=0o755, exist_ok=True)
        record = {"config": yaml.safe_dump(config, sort_keys=False), "unit": definition,
                  "enabled": True, "active": True}
        with tunnel_write_lock(CONFIG):
            self.check_name_available(name)
            self.check_configuration(name, config)
            self.services.publish(name, files, record)
        return result

    @staticmethod
    def tunnel_files(name):
        return TunnelFiles(CONFIG / f"{name}.yaml", UNITS / unit(name))

    @staticmethod
    def failure_detail(name, error):
        try:
            lines = run("journalctl", "-q", "--no-pager", "-n", "8", "-o", "cat", "-u", unit(name),
                        required=False).stdout.strip()[-1800:]
        except (OSError, subprocess.SubprocessError):
            lines = ""
        return f"{unit(name)} — {error}\n{lines}".strip()

    def set_create_network(self, config, port):
        server = config["role"] == "server"
        target = None if server else config["server"]["addr"].rsplit(":", 1)[0]
        if self.demo:
            device, address, mac = "eth0", "192.0.2.10", "02:00:00:00:00:01"
        else:
            device, address, mac = network(target)
        flags = {"local_flag": ["PA"]}
        if not server:
            flags["remote_flag"] = ["PA"]
        config["network"] = {"interface": device, "ipv4": {
            "addr": f"{address}:{port if server else 0}", "router_mac": mac}, "tcp": flags}

    def editor_path(self, name):
        row = next((r for r in self.inventory() if r["name"] == name), {})
        filename = row.get("config_file")
        if not filename or Path(filename).name != filename:
            raise Problem("مسیر فایل مستقل این تونل تأیید نشد.")
        path = CONFIG / filename
        if path.is_symlink() or not path.is_file():
            raise Problem("فایل تنظیمات در دسترس نیست.")
        return path

    def full_config(self, name):
        if self.demo:
            if name not in self.samples:
                raise Problem("تونل پیدا نشد.")
            text = yaml.safe_dump(self.samples[name][0], sort_keys=False)
        else:
            text = read_text(self.editor_path(name))
        config = parse_configuration(text, allow_aliases=True)
        return {"yaml": text, "forwards": config.get("forward") or [], "revision": revision(text)}

    def gaming_dns_forward(self, name, target_port):
        return self.continuity_forward(name, target_port)

    def continuity_forward(self, name, target_port):
        rows = self.inventory()
        row = next((item for item in rows if item["name"] == name and item["role"] == "client" and item["state"] == "active"), None)
        if not row:
            raise Problem("یک تونل کلاینت فعال Paqet را انتخاب کنید.")
        current = self.full_config(name)
        config = self.parse_configuration(current["yaml"])
        target = f"127.0.0.1:{target_port}"
        for rule in config.get("forward") or []:
            if rule.get("protocol") == "tcp" and rule.get("target") == target:
                host, port = endpoint(rule.get("listen"), True)
                if host == "127.0.0.1" and port >= 1024:
                    return port, None
        used = set(self.operations.listeners()["tcp"]) | {self.panel_port}
        for item in rows:
            for rule in item.get("forwards", []):
                suffix = rule.get("listen", "").rsplit(":", 1)[-1]
                if rule.get("protocol") == "tcp" and suffix.isdecimal():
                    used.add(int(suffix))
        for rule in config.get("socks5") or []:
            used.add(endpoint(rule.get("listen"), True)[1])
        port = next((candidate for candidate in range(24553, 24653) if candidate not in used), None)
        if port is None:
            raise Problem("پورت محلی آزاد برای انتقال پیدا نشد.")
        config["forward"] = [*(config.get("forward") or []), {"listen": f"127.0.0.1:{port}", "target": target, "protocol": "tcp"}]
        updated = yaml.safe_dump(config, sort_keys=False)
        self.replace_config(name, {"revision": current["revision"], "yaml": updated})
        return port, {"revision": revision(updated), "yaml": current["yaml"]}

    def apply_gaming_dns(self, service, data):
        if data.get("mode") != "entry" or data.get("enabled") is not True:
            return service.call("save_settings", data)
        from gaming_dns import pairing_profile
        current = service.call("view")["settings"]
        choices = [(data, current)]
        backup = data.get("backup")
        if isinstance(backup, dict):
            if backup.get("tunnel") and backup.get("tunnel") == data.get("tunnel"):
                raise Problem("برای پشتیبان یک تونل Paqet جداگانه انتخاب کنید.")
            choices.append((backup, current.get("backup") or {}))
        changes = []
        try:
            for entry, saved in choices:
                if name := entry.get("tunnel"):
                    profile = entry.get("profile")
                    port = pairing_profile(profile)[0] if profile is not None else saved.get("target_port")
                    if not port:
                        raise Problem("فایل اتصال گیرندهٔ خارج را وارد کنید.")
                    entry["link_port"], rollback = self.gaming_dns_forward(name, port)
                    if rollback:
                        changes.append((name, rollback))
            return service.call("save_settings", data)
        except (Problem, OSError, subprocess.SubprocessError):
            failed = []
            for name, rollback in reversed(changes):
                try:
                    self.replace_config(name, rollback)
                except (Problem, OSError, subprocess.SubprocessError):
                    logging.exception("Could not restore Paqet tunnel %s after Gaming DNS pairing", name)
                    failed.append(name)
            if failed:
                raise Problem("تنظیم DNS اعمال نشد و بازگشت این تونل‌ها نیاز به بررسی دارد: " + "، ".join(failed))
            raise

    def replace_config(self, name, data):
        current = self.full_config(name)
        if data.get("revision") != current["revision"]:
            raise Problem("فایل تغییر کرده است. تنظیمات را دوباره باز کنید.")
        text = data.get("yaml")
        new = self.parse_configuration(text)
        old = parse_configuration(current["yaml"], allow_aliases=True)
        if new.get("role") != old.get("role"):
            raise Problem("برای تغییر نقش، سرویس جدید ایجاد کنید.")
        if self.demo:
            self.check_configuration(name, new)
            self.operations.remember(name, current["yaml"])
            config, state, enabled = self.samples[name]
            self.demo_backups[name] = deepcopy(config)
            self.samples[name] = (new, state, enabled)
        else:
            return self.save_config(name, self.editor_path(name), current["yaml"], new, text=text)

    parse_configuration = staticmethod(parse_configuration)

    def check_configuration(self, name, config):
        port = validate_configuration(config, self.panel_port)
        if port is not None and any(
            row["name"] != name and row["role"] == "server"
            and row["endpoint"].rsplit(":", 1)[-1] == str(port)
            for row in self.inventory()
        ):
            raise Problem("این پورت در تنظیمات سرور دیگری استفاده شده است.")

    def action(self, name, action):
        if action not in (*ACTIONS, "enable", "disable"):
            raise Problem("عملیات سرویس معتبر نیست.")
        if self.demo:
            config, state, enabled = self.samples[name]
            if action in ACTIONS:
                state = "inactive" if action == "stop" else "active"
            else:
                enabled = action == "enable"
            self.samples[name] = (config, state, enabled)
        else:
            lock = tunnel_write_lock(CONFIG) if CONFIG.is_dir() else nullcontext()
            with lock:
                service = unit(name)
                try:
                    systemctl(action, service)
                    if action in ("start", "restart"):
                        self.services.verify_started(service)
                    if action == "stop" and systemctl("is-active", service, required=False).stdout.strip() not in ("inactive", "failed"):
                        raise Problem("توقف سرویس تأیید نشد.")
                except (Problem, subprocess.TimeoutExpired) as exc:
                    raise Problem(self.failure_detail(name, exc)) from exc
        return {"action": action}

    def tuning(self, name):
        path, text, config = self.editable_config(name)
        if self.demo:
            text = self.full_config(name)["yaml"]
        row = summary(name, config, "", False)
        fields = ("role", "endpoint", "mode", "mtu", "conn", "block", "level", "buffers", "advanced")
        return {**{key: row[key] for key in fields}, "revision": revision(text), "file": path.name}


    def tune(self, name, data):
        mode = data.get("mode", "")
        if mode not in (*MODES, "manual", ""):
            raise Problem("حالت KCP معتبر نیست.")
        path, original, config = self.editable_config(name)
        if self.demo:
            original = self.full_config(name)["yaml"]
        if "revision" in data and data["revision"] != revision(original):
            raise Problem("فایل از زمان باز کردن فرم تغییر کرده است. مقادیر را دوباره از سرور بخوانید.")
        config = deepcopy(config)
        transport = mapping(config.get("transport"))
        kcp = mapping(transport.get("kcp"))
        if not kcp or config.get("role") not in ("server", "client"):
            raise Problem("پارامترهای KCP این سرویس پیدا نشد.")
        updated_kcp = dict(kcp)
        if "mtu" in data:
            updated_kcp["mtu"] = number(data["mtu"], 50, 1500, "MTU")
        if "conn" in data:
            transport["conn"] = number(data["conn"], 1, 256, "اتصال KCP")
        if data.get("block"):
            if data["block"] not in KCP_BLOCKS or data["block"] in ("none", "null"):
                raise Problem("رمزنگاری انتخاب‌شده معتبر نیست.")
            updated_kcp["block"] = data["block"]
        if "remote" in data:
            if config["role"] != "client":
                raise Problem("ویرایش مقصد فقط برای کلاینت است.")
            endpoint(data["remote"], False)
            config.setdefault("server", {})["addr"] = data["remote"]
        if mode:
            updated_kcp["mode"] = mode
        set_kcp_options(updated_kcp, data, remove_empty=True)
        validate_kcp({**transport, "kcp": updated_kcp})
        buffers = {}
        for field in ("sockbuf", "tcpbuf", "udpbuf"):
            if field in data:
                value = str(data[field])
                if value and (not re.fullmatch(r"[0-9]{1,10}", value) or int(value) > 2147483647):
                    raise Problem(f"اندازهٔ {field} معتبر نیست.")
                if field == "sockbuf" and value and int(value) != 0 and not 1024 <= int(value) <= 104857600:
                    raise Problem("بافر PCAP باید صفر یا بین ۱۰۲۴ بایت و ۱۰۰ مگابایت باشد.")
                buffers[field] = int(value) if value else None
        level = data.get("level")
        if level is not None and level not in ("", "none", "debug", "info", "warn", "error", "fatal"):
            raise Problem("سطح گزارش معتبر نیست.")
        for field, value in buffers.items():
            settings = transport
            if field == "sockbuf":
                if value is None and not mapping(mapping(config.get("network")).get("pcap")):
                    continue
                settings = config.setdefault("network", {}).setdefault("pcap", {})
            if value is None:
                settings.pop(field, None)
            else:
                settings[field] = value
        if level:
            if config.get("log") is None:
                config["log"] = {}
            config["log"]["level"] = level
        elif level == "":
            mapping(config.get("log")).pop("level", None)
        transport["kcp"] = updated_kcp
        if config == parse_configuration(original, allow_aliases=True):
            return {"changed": False}
        if self.demo:
            self.check_configuration(name, config)
            self.operations.remember(name, original)
            old, state, enabled = self.samples[name]
            self.demo_backups[name] = deepcopy(old)
            self.samples[name] = (config, state, enabled)
            return {"changed": True, "applied": state == "active"}
        return self.save_config(name, path, original, config)

    def editable_config(self, name):
        path = CONFIG / f"{name}.yaml"
        original = None
        if self.demo:
            config, _, _ = self.samples[name]
        else:
            path = self.editor_path(name)
            original = read_text(path)
            config = parse_configuration(original, allow_aliases=True)
        return path, original, config

    def refresh_network(self, name):
        path, original, config = self.editable_config(name)
        role = config.get("role")
        if role == "server":
            port = number(str(mapping(config.get("listen")).get("addr", "")).rsplit(":", 1)[-1],
                          1, 65535, "پورت شنود")
            target = None
        elif role == "client":
            port = 0
            target = ipv4(str(mapping(config.get("server")).get("addr", "")).rsplit(":", 1)[0])
        else:
            raise Problem("نقش این تونل مشخص نیست.")
        detected = ("eth0", "192.0.2.10", "02:00:00:00:00:01") if self.demo else network(target)
        interface, address, mac = detected
        if self.demo:
            self.operations.remember(name, self.full_config(name)["yaml"])
            self.demo_backups[name] = deepcopy(config)
        settings = mapping(config.get("network"))
        settings["interface"] = interface
        settings["ipv4"] = {**mapping(settings.get("ipv4")), "addr": f"{address}:{port}", "router_mac": mac}
        config["network"] = settings
        if not self.demo:
            self.save_config(name, path, original, config)

    def save_config(self, name, path, original, config, text=None):
        updated = text if text is not None else yaml.safe_dump(config, sort_keys=False)
        with tunnel_write_lock(CONFIG):
            ensure_current(path, original)
            if updated == original:
                return {"changed": False}
            self.check_configuration(name, config)
            self.operations.native_validation(config)
            self.operations.remember(name, original)
            backup = self.backup_path(name)
            backup.parent.mkdir(mode=0o700, exist_ok=True)
            point = {"updated": revision(updated), "original": original}
            status = systemctl("is-active", unit(name), required=False).stdout.strip()
            if status not in ("active", "inactive", "failed", "unknown"):
                raise Problem("وضعیت سرویس در حال تغییر یا نامشخص است. چند ثانیه بعد دوباره تلاش کنید.")
            active = status == "active"
            with self.services.change_config(name, path, original, updated, active=active):
                ensure_current(path, updated)
                atomic(backup, json.dumps(point), 0o600)
            return {"changed": True, "applied": active}

    def archive_path(self, name):
        return STATE / "archives" / f"{name}.json"

    def archives(self):
        if self.demo:
            return sorted(self.demo_archive)
        return sorted(path.stem for path in (STATE / "archives").glob("*.json")
                      if re.fullmatch(EXISTING_NAME, path.stem))

    def archive(self, name, confirmation):
        if confirmation != name:
            raise Problem("برای تأیید حذف، نام دقیق تونل را وارد کنید.")
        if self.demo:
            self.archivable_row(name)
            self.demo_archive[name] = (self.samples.pop(name), self.demo_backups.pop(name, None))
            return
        with tunnel_write_lock(CONFIG):
            row = self.archivable_row(name)
            files = self.tunnel_files(name)
            standalone = systemctl("show", "-p", "ExecStart", "--value", "paqet.service", required=False)
            shared = service_config_path(standalone.stdout)
            if shared and shared.is_absolute() and shared.resolve() == files.config.resolve():
                raise Problem("سرویس paqet.service هم از فایل تنظیمات این تونل استفاده می‌کند.")
            archive = self.archive_path(name)
            archive.parent.mkdir(mode=0o700, exist_ok=True)
            self.services.archive(name, files, archive, enabled=row["enabled"], active=row["state"] == "active")

    def archivable_row(self, name):
        row = next((row for row in self.inventory() if row["name"] == name), {})
        if not row.get("archivable") or name in self.archives():
            raise Problem("این سرویس برای حذف قابل تأیید نیست یا قبلاً آرشیو شده است.")
        return row

    def unarchive(self, name):
        if name not in self.archives():
            raise Problem("تونل در آرشیو پیدا نشد.")
        if self.demo:
            sample, backup = self.demo_archive.pop(name)
            self.samples[name] = sample
            if backup is not None:
                self.demo_backups[name] = backup
            return
        CONFIG.mkdir(mode=0o755, exist_ok=True)
        with tunnel_write_lock(CONFIG):
            files = self.tunnel_files(name)
            if any(os.path.lexists(path) for path in (files.config, files.config.with_suffix(".yml"), files.fragment)) or name in self.names():
                raise Problem("هم‌اکنون فایل یا سرویس دیگری با همین نام وجود دارد.")
            archive = self.archive_path(name)
            record = read_record(archive)
            if not all(isinstance(record.get(key), str) for key in ("config", "unit")) or not all(
                isinstance(record.get(key), bool) for key in ("enabled", "active")
            ):
                raise Problem("محتوای آرشیو تونل معتبر نیست.")
            data = parse_configuration(record["config"], allow_aliases=True)
            if config_role(data)[0] == "server":
                port = str(mapping(data.get("listen")).get("addr", "")).rsplit(":", 1)[-1]
                if port == str(self.panel_port) or any(row["role"] == "server" and
                        row["endpoint"].rsplit(":", 1)[-1] == port for row in self.inventory()):
                    raise Problem("پورت تونل آرشیوشده اکنون در استفاده است.")
            self.services.publish(name, files, record, archive=archive)

    def hosts(self):
        if self.demo:
            return self.demo_hosts
        try:
            return json.loads((STATE / "hosts.json").read_text())
        except FileNotFoundError:
            return []

    def change_hosts(self, data):
        address = ipv4(data.get("address"))
        port = number(data.get("port"), 1, 65535, "پورت")
        hosts = self.hosts()
        keys = {(address, port)}
        action = data.get("action")
        if action == "save" and isinstance(data.get("previous"), dict):
            previous = data["previous"]
            keys.add((ipv4(previous.get("address")), number(previous.get("port"), 1, 65535, "پورت")))
        updated = [host for host in hosts if (host["address"], host["port"]) not in keys]
        if action == "save":
            label, region = data.get("label"), data.get("region")
            if not isinstance(label, str) or not 1 <= len(label.strip()) <= 64 or region not in ("", "ir", "foreign"):
                raise Problem("نام یا موقعیت سرور معتبر نیست.")
            if len(updated) >= 50:
                raise Problem("حداکثر ۵۰ سرور قابل ثبت است.")
            updated.append({"address": address, "port": port, "label": label.strip(), "region": region})
        elif action != "remove":
            raise Problem("عملیات دفتر سرورها معتبر نیست.")
        if self.demo:
            self.demo_hosts = updated
        else:
            atomic(STATE / "hosts.json", json.dumps(updated), 0o600)
        return updated

    def diagnose(self, name):
        row = next((row for row in self.inventory() if row["name"] == name), {})
        if row.get("role") != "client":
            raise Problem("بررسی مسیر برای تونل کلاینت است.")
        target = ipv4(row["endpoint"].rsplit(":", 1)[0])
        if self.demo:
            return {"target": target, "interface": "eth0", "local": "192.0.2.10",
                    "next_hop": "192.0.2.1", "matches": None}
        route = route_to(target)
        configured = row["local"].rsplit(":", 1)[0]
        route["matches"] = (route["interface"] == row["interface"] and route["local"] == configured
                            if row["interface"] and configured else None)
        return {"target": target, **route}

    def stability_profile(self, name, data=None):
        current = self.full_config(name)
        config = deepcopy(self.parse_configuration(current["yaml"]))
        transport = mapping(config.get("transport"))
        kcp = mapping(transport.get("kcp"))
        if config.get("role") not in ("client", "server") or not kcp:
            raise Problem("تنظیمات KCP این تونل پیدا نشد.")
        mtu = number(kcp.get("mtu") or DEFAULT_MTU, 50, 1500, "MTU")
        request = data if data is not None else {}
        preset = request.get("preset", "resilient")
        if not isinstance(preset, str) or preset not in KCP_PROFILES:
            raise Problem("پروفایل KCP معتبر نیست.")
        profile = dict(KCP_PROFILES[preset])
        profile["mtu"] = min(profile["mtu"], mtu)
        if "smuxktimeout" in profile:
            profile["smuxktimeout"] = max(profile["smuxktimeout"], kcp.get("smuxktimeout") or 8,
                                         kcp.get("smuxkalive") or 2)
        interface = mapping(config.get("network")).get("interface")
        link_mtu = self.operations.link_mtu(interface) if interface else None
        if config["role"] == "client":
            report = self.operations.preflight(name)
            if report["route"]["matches"] is False:
                raise Problem("رابط یا IPv4 واقعی با تنظیمات تونل فرق دارد. ابتدا مسیر شبکه را بررسی کنید.")
            link_mtu = report.get("interface_mtu")
            suggested = report.get("suggested_mtu")
            if suggested is not None:
                profile["mtu"] = min(profile["mtu"], suggested)
        limit = self.operations.kcp_link_limit(link_mtu)
        if limit is not None:
            profile["mtu"] = min(profile["mtu"], limit)
        if profile["mtu"] < MIN_GUIDED_MTU:
            raise Problem("ظرفیت MTU این مسیر پایین‌تر از محدودهٔ پروفایل است.")
        before = {"mode": kcp.get("mode") or "fast", "mtu": mtu}
        if "smuxktimeout" in profile:
            before["smuxktimeout"] = kcp.get("smuxktimeout") or 8
        changed = any(value != before[field] for field, value in profile.items())
        if data is not None and data.get("action") != "preview":
            if current["revision"] != data.get("revision") or profile != data.get("profile"):
                raise Problem("پروفایل یا تنظیمات تغییر کرده است. پیش‌نمایش را دوباره بگیرید.")
            if changed:
                kcp.update(profile)
                self.replace_config(name, {"revision": current["revision"], "yaml": yaml.safe_dump(config, sort_keys=False)})
        return {"revision": current["revision"], "preset": preset, "profile": profile, "before": before,
                "changed": changed}

    def probe_core(self, name):
        config = self.parse_configuration(self.full_config(name)["yaml"])
        if config.get("role") != "client":
            raise Problem("آزمون پاسخ KCP برای تونل کلاینت است.")
        if self.demo:
            return {"demo": True}
        if not os.access(PROBE_CORE, os.X_OK):
            raise Problem("ابزار آزمون هسته نصب نشده است.")
        report = run(str(PROBE_CORE), "health", "-c", str(self.editor_path(name)), "--count", "5",
                     "--timeout-ms", "1200", required=False)
        if report.returncode:
            raise Problem("آزمون هسته شروع نشد. تنظیمات شبکهٔ کلاینت را بررسی کنید.")
        result = json.loads(report.stdout)
        if not isinstance(result, dict) or result.get("schema") != "paqet-health-v1":
            raise Problem("فرمت پاسخ ابزار آزمون معتبر نیست.")
        samples = result.get("samples")
        if not isinstance(samples, list) or len(samples) != 5 or not all(isinstance(item, dict) for item in samples):
            raise Problem("نمونه‌های آزمون هسته معتبر نیستند.")
        times = [sample["elapsed_ms"] for sample in samples if sample.get("ok")
                 and isinstance(sample.get("elapsed_ms"), (int, float))]
        differences = [abs(right - left) for left, right in pairwise(times)]
        return {"samples": samples, "median": round(median(times), 1) if times else None,
                "max": max(times, default=None), "jitter": round(median(differences), 1) if differences else None,
                "missed": len(samples) - len(times)}

    def probe_forward(self, name, listen):
        row = next((row for row in self.inventory() if row["name"] == name), {})
        if row.get("role") != "client" or row.get("state") != "active" or not any(
                rule["listen"] == listen and rule["protocol"] == "tcp" for rule in row.get("forwards", [])):
            raise Problem("یک ورودی TCP ثبت‌شده روی کلاینت فعال انتخاب کنید.")
        host, port = endpoint(listen, True)
        host = {"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
        if self.demo:
            return {"status": "demo"}
        if not ipaddress.ip_address(host).is_loopback:
            interfaces = json.loads(run("ip", "-j", "address", "show").stdout)
            if not any(addr.get("local") == host for item in interfaces for addr in item.get("addr_info", [])):
                raise Problem("آدرس شنود روی رابط‌های این میزبان وجود ندارد.")
        # Only contact a configured local listener. A completed TLS handshake proves
        # an application replied through the forward; certificate identity is outside this test.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        started = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=2) as connection:
                try:
                    with context.wrap_socket(connection) as stream:
                        return {"status": "tls", "version": stream.version(),
                                "ms": round((time.monotonic() - started) * 1000)}
                except OSError:
                    return {"status": "tcp"}
        except OSError:
            return {"status": "unreachable"}

    def log_report(self, name):
        if self.demo:
            return {"source": "demo", "logs": f"[DEMO] paqet-{name}.service\n[DEMO] Journal output is simulated.\n"}
        service = unit(name)
        try:
            result = run("journalctl", "--no-pager", "-q", "-o", "short-iso",
                         "-n", "250", "-u", service, required=False)
            lines = result.stdout.strip()
            if not result.returncode and lines and lines != "-- No entries --":
                return {"source": "journal", "logs": lines[-MAX_JOURNAL_CHARS:]}
            reason = result.stderr.strip()[:400] or "رویدادی در journal موجود نیست."
        except (OSError, subprocess.SubprocessError):
            reason = "خواندن journalctl روی این میزبان ممکن نشد."
        fallback = systemctl("status", "--full", "--lines=60", service, required=False)
        return {"source": "status", "logs": fallback.stdout[-MAX_JOURNAL_CHARS:],
                "notice": reason + " وضعیت systemd نمایش داده می‌شود."}

    def logs(self, name):
        return self.log_report(name)["logs"]

    def health(self):
        rows = self.inventory()
        for row in rows:
            row["editable"] = self.demo or bool(row.get("config_file"))
            row["backup"] = row["editable"] and self.has_backup(row["name"])
        return {"host": "paqet-demo" if self.demo else socket.gethostname(),
                "core": self.demo or os.access(CORE, os.X_OK), "demo": self.demo,
                "core_probe": self.demo or os.access(PROBE_CORE, os.X_OK),
                "tunnels": rows, "region": self.region(), "topology": coordinates(rows),
                "sample": {} if self.demo else system_sample()}


def main():
    from game_vpn import GameVPN
    from gaming_dns import GamingDNS
    from panel_http import Panel, PanelServer, Sessions, trusted_proxy_origin
    from service_checks import ServiceChecks
    from path_watch import PathWatch
    from paired import Paired
    from scheduled_backup import ScheduledBackup
    from tempfile import TemporaryDirectory
    from relay import Relay
    from updates import Updates
    from telegram_node import start_node
    from xray_service import XrayService

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", type=ipaddress.IPv4Address,
                        default=os.environ.get("PAQET_HTTP_BIND", "127.0.0.1"))
    parser.add_argument("--token-file", type=Path, default=Path("/etc/paqet-panel/token"))
    options = parser.parse_args()
    try:
        proxy_origin = trusted_proxy_origin(os.environ.get("PAQET_PROXY_ORIGIN", ""))
    except ValueError as error:
        parser.error(str(error))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = secrets.token_urlsafe(32) if options.demo else options.token_file.read_text().strip()
    if not options.demo and len(token) < 32:
        parser.error("The admin token must have at least 32 characters.")
    if options.demo and not options.bind.is_loopback:
        parser.error("Demo mode is limited to loopback.")
    bind = str(options.bind)
    with PanelServer((bind, options.port), Panel) as server:
        server.public_http = not options.bind.is_loopback
        server.proxy_origin = proxy_origin
        server.service_checks = ServiceChecks(STATE / "service-checks.json", options.demo)
        port = server.server_port
        server.manager = Manager(options.demo, port)
        scratch = TemporaryDirectory() if options.demo else None
        server.backups = ScheduledBackup((Path(scratch.name) if scratch else STATE) / "scheduled", server.manager, server.writes)
        server.paired = Paired(None if options.demo else STATE / "paired.json", server.manager, server.writes)
        server.watch = PathWatch(STATE / "path-watch.json", server.manager, server.writes)
        server.relay = Relay(STATE, options.demo, port)
        server.game_vpn = GameVPN(STATE, server.manager)
        server.xray_service = XrayService(STATE, server.manager)
        server.gaming_dns = GamingDNS(STATE, server.relay.loop, options.demo)
        asyncio.run_coroutine_threadsafe(server.gaming_dns.start(), server.relay.loop)
        asyncio.run_coroutine_threadsafe(server.gaming_dns.refresh_certificate(), server.relay.loop)
        server.updates = Updates(STATE, options.demo)
        server.sessions = Sessions(token)
        bot_node = None if options.demo else start_node(server, STATE / "telegram-node.json")

        def terminate(_signal, _frame):
            raise SystemExit(0)

        previous_handler = signal.signal(signal.SIGTERM, terminate)
        server.service_checks.start_monitor()
        server.backups.thread.start()
        server.paired.thread.start()
        server.watch.thread.start()
        try:
            print(f"Listening on {bind}:{port}", flush=True)
            server.serve_forever()
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
            server.backups.stop.set()
            server.backups.thread.join(timeout=3)
            if scratch:
                scratch.cleanup()
            server.paired.stop.set()
            server.paired.thread.join(timeout=3)
            server.watch.stop.set()
            server.watch.wake.set()
            server.watch.thread.join(timeout=3)
            server.service_checks.stop_monitor()
            if bot_node:
                bot_node.shutdown()
                bot_node.server_close()
            server.gaming_dns.call("stop")


if __name__ == "__main__":
    main()
