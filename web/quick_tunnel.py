"""One fixed loopback origin for a co-located PasarGuard node."""
import base64
import hashlib
import http.client
import logging
import os
import platform
import re
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from panel_common import Problem

UNIT = "paqet-quick.service"
SERVICE = Path("/etc/systemd/system") / UNIT
BIN = Path("/usr/local/bin/paqet-cloudflared")
LOCK = threading.Lock()
RELEASE = "2026.12.2"
ASSETS = {
    "x86_64": ("amd64", "758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2"),
    "aarch64": ("arm64", "4dcab96c353485a9b7f3919c2762f2875560553469460c821a696b6f16e2d947"),
}
CONFIG = f"""[Unit]
Description=Paqet Quick Tunnel for PasarGuard
After=network-online.target
Wants=network-online.target
[Service]
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ExecStartPre=/usr/bin/python3 -B /opt/paqet-panel/quick_tunnel.py
ExecStart={BIN} tunnel --no-autoupdate --metrics 127.0.0.1:0 --url http://127.0.0.1:12083
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
"""


def origin_ready():
    conn = http.client.HTTPConnection("127.0.0.1", 12083, timeout=2)
    key = base64.b64encode(os.urandom(16)).decode()
    expected = base64.b64encode(hashlib.sha1(
        (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    try:
        conn.request("GET", "/rayws2026", headers={
            "Connection": "Upgrade", "Upgrade": "websocket",
            "Sec-WebSocket-Key": key, "Sec-WebSocket-Version": "13"})
        with conn.getresponse() as response:
            return response.status == 101 and response.getheader("Sec-WebSocket-Accept") == expected
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def run(*args):
    return subprocess.run(args, timeout=25, capture_output=True, text=True, check=True).stdout.strip()


progress = ""
failure = ""


def install():
    global progress
    progress = "بررسی فایل cloudflared"
    asset = ASSETS.get(platform.machine())
    if not asset:
        raise Problem("فقط amd64 و arm64 پشتیبانی می‌شوند.")
    arch, digest = asset
    if not BIN.exists() or hashlib.sha256(BIN.read_bytes()).hexdigest() != digest:
        url = f"https://github.com/cloudflare/cloudflared/releases/download/{RELEASE}/cloudflared-linux-{arch}"
        progress = "دانلود cloudflared از GitHub"
        with urllib.request.urlopen(url, timeout=45) as response:
            data = response.read(100 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != digest:
            raise Problem("هش فایل cloudflared معتبر نیست.")
        with tempfile.NamedTemporaryFile(dir=BIN.parent, delete=False) as tmp:
            tmp.write(data)
        os.chmod(tmp.name, 0o755)
        os.replace(tmp.name, BIN)
    progress = "ایجاد و فعال‌سازی سرویس systemd"
    if not SERVICE.exists() or SERVICE.read_text() != CONFIG:
        SERVICE.write_text(CONFIG)
        SERVICE.chmod(0o644)
        run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", UNIT)


def status():
    state, host = "off", ""
    if SERVICE.exists():
        props = dict(line.split("=", 1) for line in run(
            "systemctl", "show", UNIT, "-p", "ActiveState", "-p", "InvocationID").splitlines() if "=" in line)
        state = props.get("ActiveState", "unknown")
        invocation = props.get("InvocationID", "")
        if state == "active" and re.fullmatch("[a-f0-9]{32}", invocation):
            logs = run("journalctl", "--no-pager", "-o", "cat", "-n", "200",
                       "_SYSTEMD_INVOCATION_ID=" + invocation)
            found = re.findall(r"https://([a-z0-9-]{1,63}\.trycloudflare\.com)(?=\s|$)", logs)
            host = found[-1] if found else ""
    return {"state": state, "host": host, "origin": origin_ready()}


def worker():
    global progress, failure
    try:
        if not origin_ready():
            raise Problem("ورودی WebSocket پاسخ نداد. مسیر /rayws2026 و پورت 12083 را در پاسارگارد بررسی کنید.")
        install()
    except Problem as exc:
        failure = str(exc)
    except urllib.error.HTTPError as exc:
        failure = f"دانلود از GitHub ناموفق بود (HTTP {exc.code})."
    except urllib.error.URLError as exc:
        failure = f"اتصال به GitHub ناموفق بود ({type(exc.reason).__name__})."
    except Exception as exc:
        failure = f"{progress} ناموفق بود ({type(exc).__name__}). گزارش paqetpanel را بررسی کنید."
        logging.exception("Quick Tunnel installation failed during %s", progress)
    finally:
        if failure:
            logging.warning("Quick Tunnel: %s", failure)
        progress = ""
        LOCK.release()


def pending():
    return {"state": "installing", "host": "", "origin": False, "progress": progress}


def operate(action):
    global progress, failure
    if action not in ("start", "stop", "status"):
        raise Problem("درخواست نامعتبر است.")
    if not LOCK.acquire(False):
        if action == "status" and progress:
            return pending()
        raise Problem("عملیات دیگری در حال اجراست.")
    handed_off = False
    try:
        if action == "start":
            failure = ""
            progress = "بررسی ورودی WebSocket پاسارگارد"
            result = pending()
            threading.Thread(target=worker, daemon=True, name="quick-install").start()
            handed_off = True
            return result
        if action == "stop":
            failure = ""
            if SERVICE.exists():
                run("systemctl", "disable", "--now", UNIT)
        return dict(status(), failure=failure)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Problem("بررسی سرویس ناموفق بود. journalctl -u paqet-quick را بررسی کنید.") from exc
    finally:
        if not handed_off:
            LOCK.release()


if __name__ == "__main__":
    raise SystemExit(0 if origin_ready() else 1)
