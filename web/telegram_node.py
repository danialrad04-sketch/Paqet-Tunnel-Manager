"""Private loopback adapter for the Telegram worker and SSH remote forwarding."""

import hmac
import http.client
import json
import logging
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from panel_common import Problem
from panel_http import COOKIE, MAX_PAYLOAD

LOGGER = logging.getLogger(__name__)


class NodeHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def bridge(self):
        node = self.server
        path = self.path.removeprefix("/bridge")
        if (
            not node.admin_key
            or not hmac.compare_digest(
                self.headers.get("Authorization", "").encode(),
                ("Bearer " + node.admin_key).encode(),
            )
            or self.headers.get("Origin") is not None
            or not path.startswith("/")
            or path.startswith("//")
            or path in ("/api/login", "/api/logout")
        ):
            return self.send_error(403)
        try:
            sizes = self.headers.get_all("Content-Length", [])
            size = int(sizes[0]) if len(sizes) == 1 else 0
            if (
                len(sizes) > 1
                or self.headers.get("Transfer-Encoding")
                or not 0 <= size <= MAX_PAYLOAD
            ):
                return self.send_error(400)
            body = self.rfile.read(size) if size else None
            sessions = node.panel.sessions
            if not sessions.authenticated(node.bridge_session):
                node.bridge_session = sessions.issue()
            port = node.panel.server_port
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=100)
            try:
                connection.request(
                    self.command,
                    path,
                    body=body,
                    headers={
                        "Cookie": f"{COOKIE}={node.bridge_session}",
                        "Origin": f"http://127.0.0.1:{port}",
                        "Content-Type": "application/json",
                    },
                )
                response = connection.getresponse()
                content = response.read(8 * 1024**2 + 1)
                if len(content) > 8 * 1024**2:
                    return self.send_error(502)
                self.send_response(response.status)
                self.send_header(
                    "Content-Type",
                    response.getheader("Content-Type", "application/octet-stream"),
                )
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            finally:
                connection.close()
        except (ValueError, http.client.HTTPException, OSError):
            self.send_error(502)

    def do_GET(self):
        if self.path.startswith("/bridge/"):
            return self.bridge()
        self.send_error(404)

    def do_POST(self):
        self.connection.settimeout(4)
        if self.path.startswith("/bridge/"):
            return self.bridge()
        if self.path != "/node" or self.headers.get("Origin") is not None:
            return self.send_error(404)
        if not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(),
            ("Bearer " + self.server.key).encode(),
        ):
            return self.send_error(403)
        try:
            sizes = self.headers.get_all("Content-Length", [])
            if (
                len(sizes) != 1
                or self.headers.get("Transfer-Encoding")
                or self.headers.get_content_type() != "application/json"
                or not 1 <= int(sizes[0]) <= 4096
            ):
                raise ValueError()
            data = json.loads(self.rfile.read(int(sizes[0])))
            result = self.dispatch(data)
        except (ValueError, KeyError, TypeError, RecursionError, Problem):
            return self.send_error(400)
        except OSError:
            return self.send_error(503)
        self.send_response(200)
        body = json.dumps(result).encode()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self, data):
        if not isinstance(data, dict):
            raise TypeError()
        panel = self.server.panel
        dns = panel.gaming_dns
        operation = data["operation"]
        if operation == "health":
            rows = panel.manager.inventory()
            watches = panel.watch.view() if hasattr(panel, "watch") else {}

            def status(row):
                name = row["name"]
                watch = watches.get(name, {})
                result = {"name": name, "state": row["state"]}
                if watch.get("alert") in ("weak", "down"):
                    result["path"] = watch["alert"]
                return result

            return {
                "tunnels": [status(row) for row in rows],
                **(
                    dns.call("store_status")
                    if self.server.scope == "sales"
                    else {"slots": 0}
                ),
            }
        if self.server.scope != "sales":
            raise ValueError()
        if operation == "issue":
            return dns.call("store_change", data["order"], "save", data)
        if operation == "suspend":
            return dns.call("store_change", data["order"], "suspend", {})
        if operation == "subscription":
            return dns.call("store_status", data["order"])
        raise ValueError()


class LoopbackServer(ThreadingHTTPServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(8)
        return connection, address


def start_node(panel, config):
    if not config.exists():
        return None
    try:
        if config.stat().st_mode & 0o077:
            raise ValueError()
        settings = json.loads(config.read_bytes())
        key, scope = settings["key"], settings["scope"]
        if not re.fullmatch(r"[0-9a-f]{64}", key) or scope not in ("monitor", "sales"):
            raise ValueError()
        admin_key = settings.get("admin_key", "")
        if admin_key and (
            not re.fullmatch(r"[0-9a-f]{64}", admin_key) or admin_key == key
        ):
            raise ValueError()
        node = LoopbackServer(("127.0.0.1", settings.get("port", 8766)), NodeHandler)
    except (OSError, ValueError, KeyError, TypeError):
        LOGGER.error(
            "Telegram node disabled: check telegram-node.json permissions, settings and port"
        )
        return None
    node.panel, node.scope, node.key = panel, scope, key
    node.admin_key, node.bridge_session = admin_key, ""
    Thread(target=node.serve_forever, daemon=True, name="telegram-node").start()
    return node
