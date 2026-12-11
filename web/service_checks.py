"""Bounded service checks from the local node and an authenticated Paqet peer."""

import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from pathlib import Path
from threading import Lock, Thread, Timer
from urllib.parse import urlsplit

import dns.exception
import dns.message
import dns.query
import dns.rcode
import dns.resolver
from panel_common import Problem, atomic, number

HOST = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"
)
KEY = re.compile(r"[a-f0-9]{64}")
PEER_PATH = "/internal/service-checks"
MAX_REPLY = 16384
FIELDS = ("pasarguard", "ingress", "dns", "query", "peer_port")
DEFAULTS = dict.fromkeys(FIELDS, "") | {"query": "example.org"}


def endpoint(value, schemes):
    if not isinstance(value, str) or len(value) > 320 or re.search(r"[\s\\]", value):
        raise Problem("مقصد آزمون معتبر نیست.")
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError as error:
        raise Problem("مقصد یا پورت آزمون معتبر نیست.") from error
    if (
        url.scheme not in schemes
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or not HOST.fullmatch(url.hostname)
        or len(url.hostname) > 253
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or not url.netloc.isascii()
        or port == 0
    ):
        raise Problem("نشانی را بدون نام کاربری، مسیر و پارامتر وارد کنید.")
    if url.scheme == "http" and url.hostname != "127.0.0.1":
        raise Problem("HTTP فقط برای پاسارگارد روی 127.0.0.1 مجاز است.")
    if url.scheme not in ("http", "https") and port is None:
        raise Problem("پورت مقصد را مشخص کنید.")
    return url


def query_name(value):
    if (
        not isinstance(value, str)
        or len(value) > 253
        or not HOST.fullmatch(value.lower())
        or "." not in value
    ):
        raise Problem("دامنهٔ آزمون DNS معتبر نیست.")
    return value.lower()


def addresses(host, *, loopback=False):
    try:
        found = [ipaddress.ip_address(host)]
    except ValueError:
        # Resolve only public IPv4 for consistency with the panel's IPv4 Paqet deployment.
        found = [
            ipaddress.ip_address(record.address)
            for record in dns.resolver.resolve(host, "A", search=False, lifetime=2.5)
        ]
    if loopback and found == [ipaddress.IPv4Address("127.0.0.1")]:
        return ["127.0.0.1"]
    if not found or any(
        not item.is_global or item.is_multicast or item.version != 4 for item in found
    ):
        raise Problem("مقصد باید IPv4 عمومی باشد.")
    return list(dict.fromkeys(str(item) for item in found))[:2]


