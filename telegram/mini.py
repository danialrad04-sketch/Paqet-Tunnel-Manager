"""Owner-only Telegram Mini App gateway for the two existing Paqet web panels."""

import hmac
import http.client
import json
import re
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

BOOT = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>ورود به پنل پکت</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<p id="status">در حال بررسی حساب مالک…</p><script src="/telegram/open.js"></script></html>"""
SCRIPT = """(async () => {
  const app = window.Telegram?.WebApp;
  try {
    if (!app?.initData) throw new Error();
    app.ready();
    const response = await fetch('/telegram/session', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({data:app.initData, node:location.pathname.split('/').pop()})});
    if (!response.ok) throw new Error();
    location.replace('/');
  } catch { document.querySelector('#status').textContent='ورود تأیید نشد. پنل را از داشبورد مالک در ربات باز کنید.'; }
})();"""
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "frame-ancestors https://web.telegram.org https://*.telegram.org; base-uri 'none'; form-action 'self'"
)


def signed_owner(raw, token, owner, now):
    if not isinstance(raw, str) or len(raw) > 8192:
        raise ValueError()
    items = parse_qsl(
        raw, keep_blank_values=True, strict_parsing=True, max_num_fields=40
    )
    values = dict(items)
    if len(values) != len(items):
        raise ValueError()
    signature = values.pop("hash", "")
    secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
    check = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    if not hmac.compare_digest(
        hmac.digest(secret, check.encode(), "sha256").hex(), signature
    ):
        raise ValueError()
    if (
        not 0 <= now - int(values["auth_date"]) <= 180
        or json.loads(values["user"])["id"] != owner
    ):
        raise ValueError()
    return signature


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(
        self, status, data=b"", mime="text/plain; charset=utf-8", cookie="", boot=False
    ):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            CSP.replace("script-src 'self'", "script-src 'self' https://telegram.org")
            if boot
            else CSP,
        )
        if cookie:
            self.send_header(
                "Set-Cookie",
                f"__Host-paqet={cookie}; Path=/; Secure; HttpOnly; SameSite=None; Partitioned",
            )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.handle_app()

    def do_POST(self):
        self.handle_app()

    def handle_app(self):
        server = self.server
        self.connection.settimeout(10)
        if (
            not self.path.startswith("/")
            or self.path.startswith("//")
            or self.headers.get("Host") != server.host
        ):
            return self.reply(403)
        path = urlsplit(self.path).path
        if self.command == "GET":
            if (
                path.startswith("/telegram/open/")
                and path.rsplit("/", 1)[-1] in server.allowed
            ):
                return self.reply(
                    200, BOOT.encode(), "text/html; charset=utf-8", boot=True
                )
            if path == "/telegram/open.js":
                return self.reply(200, SCRIPT.encode(), "text/javascript")
        body = None
        try:
            if self.command == "POST":
                if self.headers.get("Origin") != "https://" + server.host:
                    return self.reply(403)
                sizes = self.headers.get_all("Content-Length", [])
                limit = 16384 if path == "/telegram/session" else 512 * 1024
                if (
                    self.headers.get_content_type() != "application/json"
                    or self.headers.get("Transfer-Encoding")
                    or len(sizes) != 1
                    or not 0 < int(sizes[0]) <= limit
                ):
                    return self.reply(400)
                body = self.rfile.read(int(sizes[0]))
            now = time.time()
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            session = cookies["__Host-paqet"].value if "__Host-paqet" in cookies else ""
            with server.lock:
                server.sessions = {
                    key: val for key, val in server.sessions.items() if val[1] > now
                }
                server.used = {
                    key: exp for key, exp in server.used.items() if exp > now
                }
                if self.command == "POST" and path == "/telegram/session":
                    data = json.loads(body)
                    name = data["node"]
                    digest = signed_owner(
                        data["data"],
                        server.config["token"],
                        server.config["owner"],
                        now,
                    )
                    if name not in server.allowed or digest in server.used:
                        return self.reply(403)
                    session = secrets.token_urlsafe(32)
                    server.sessions[session] = (name, now + 900)
                    server.used[digest] = now + 181
                    return self.reply(200, b"{}", "application/json", session)
                if (
                    session not in server.sessions
                    or path.startswith("/telegram/")
                    or path == "/api/login"
                ):
                    return self.reply(403)
                if path == "/api/logout" and self.command == "POST":
                    del server.sessions[session]
                    return self.reply(
                        200, b"{}", "application/json", "expired; Max-Age=0"
                    )
                name = server.sessions[session][0]
            endpoint = server.config["nodes"][name]
            conn = http.client.HTTPConnection(
                "127.0.0.1", endpoint["port"], timeout=105
            )
            try:
                conn.request(
                    self.command,
                    "/bridge" + self.path,
                    body,
                    {
                        "Authorization": "Bearer " + endpoint["admin_key"],
                        "Content-Type": "application/json",
                    },
                )
                response = conn.getresponse()
                output = response.read(8 * 1024**2 + 1)
                if len(output) > 8 * 1024**2:
                    return self.reply(502)
                self.reply(
                    response.status,
                    output,
                    response.getheader("Content-Type", "application/octet-stream"),
                )
            finally:
                conn.close()
        except (ValueError, KeyError, TypeError, RecursionError):
            self.reply(403)
        except (http.client.HTTPException, OSError):
            self.reply(502)


def start(config):
    if not config.get("mini_url"):
        return None
    url = urlsplit(config["mini_url"])
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.path
        or url.query
        or url.fragment
    ):
        raise ValueError(
            "mini_url must be a dedicated HTTPS origin without a trailing slash"
        )
    allowed = {k for k, v in config["nodes"].items() if v.get("admin_key")}
    if not allowed or any(
        not re.fullmatch(r"[a-f0-9]{64}", config["nodes"][k]["admin_key"])
        or config["nodes"][k]["admin_key"] == config["nodes"][k]["key"]
        for k in allowed
    ):
        raise ValueError("Configure a separate owner bridge key")
    server = ThreadingHTTPServer(("127.0.0.1", config.get("mini_port", 8788)), Gateway)
    server.host, server.config, server.allowed = url.netloc, config, allowed
    server.lock, server.sessions, server.used = threading.Lock(), {}, {}
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
