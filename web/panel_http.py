"""HTTP boundary for the Paqet administration panel."""

import hashlib
import hmac
import ipaddress
import json
import logging
import re
import secrets
import subprocess
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit

import yaml
from host_stats import host_report
from tunnel_jobs import ID as JOB_ID, TunnelJobs
from panel_common import EXISTING_NAME, Problem, number, unit
from service_checks import HOST, PEER_PATH
from paired import ROUTE as PAIR_ROUTE, LIMIT as PAIR_LIMIT

STATIC = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/dns-check.py": ("dns-check.py", "text/plain; charset=utf-8"),
    **{
        f"/{name}.js": (f"{name}.js", "text/javascript; charset=utf-8")
        for name in ("app", "ui", "relays", "updates", "gaming-dns", "game-vpn", "xray", "service-checks", "workspace", "comparison", "continuity", "path-watch", "paired")
    },
}
FONTS = {f"/fonts/{name}.woff2" for name in ("vazirmatn", "jetbrains-mono")}
MAX_PAYLOAD = 512 * 1024
COOKIE = "paqet_session"
SESSION_LIFETIME = 8 * 60 * 60
MAX_SESSIONS = 100
LOGIN_WINDOW = 60
MAX_LOGIN_FAILURES = 8
TUNNEL_ROUTE = re.compile(rf"/api/tunnels/({EXISTING_NAME})/([a-z-]+)")
JOB_OPERATIONS = {"action", "tune", "config", "forwards", "network", "stability"}
ARCHIVE_ROUTE = re.compile(rf"/api/archives/({EXISTING_NAME})/restore")


class Sessions:
    def __init__(self, token: str):
        self.token_hash = self.digest(token)
        self.lock = Lock()
        self.active: dict[str, float] = {}
        self.failures: list[float] = []

    @staticmethod
    def digest(token: str) -> bytes:
        return hashlib.sha256(token.encode()).digest()

    def authenticated(self, session: str) -> bool:
        return self.active.get(session, 0) > time.monotonic()

    def revoke(self, session: str) -> None:
        with self.lock:
            self.active.pop(session, None)

    def can_attempt(self) -> bool:
        cutoff = time.monotonic() - LOGIN_WINDOW
        self.failures = [failure for failure in self.failures if failure > cutoff]
        return len(self.failures) < MAX_LOGIN_FAILURES

    def authenticate(self, token: object) -> str | None:
        if not isinstance(token, str) or not hmac.compare_digest(
            self.digest(token), self.token_hash
        ):
            self.failures.append(time.monotonic())
            return None
        return self.issue()

    def issue(self):
        with self.lock:
            now = time.monotonic()
            self.active = {
                session: expiry for session, expiry in self.active.items() if expiry > now
            }
            if len(self.active) >= MAX_SESSIONS:
                self.active.pop(next(iter(self.active)))
            session = secrets.token_urlsafe(32)
            self.active[session] = now + SESSION_LIFETIME
            return session

    @staticmethod
    def cookie(session: str = "", *, secure=False) -> str:
        age = SESSION_LIFETIME if session else 0
        return f"{COOKIE}={session}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}" + ("; Secure" if secure else "")


def accepted_host(host: str | None, public_http: bool) -> bool:
    match = re.fullmatch(r"([a-z0-9.]+):([0-9]{1,5})", host or "")
    if not match or not 1 <= int(match[2]) <= 65535:
        return False

    address = match[1]
    if address in ("127.0.0.1", "localhost"):
        return True
    if public_http:
        try:
            ipaddress.IPv4Address(address)
        except ValueError:
            return False
        return True
    return False


def trusted_proxy_origin(value):
    """Only trust HTTPS via loopback for one explicitly configured browser origin."""
    if not value:
        return ""
    origin = urlsplit(value)
    if (origin.scheme != "https" or not origin.hostname or not HOST.fullmatch(origin.hostname)
            or origin.username is not None or origin.password is not None or origin.path
            or origin.query or origin.fragment or origin.netloc != origin.netloc.lower()
            or origin.port == 0 or value != "https://" + origin.netloc):
        raise ValueError("PAQET_PROXY_ORIGIN must be an HTTPS origin without a trailing slash")
    return value