@contextmanager
def http_deadline(stream):
    def expire():
        with suppress(OSError):
            stream.shutdown(socket.SHUT_RDWR)

    timer = Timer(3, expire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def pasarguard_health(stream, host):
    with http_deadline(stream):
        stream.sendall(
            f"GET /health HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nAccept: application/json\r\n\r\n".encode(
                "ascii"
            )
        )
        with http.client.HTTPResponse(stream) as response:
            response.begin()
            if response.status != 200:
                return (
                    False,
                    "پاسارگارد پاسخ داد، اما مسیر سلامت 200 برنگرداند.",
                    response.status,
                )
            body = response.read(1025)
            data = json.loads(body) if len(body) <= 1024 else None
            ok = isinstance(data, dict) and data.get("status") == "ok"
            return (
                ok,
                "پاسخ سلامت پاسارگارد معتبر است."
                if ok
                else "ساختار پاسخ سلامت معتبر نیست.",
                200,
            )


def check(kind, target, query):
    url = endpoint(
        target,
        {"http", "https"}
        if kind == "pasarguard"
        else {"dns"}
        if kind == "dns"
        else {"tcp", "tls"},
    )
    port = url.port or (443 if url.scheme == "https" else 80)
    started = time.monotonic()
    stage = "resolve"

    def result(ok, detail, ip=None, *, status=None):
        return {
            "kind": kind,
            "ok": ok,
            "stage": stage,
            "detail": detail,
            "address": ip,
            "status": status,
            "target": target,
            "ms": round((time.monotonic() - started) * 1000),
        }

    try:
        targets = addresses(url.hostname, loopback=url.scheme == "http")
    except (OSError, dns.exception.DNSException, Problem):
        return result(False, "مقصد به IPv4 عمومی قابل استفاده تبدیل نشد.")
    for ip in targets:
        try:
            if kind == "dns":
                stage = "dns"
                message = dns.message.make_query(query, "A")
                reply = dns.query.udp_with_fallback(message, ip, timeout=2, port=port)[
                    0
                ]
                rcode = reply.rcode()
                ok = rcode == dns.rcode.NOERROR and bool(reply.answer)
                detail = (
                    "پاسخ DNS دریافت شد."
                    if ok
                    else f"سرور پاسخ داد: {dns.rcode.to_text(rcode)}"
                )
                if rcode == dns.rcode.REFUSED:
                    detail += " · مجوز IP این نقطه را بررسی کنید."
                return result(ok, detail, ip, status=dns.rcode.to_text(rcode))
            stage = "tcp"
            with socket.create_connection((ip, port), timeout=2) as raw:
                if url.scheme in ("tls", "https"):
                    stage = "tls"
                    stream = ssl.create_default_context().wrap_socket(
                        raw, server_hostname=url.hostname
                    )
                else:
                    stream = raw
                with stream:
                    if kind != "pasarguard":
                        return result(True, "اتصال برقرار شد.", ip)
                    stage = "http"
                    ok, detail, status = pasarguard_health(
                        stream, url.hostname + (f":{port}" if url.port else "")
                    )
                    return result(ok, detail, ip, status=status)
        except ssl.SSLCertVerificationError:
            failure = result(False, "گواهی TLS برای نام مقصد قابل تأیید نیست.", ip)
        except (
            OSError,
            ValueError,
            RecursionError,
            http.client.HTTPException,
            dns.exception.DNSException,
        ):
            failure = result(
                False,
                {
                    "tcp": "اتصال TCP برقرار نشد.",
                    "tls": "دست‌دهی TLS کامل نشد.",
                    "http": "پاسخ HTTP معتبر از مسیر /health دریافت نشد.",
                    "dns": "پاسخ DNS در مهلت آزمون دریافت نشد.",
                }[stage],
                ip,
            )
    return failure


class ServiceChecks:
    def __init__(self, path: Path, demo=False, probe=check):
        self.path, self.demo, self.probe = path, demo, probe
        self.lock = Lock()
        self.settings = dict(DEFAULTS)
        self.receiver_hash = ""
        self.peer_key = ""
        self.config_error = ""
        if not demo and path.exists():
            try:
                saved = json.loads(path.read_text())
                if not isinstance(saved, dict):
                    raise TypeError()
                settings, key = self.parse(saved)
                receiver_hash = saved.get("receiver_hash", "")
                if not isinstance(receiver_hash, str) or (
                    receiver_hash and not KEY.fullmatch(receiver_hash)
                ):
                    raise ValueError()
                self.settings, self.peer_key, self.receiver_hash = (
                    settings,
                    key,
                    receiver_hash,
                )
            except (OSError, Problem, ValueError, TypeError, RecursionError):
                self.config_error = "فایل تنظیمات آزمون مسیر خوانده نشد."
                self.receiver_hash = ""
        self.current = None
        self.history = []

    def parse(self, data, previous_key=""):
        settings = DEFAULTS | {key: data[key] for key in FIELDS if key in data}
        for key, schemes in (
            ("pasarguard", {"http", "https"}),
            ("ingress", {"tcp", "tls"}),
            ("dns", {"dns"}),
        ):
            if settings[key] != "":
                endpoint(settings[key], schemes)
        settings["query"] = query_name(settings["query"])
        if settings["peer_port"] != "":
            settings["peer_port"] = number(
                settings["peer_port"], 1, 65535, "پورت محلی همتا"
            )
        peer_key = data.get("peer_key", previous_key) if settings["peer_port"] else ""
        if not isinstance(peer_key, str) or (
            settings["peer_port"] and not KEY.fullmatch(peer_key)
        ):
            raise Problem("کلید اتصال پنل ایران معتبر نیست.")
        return settings, peer_key

    def persist(self, settings, key, receiver_hash):
        if not self.demo:
            atomic(
                self.path,
                json.dumps(
                    settings | {"peer_key": key, "receiver_hash": receiver_hash}
                ),
                0o600,
            )
        self.settings, self.peer_key, self.receiver_hash = settings, key, receiver_hash
        self.config_error = ""

    def change(self, data):
        match data.get("action"):
            case "save":
                with self.lock:
                    settings, key = self.parse(data, self.peer_key)
                    self.persist(settings, key, self.receiver_hash)
                return self.view()
            case "rotate":
                key = secrets.token_hex(32)
                with self.lock:
                    self.persist(
                        self.settings,
                        self.peer_key,
                        hashlib.sha256(key.encode()).hexdigest(),
                    )
                return {"key": key}
            case "disable":
                with self.lock:
                    self.persist(self.settings, self.peer_key, "")
                return self.view()
            case "run":
                self.start()
                return self.view()
            case _:
                raise Problem("عملیات آزمون مسیر معتبر نیست.")

    def allows(self, header):
        token = header.removeprefix("Bearer ")
        return bool(
            self.receiver_hash
            and header.startswith("Bearer ")
            and KEY.fullmatch(token)
            and hmac.compare_digest(
                self.receiver_hash, hashlib.sha256(token.encode()).hexdigest()
            )
        )

    def view(self):
        with self.lock:
            return {
                "settings": self.settings.copy(),
                "paired": bool(self.peer_key),
                "receiver": bool(self.receiver_hash),
                "error": self.config_error,
                "demo": self.demo,
                "current": self.current.copy() if self.current else None,
                "history": self.history.copy(),
            }

    def start(self, include_peer=True):
        with self.lock:
            if self.current and self.current["pending"]:
                return self.current["id"]
            settings, key = self.settings.copy(), self.peer_key
            run_id = secrets.token_hex(8)
            self.current = {
                "id": run_id,
                "started": time.time(),
                "pending": True,
                "local": None,
                "peer": None,
            }
        Thread(
            target=self.run,
            args=(run_id, settings, key if include_peer else ""),
            name="service-checks",
            daemon=True,
        ).start()
        return run_id

    def run(self, run_id, settings, key):
        results = []
        try:

            def measure(item):
                if self.demo:
                    return {
                        "kind": item,
                        "ok": None,
                        "detail": "نمونهٔ نمایشی",
                        "target": settings[item],
                    }
                return self.probe(item, settings[item], settings["query"])

            with ThreadPoolExecutor(
                max_workers=3, thread_name_prefix="probe"
            ) as executor:
                results = list(
                    executor.map(
                        measure,
                        (
                            item
                            for item in ("pasarguard", "ingress", "dns")
                            if settings[item]
                        ),
                    )
                )
            with self.lock:
                self.current["local"] = results
            if key and not self.demo:
                peer = self.check_peer(settings["peer_port"], key)
                with self.lock:
                    self.current["peer"] = peer
        finally:
            with self.lock:
                self.current.update(pending=False, local=results)
                self.history = [self.current.copy(), *self.history[:7]]

    def observation(self, run_id=""):
        with self.lock:
            selected = self.current
            if run_id and (selected is None or selected["id"] != run_id):
                selected = next(
                    (entry for entry in self.history if entry["id"] == run_id), None
                )
            return (
                {"id": selected["id"], "tests": selected["local"]}
                if selected
                else {"id": "", "tests": None}
            )

    @staticmethod
    def check_peer(port, key):
        def request(method, query=""):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request(
                    method,
                    PEER_PATH + query,
                    headers={"Authorization": "Bearer " + key, "Host": "127.0.0.1"},
                )
                response = conn.getresponse()
                if response.status != 200:
                    raise Problem(
                        "کلید یا مسیر پنل مقابل پذیرفته نشد."
                        if response.status == 403
                        else "پورت محلی به رابط آزمون پنل مقابل وصل نیست."
                    )
                body = response.read(MAX_REPLY + 1)
                if len(body) > MAX_REPLY:
                    raise ValueError()
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise TypeError()
                return data
            finally:
                conn.close()

        try:
            job = request("POST")["id"]
            if not isinstance(job, str) or not re.fullmatch(r"[a-f0-9]{16}", job):
                raise ValueError()
            deadline = time.monotonic() + 16
            while time.monotonic() < deadline:
                data = request("GET", "?run=" + job)
                if data["id"] == job and isinstance(data["tests"], list):
                    return {
                        "ok": True,
                        "tests": data["tests"],
                        "detail": "پاسخ پنل مقابل دریافت شد.",
                    }
                time.sleep(0.35)
            return {
                "ok": False,
                "detail": "پنل مقابل پاسخ داد ولی آزمون در مهلت مقرر تکمیل نشد.",
            }
        except Problem as error:
            return {"ok": False, "detail": str(error)}
        except (
            OSError,
            http.client.HTTPException,
            KeyError,
            ValueError,
            TypeError,
            RecursionError,
        ):
            return {
                "ok": False,
                "detail": "ارتباط با پنل مقابل از پورت محلی برقرار نشد.",
            }
