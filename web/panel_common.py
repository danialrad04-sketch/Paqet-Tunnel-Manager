"""Validation, filesystem and system command utilities for Paqet."""

import ipaddress
import json
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path

CONFIG = Path("/etc/paqet")
UNITS = Path("/etc/systemd/system")
STATE = Path("/etc/paqet-panel")
CORE = Path("/usr/local/bin/paqet")
PROBE_CORE = Path("/usr/local/bin/paqet-health")
NAME = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}"
EXISTING_NAME = r"[a-zA-Z0-9_-]{1,241}"


class Problem(Exception):
    pass


def run(*args, required=True):
    result = subprocess.run(
        args,
        text=True,
        errors="replace",
        capture_output=True,
        timeout=120 if len(args) > 2 and args[:2] == ("systemctl", "--no-pager") and args[2] in ("start", "restart", "stop") else 12,
        env={
            "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
            "LC_ALL": "C",
            "SYSTEMD_COLORS": "0",
        },
    )
    if required and result.returncode:
        logging.warning("%s failed with status %s", args[0], result.returncode)
        detail = result.stderr.strip()[-1200:] or f"exit {result.returncode}"
        raise Problem(
            f"{args[0]} {args[2] if args[0] == 'systemctl' else ''} — {detail}"
        )
    return result


def systemctl(*args, required=True):
    return run("systemctl", "--no-pager", *args, required=required)


def unit(name):
    return f"paqet-{name}.service"


def number(value, lower, upper, label):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,6}", str(value)):
        raise Problem(f"مقدار «{label}» باید عدد باشد.")
    value = int(value)
    if not lower <= value <= upper:
        raise Problem(f"«{label}» باید بین {lower} و {upper} باشد.")
    return value


def ipv4(value):
    try:
        return str(ipaddress.IPv4Address(value if isinstance(value, str) else ""))
    except ValueError as error:
        raise Problem("آدرس IPv4 مقصد معتبر نیست.") from error


def endpoint(value, listener):
    if not isinstance(value, str):
        raise Problem("آدرس باید به صورت host:port باشد.")
    match = re.fullmatch(r"(?:\[([^\]]+)\]|([^:\s/]*)):([0-9]{1,5})", value)
    if not match:
        raise Problem("آدرس باید به صورت host:port یا [IPv6]:port باشد.")
    host = match.group(1) or match.group(2) or ""
    try:
        if host or not listener:
            host = str(ipaddress.ip_address(host))
    except ValueError:
        if listener or not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", host
        ):
            raise Problem("آدرس ورودی یا مقصد معتبر نیست.")
    return host, number(match.group(3), 1, 65535, "پورت")


def route_to(target):
    routes = json.loads(run("ip", "-j", "-4", "route", "get", ipv4(target)).stdout)
    route = routes[0] if routes else {}
    if not route.get("dev") or not route.get("prefsrc"):
        raise Problem("مسیر خروجی IPv4 پیدا نشد.")
    return {
        "interface": route["dev"],
        "local": route["prefsrc"],
        "next_hop": route.get("gateway", target),
    }


def network(target=None):
    if target:
        route = route_to(target)
    else:
        defaults = json.loads(run("ip", "-j", "-4", "route", "show", "default").stdout)
        gateway = next(
            (item["gateway"] for item in defaults if item.get("gateway")), None
        )
        if not gateway:
            raise Problem("مسیر پیش‌فرض IPv4 پیدا نشد.")
        route = route_to(gateway)
    device, address, gateway = route["interface"], route["local"], route["next_hop"]
    run("ping", "-c", "1", "-W", "1", gateway, required=False)
    neighbors = json.loads(
        run("ip", "-j", "neigh", "show", "to", gateway, "dev", device).stdout
    )
    mac = next((item["lladdr"] for item in neighbors if item.get("lladdr")), None)
    if not address or not mac:
        raise Problem("آدرس IPv4 یا MAC دروازه شبکه شناسایی نشد.")
    return device, address, mac


def atomic(path, content, mode, *, replace=True):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8", newline=""
    ) as out:
        temporary = Path(out.name)
        try:
            os.fchmod(out.fileno(), mode)
            out.write(content)
            out.flush()
            if replace:
                os.replace(temporary, path)
            else:
                os.link(temporary, path, follow_symlinks=False)
        finally:
            temporary.unlink(missing_ok=True)


def mapping(value):
    return value if isinstance(value, dict) else {}