class PanelServer(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, *args, **kwargs):
        self.slots = BoundedSemaphore(32)
        self.jobs = TunnelJobs()
        self.writes = Lock()
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address


class Panel(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    @property
    def manager(self):
        return self.server.manager

    def send_data(self, status, data, content_type, *, cookie=None, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def answer(self, status, data, *, cookie=None):
        self.send_data(
            status,
            json.dumps(data).encode(),
            "application/json; charset=utf-8",
            cookie=cookie,
        )

    def error(self, status, message):
        self.answer(status, {"error": message})

    def session(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        return cookies[COOKIE].value if COOKIE in cookies else ""

    def authenticated(self):
        return self.manager.demo or self.server.sessions.authenticated(self.session())

    def payload(self):
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_content_type() != "application/json"
            or self.headers.get("Transfer-Encoding") is not None
            or len(lengths) != 1
        ):
            raise Problem("درخواست JSON معتبر نیست.")
        size = number(lengths[0], 2, MAX_PAYLOAD, "اندازه درخواست")
        body = self.rfile.read(size)
        if len(body) != size:
            raise Problem("بدنهٔ درخواست کامل نیست.")
        data = json.loads(body)
        if not isinstance(data, dict):
            raise Problem("ساختار درخواست معتبر نیست.")
        return data

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def handle_request(self, method):
        try:
            host = self.headers.get("Host")
            path = urlsplit(self.path).path
            if path == PAIR_ROUTE:
                if (
                    method != "POST" or self.client_address[0] != "127.0.0.1" or host != "127.0.0.1"
                    or self.headers.get("Origin") is not None or not hasattr(self.server, "paired")
                    or number(self.headers.get("Content-Length"), 2, MAX_PAYLOAD, "اندازه") > PAIR_LIMIT
                ):
                    return self.error(403, "ارتباط خصوصی لازم است.")
                packet = self.payload()
                if not self.server.writes.acquire(blocking=False):
                    return self.error(409, "پنل مشغول است.")
                try:
                    result = self.server.paired.receive(packet)
                finally:
                    self.server.writes.release()
                return self.answer(200, result)
            if path == PEER_PATH:
                return self.peer_request(method)
            origin = getattr(self.server, "proxy_origin", "")
            self.secure = bool(origin and self.client_address[0] == "127.0.0.1" and host == origin[8:])
            if not self.secure and not accepted_host(host, self.server.public_http):
                self.error(403, "میزبان درخواست مجاز نیست. برای پراکسی HTTPS مبدأ پنل را تنظیم کنید.")
                return
            expected = origin if self.secure else f"http://{host}"
            if method == "POST" and self.headers.get("Origin") != expected:
                self.error(403, "مبدأ درخواست با نشانی پنل یکسان نیست.")
                return
            # Keep mutations serialized, but allow status polling while a service restarts.
            route = TUNNEL_ROUTE.fullmatch(path)
            if method == "POST" and not (route and route[2] in JOB_OPERATIONS):
                with self.server.writes:
                    self.dispatch(method, path, host)
            else:
                self.dispatch(method, path, host)
        except Problem as error:
            self.error(400, str(error))
        except (ValueError, RecursionError):
            self.error(400, "دادهٔ درخواست معتبر نیست.")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except subprocess.TimeoutExpired:
            self.error(504, "مهلت پاسخ سرویس سیستم تمام شد. وضعیت و گزارش تونل را بررسی کنید.")
        except (OSError, subprocess.SubprocessError):
            logging.exception("Panel operation failed")
            self.error(503, "ارتباط با سرویس سیستم ناموفق بود.")

        except Exception:
            trace = secrets.token_hex(6)
            logging.exception("Unexpected panel failure %s", trace)
            self.error(500, "خطای داخلی پنل. شناسهٔ گزارش " + trace)

    def peer_request(self, method):
        service = getattr(self.server, "service_checks", None)
        if (self.client_address[0] != "127.0.0.1" or self.headers.get("Host") != "127.0.0.1"
                or self.headers.get("Origin") is not None or service is None
                or service.demo or not service.allows(self.headers.get("Authorization", ""))):
            return self.error(403, "اتصال خصوصی پنل پذیرفته نشد.")
        if method == "POST":
            return self.answer(200, {"id": service.start(include_peer=False, source="peer")})
        query = urlsplit(self.path).query
        run = re.fullmatch(r"run=([a-f0-9]{16})", query)
        if query and not run:
            return self.error(400, "شناسهٔ آزمون معتبر نیست.")
        return self.answer(200, service.observation(run[1] if run else ""))

    def service_checks(self, _host):
        return self.answer(200, self.server.service_checks.view())

    def change_service_checks(self, _host):
        return self.answer(200, self.server.service_checks.change(self.payload()))

    def dispatch(self, method, path, host):
        if method == "GET":
            if path in STATIC_FILES:
                filename, mime = STATIC_FILES[path]
                self.send_data(200, (STATIC / filename).read_bytes(), mime)
                return
            if path in FONTS:
                self.send_data(
                    200,
                    (STATIC / path.lstrip("/")).read_bytes(),
                    "font/woff2",
                    cache="public, max-age=2592000, immutable",
                )
                return
            if path == "/api/session":
                self.answer(
                    200,
                    {
                        "authenticated": self.authenticated(),
                        "demo": self.manager.demo,
                        "features": {"receiver_acme": True, "self_update": True},
                    },
                )
                return
        if method == "POST" and path == "/api/login":
            self.login()
            return
        if path.startswith("/api/") and not self.authenticated():
            self.error(401, "ابتدا وارد پنل شوید.")
            return

        if method == "GET" and (job := re.fullmatch(rf"/api/tunnel-jobs/({JOB_ID})", path)):
            return self.answer(200, self.server.jobs.get(job[1]))
        if route := API_ROUTES.get((method, path)):
            route(self, host)
            return
        if match := TUNNEL_ROUTE.fullmatch(path):
            name, operation = match.groups()
            if operation in TUNNEL_OPERATIONS:
                self.tunnel_request(method, name, operation, host)
                return
        if method == "POST" and (match := ARCHIVE_ROUTE.fullmatch(path)):
            name = match[1]
            self.manager.unarchive(name)
            logging.info("Restored archived tunnel: %s", unit(name))
            self.answer(200, {})
            return
        self.error(404, "این مسیر پیدا نشد.")

    def login(self):
        if self.manager.demo:
            self.answer(200, {})
            return
        sessions = self.server.sessions
        if not sessions.can_attempt():
            self.error(429, "تعداد تلاش زیاد است. یک دقیقه صبر کنید.")
            return
        session = sessions.authenticate(self.payload().get("token"))
        if session is None:
            self.error(401, "توکن ورود معتبر نیست.")
            return
        self.answer(200, {}, cookie=sessions.cookie(session, secure=self.secure))

    def logout(self, _host):
        sessions = self.server.sessions
        sessions.revoke(self.session())
        self.answer(200, {}, cookie=sessions.cookie(secure=self.secure))

    def view_updates(self, _host):
        self.answer(200, self.server.updates.view())

    def update_panel(self, _host):
        updates = self.server.updates
        data = self.payload()
        match data.get("action"):
            case "check":
                updates.start_check(install=False)
            case "check-and-install":
                updates.start_check(install=True)
            case "apply":
                updates.apply(data.get("revision"))
            case _:
                raise Problem("عملیات به‌روزرسانی معتبر نیست.")
        self.answer(202, updates.view())

    def backup_view(self, _host):
        return self.answer(200, self.server.backups.view())

    def backup_change(self, _host):
        return self.answer(200, self.server.backups.command(self.payload()))

    def paired_view(self, _host):
        return self.answer(200, self.server.paired.view())

    def paired_change(self, _host):
        return self.answer(200, self.server.paired.command(self.payload()))

    def watch_change(self, _host):
        data = self.payload()
        self.answer(200, self.server.watch.change(data.get("name"), data))

    def overview(self, _host):
        self.answer(
            200,
            {
                **self.manager.health(),
                "watches": self.server.watch.view() if hasattr(self.server, "watch") else {},
                "jobs": self.server.jobs.recent(),
                "checks": self.server.service_checks.overview_counts(),
                "quic": bool(self.server.relay.quic) or self.manager.demo,
            },
        )

    def game_catalog(self, _host):
        from dns_catalog import game_catalog

        self.answer(200, game_catalog())

    def view_vpn(self, _host):
        self.answer(200, self.server.game_vpn.view())

    def change_vpn(self, _host):
        data = self.payload()
        gateway = self.server.game_vpn
        match data.get("action"):
            case "gateway":
                result = gateway.gateway(data)
            case "gateway-stop":
                result = gateway.stop_gateway()
            case "pairing-file":
                result = gateway.gateway_file()
            case "ingress":
                result = gateway.ingress(data)
            case "disconnect":
                result = gateway.disconnect()
            case "client":
                result = gateway.issue_client(data)
            case "revoke":
                result = gateway.revoke_client(data.get("id"))
            case _:
                raise Problem("عملیات VPN بازی معتبر نیست.")
        self.answer(200, result)

    def view_gaming_dns(self, host):
        service = self.server.gaming_dns
        report = service.call("view")
        settings = report["settings"]
        if settings.get("mode") != "origin" and not (
            settings["bind"] and settings["address"]
        ):
            report["suggestions"] = service.call("suggest", host.rsplit(":", 1)[0])
        report["tunnels"] = [
            row["name"]
            for row in self.manager.inventory()
            if row["role"] == "client" and row["state"] == "active"
        ]
        self.answer(200, report)

    def dns_support_report(self, service):
        report = service.call("support_report")
        report["tunnels"] = self.manager.inventory()
        patterns = (
            "message too large",
            "timeout",
            "connection refused",
            "permission denied",
            "no route to host",
            "connection reset",
            "failed",
            "error",
        )
        for row in report["tunnels"]:
            try:
                lines = self.manager.logs(row["name"]).lower().splitlines()
            except (OSError, Problem, subprocess.SubprocessError) as error:
                row["recent_journal"] = {"unavailable": type(error).__name__}
                continue
            row["recent_journal"] = {
                "lines_examined": len(lines),
                "matches": {
                    pattern: sum(pattern in line for line in lines)
                    for pattern in patterns
                },
            }
        return report

    def change_gaming_dns(self, _host):
        data = self.payload()
        service = self.server.gaming_dns
        match data.get("action"):
            case "settings":
                result = self.manager.apply_gaming_dns(service, data)
            case "support-report":
                result = self.dns_support_report(service)
            case "inspect-dns":
                result = service.call(
                    "inspect_dns", data.get("host"), data.get("kind", "A"), data.get("customer")
                )
            case "clear-cache":
                result = service.call("clear_cache")
            case "check":
                result = service.call("check", data.get("upstream"))
            case "profile":
                result = service.call("profile")
            case "certificate":
                result = service.call("certificate", data.get("domain"))
            case "activation-check":
                result = service.call(
                    "activation_check", data.get("domain"), data.get("address")
                )
            case "site-save" | "site-remove":
                result = service.call("change_site", data)
            case "diagnose-site":
                result = service.call("diagnose_site", data.get("host"))
            case "test-site":
                result = service.call("test_site", data.get("host"))
            case "activation-link":
                result = service.call("activation_link", data.get("id"))
            case (
                "policy-preview"
                | "policy-save"
                | "policy-rollback"
                | "backup"
                | "verify"
                | "restore"
                | "node-key"
                | "node-stop"
                | "node-pair"
                | "evidence"
            ):
                result = service.call("operation", data)
            case "save" | "toggle" | "delete" | "revoke":
                result = service.call("customer", data)
            case _:
                raise Problem("عملیات DNS معتبر نیست.")
        self.answer(200, result)

    def resume(self, _host):
        from continuity import operate
        self.answer(200, operate(self.manager, self.payload() if self.command == "POST" else None))

    def view_relays(self, _host):
        self.answer(200, self.server.relay.call("view"))

    def create_xray_profiles(self, _host):
        from xray_config import make_profiles

        data = self.payload()
        try:
            bundle = make_profiles(data)
        except ValueError as error:
            raise Problem(str(error)) from error
        self.answer(201, bundle)

    def quick_tunnel(self, _host):
        from quick_tunnel import operate
        if self.manager.demo:
            return self.answer(200, {"state": "demo", "host": "", "origin": False})
        action = self.payload().get("action") if self.command == "POST" else "status"
        self.answer(200, operate(action))

    def view_xray_service(self, _host):
        self.answer(200, self.server.xray_service.view())

    def change_xray_service(self, _host):
        data = self.payload()
        try:
            result = self.server.xray_service.operation(data)
        except ValueError as error:
            raise Problem(str(error)) from error
        self.answer(202 if data.get("action") == "start" else 200, result)

    def change_relay(self, _host):
        relay = self.server.relay
        data = self.payload()
        match data.get("action"):
            case "save" if data.get("issue_certificate") is True:
                result = relay.call("save_with_certificate", data)
            case ("save" | "remove") as action:
                result = relay.call("change", action, data)
            case "select":
                result = relay.call("select", data.get("name"), data.get("route"))
            case "compare":
                result = relay.call("start_comparison", data.get("name"))
            case "profile":
                result = relay.call("peer", data.get("name"))
            case _:
                raise Problem("عملیات مسیر معتبر نیست.")
        self.answer(
            202 if result and result.get("certificate_pending") else 200, result or {}
        )

    def recovery(self, _host):
        from recovery import recover

        self.answer(200, recover(self.manager, self.payload()))

    def host_report(self, _host):
        self.answer(200, host_report(self.manager.demo))

    def archives(self, _host):
        self.answer(200, {"names": self.manager.archives()})

    def view_hosts(self, _host):
        self.answer(200, {"hosts": self.manager.hosts()})

    def change_hosts(self, _host):
        self.answer(200, {"hosts": self.manager.change_hosts(self.payload())})

    def set_region(self, _host):
        self.manager.set_region(self.payload().get("region"))
        self.answer(200, {})

    def preview_tunnel(self, _host):
        self.answer(200, self.manager.create(self.payload(), preview=True))

    def create_tunnel(self, _host):
        tunnel = self.manager.create(self.payload())
        logging.info("Provisioned %s", unit(tunnel["name"]))
        self.answer(201, tunnel)

    def replace_forwards(self, name, request):
        current = self.manager.full_config(name)
        config = self.manager.parse_configuration(current["yaml"])
        if config.get("role") != "client":
            raise Problem("انتقال پورت روی کلاینت تعریف می‌شود.")
        rules = request.get("rules")
        if not isinstance(rules, list) or len(rules) > 256:
            raise Problem("قوانین انتقال معتبر نیستند.")
        config["forward"] = rules
        self.manager.replace_config(
            name,
            {
                "revision": request.get("revision"),
                "yaml": yaml.safe_dump(config, sort_keys=False),
            },
        )

    def tunnel_request(self, method, name, operation, host):
        manager = self.manager
        if method == "POST" and operation in JOB_OPERATIONS:
            data = self.payload()
            def apply():
                if operation not in DIRECT_TUNNEL_OPERATIONS and name not in manager.names():
                    raise Problem("تونل پیدا نشد.")
                if operation == "action":
                    return manager.action(name, data.get("action"))
                if operation == "tune":
                    return manager.tune(name, data)
                if operation == "config":
                    return manager.replace_config(name, data)
                if operation == "forwards":
                    return self.replace_forwards(name, data)
                if operation == "network":
                    return manager.refresh_network(name)
                return manager.stability_profile(name, data)

            if "request_id" in data:
                key = data.pop("request_id")
                def run_job():
                    with self.server.writes:
                        return apply()
                return self.answer(202, self.server.jobs.submit(key, name, operation, data, run_job))
            with self.server.writes:
                result = apply()
            return self.answer(200, result or {})
        if operation not in DIRECT_TUNNEL_OPERATIONS and name not in manager.names():
            self.error(404, "تونل پیدا نشد.")
            return
        match method, operation:
            case "GET", "watch-report":
                self.answer(200, self.server.watch.report(name))
            case "GET", "config":
                self.answer(200, manager.full_config(name))
            case "GET", "tune":
                self.answer(200, manager.tuning(name))
            case _, "history":
                changes = self.payload() if method == "POST" else None
                self.answer(200, manager.operations.config_view(name, changes))
            case "POST", "rotation":
                self.answer(201, manager.operations.rotation(name, self.payload()))
            case _, "stability":
                changes = self.payload() if method == "POST" else None
                self.answer(200, manager.stability_profile(name, changes))
            case "POST", "core-probe":
                self.payload()
                self.answer(200, manager.probe_core(name))
            case "GET", "preflight":
                self.answer(200, manager.operations.preflight(name))
            case "GET", "diagnostic":
                self.answer(200, manager.operations.diagnostic(name))
            case _, "capture":
                action = self.payload().get("action", "") if method == "POST" else None
                self.answer(200, manager.operations.diagnostic_capture(name, action))
            case "GET", "pair":
                self.answer(200, manager.operations.peer_profile(name, host))
            case "GET", "logs":
                self.answer(200, manager.log_report(name))
            case "POST", "probe":
                self.answer(
                    200, manager.probe_forward(name, self.payload().get("listen"))
                )
            case "GET", "diagnose":
                self.answer(200, manager.diagnose(name))
            case "POST", "archive":
                manager.archive(name, self.payload().get("confirmation"))
                logging.info("Archived tunnel: %s", unit(name))
                self.answer(200, {})
            case "POST", "restore":
                manager.restore(name)
                self.answer(200, {})
            case _:
                self.error(405, "روش درخواست مجاز نیست.")


API_ROUTES = {
    ("GET", "/api/scheduled"): Panel.backup_view,
    ("POST", "/api/scheduled"): Panel.backup_change,
    ("GET", "/api/paired"): Panel.paired_view,
    ("POST", "/api/paired"): Panel.paired_change,
    ("POST", "/api/path-watch"): Panel.watch_change,
    ("POST", "/api/logout"): Panel.logout,
    ("GET", "/api/service-checks"): Panel.service_checks,
    ("POST", "/api/service-checks"): Panel.change_service_checks,
    ("GET", "/api/updates"): Panel.view_updates,
    ("POST", "/api/updates"): Panel.update_panel,
    ("GET", "/api/overview"): Panel.overview,
    ("GET", "/api/game-catalog"): Panel.game_catalog,
    ("GET", "/api/game-vpn"): Panel.view_vpn,
    ("POST", "/api/game-vpn"): Panel.change_vpn,
    ("GET", "/api/gaming-dns"): Panel.view_gaming_dns,
    ("POST", "/api/gaming-dns"): Panel.change_gaming_dns,
    ("GET", "/api/resume"): Panel.resume,
    ("POST", "/api/resume"): Panel.resume,
    ("GET", "/api/relays"): Panel.view_relays,
    ("POST", "/api/relays"): Panel.change_relay,
    ("POST", "/api/xray-profiles"): Panel.create_xray_profiles,
    ("GET", "/api/xray-connector"): Panel.quick_tunnel,
    ("POST", "/api/xray-connector"): Panel.quick_tunnel,
    ("GET", "/api/quick-tunnel"): Panel.quick_tunnel,
    ("POST", "/api/quick-tunnel"): Panel.quick_tunnel,
    ("GET", "/api/xray-service"): Panel.view_xray_service,
    ("POST", "/api/xray-service"): Panel.change_xray_service,
    ("POST", "/api/recovery"): Panel.recovery,
    ("GET", "/api/host-report"): Panel.host_report,
    ("GET", "/api/archives"): Panel.archives,
    ("GET", "/api/hosts"): Panel.view_hosts,
    ("POST", "/api/hosts"): Panel.change_hosts,
    ("POST", "/api/region"): Panel.set_region,
    ("POST", "/api/tunnels/preview"): Panel.preview_tunnel,
    ("POST", "/api/tunnels"): Panel.create_tunnel,
}
DIRECT_TUNNEL_OPERATIONS = {
    "watch-report",
    "config",
    "forwards",
    "pair",
    "restore",
    "history",
    "diagnostic",
    "capture",
    "core-probe",
}
TUNNEL_OPERATIONS = DIRECT_TUNNEL_OPERATIONS | {
    "logs",
    "action",
    "tune",
    "diagnose",
    "archive",
    "network",
    "probe",
    "rotation",
    "preflight",
    "stability",
}
