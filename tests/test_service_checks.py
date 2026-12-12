"""Access checks with a real PasarGuard HTTP contract fixture and two isolated panels."""

import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import dns.message
import dns.rcode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from panel_common import Problem
from panel_http import Panel, PanelServer, Sessions
from service_checks import PEER_PATH, ServiceChecks, check, endpoint


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"status":"ok"}'
        self.send_response(200 if self.path == "/health" else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class ServiceChecksTest(unittest.TestCase):
    def server(self, cls, handler):
        server = cls(("127.0.0.1", 0), handler)
        work = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.01}
        )
        work.start()
        self.addCleanup(lambda: (server.shutdown(), work.join(), server.server_close()))
        return server

    def request(self, server, method, path, headers=None):
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            client.request(method, path, headers=headers or {})
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    def test_local_and_remote_pasarguard_snapshot_via_scoped_key(self):
        health = self.server(HTTPServer, Health)
        remote = self.server(PanelServer, Panel)
        remote.public_http = False
        remote.manager = SimpleNamespace(demo=False)
        remote.sessions = Sessions("separate-panel-admin-credential")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        remote.service_checks = ServiceChecks(directory / "remote.json")
        origin = f"http://127.0.0.1:{health.server_port}"
        remote.service_checks.change({"action": "save", "pasarguard": origin})
        key = remote.service_checks.change({"action": "rotate"})["key"]
        headers = {"Host": "127.0.0.1", "Authorization": "Bearer " + key}
        self.assertEqual(
            self.request(remote, "GET", PEER_PATH, {"Host": "127.0.0.1"})[0], 403
        )
        self.assertEqual(
            self.request(
                remote, "POST", PEER_PATH, headers | {"Origin": "http://127.0.0.1"}
            )[0],
            403,
        )
        self.assertEqual(
            self.request(
                remote,
                "GET",
                "/api/service-checks",
                headers | {"Host": f"127.0.0.1:{remote.server_port}"},
            )[0],
            401,
        )
        local = ServiceChecks(directory / "local.json")
        local.change(
            {
                "action": "save",
                "pasarguard": origin,
                "peer_port": remote.server_port,
                "peer_key": key,
            }
        )
        self.assertNotIn(key, json.dumps(local.view()))
        local.start()
        for _attempt in range(100):
            if not local.view()["current"]["pending"]:
                break
            time.sleep(0.025)
        current = local.view()["current"]
        self.assertTrue(current["local"][0]["ok"])
        self.assertTrue(current["peer"]["ok"])
        self.assertEqual(current["peer"]["tests"][0]["stage"], "http")
        self.assertNotIn(key, (directory / "remote.json").read_text())
        self.assertTrue(ServiceChecks(directory / "local.json").view()["paired"])
        remote.service_checks.change({"action": "rotate"})
        self.assertEqual(self.request(remote, "GET", PEER_PATH, headers)[0], 403)

    def test_client_access_command_reports_real_connection_without_credentials(self):
        health = self.server(HTTPServer, Health)
        script = Path(__file__).resolve().parents[1] / "web/static/dns-check.py"
        endpoint = f"tcp://127.0.0.1:{health.server_port}"
        report = json.loads(
            subprocess.check_output(
                [sys.executable, "-B", str(script), "--endpoint", endpoint], timeout=6
            )
        )
        self.assertEqual(report["format"], "paqet-client-access-v1")
        self.assertEqual(report["target"], endpoint)
        self.assertTrue(report["ok"])

    def test_public_targets_and_dns_refused_are_distinct(self):
        with self.assertRaises(Problem):
            endpoint("http://192.168.1.1:8000", {"http", "https"})
        with self.assertRaises(Problem):
            endpoint("https://user@example.com/secret", {"https"})
        self.assertEqual(
            check("ingress", "tcp://127.0.0.1:1", "example.org")["stage"], "resolve"
        )
        response = dns.message.make_response(dns.message.make_query("example.org", "A"))
        response.set_rcode(dns.rcode.REFUSED)
        with patch(
            "service_checks.dns.query.udp_with_fallback", return_value=(response, False)
        ):
            result = check("dns", "dns://1.1.1.1:53", "example.org")
        self.assertEqual(result["status"], "REFUSED")
        self.assertFalse(result["ok"])
        self.assertIn("مجوز", result["detail"])

    def test_scheduled_failure_and_recovery_persist_across_restart(self):
        observations = iter((True, False, True))

        def probe(kind, target, _query):
            ok = next(observations)
            return {"kind": kind, "ok": ok, "target": target, "ms": 15 if ok else 2000}

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "checks.json"
            service = ServiceChecks(path, probe=probe)
            self.assertIsNone(service.schedule(100))
            service.change(
                {
                    "action": "save",
                    "ingress": "tcp://edge.example.org:443",
                    "interval": 60,
                }
            )
            for index in range(3):
                now = 100 + 60 * index
                self.assertIsNotNone(service.schedule(now))
                deadline = time.monotonic() + 2
                while (
                    service.view()["current"]["pending"] and time.monotonic() < deadline
                ):
                    time.sleep(0.01)
                self.assertIsNone(service.schedule(now + 59))
            loaded = ServiceChecks(path).view()
            self.assertEqual(loaded["settings"]["interval"], 60)
            self.assertEqual(loaded["monitor"]["samples"], 3)
            self.assertEqual(
                [row["ok"] for row in loaded["monitor"]["events"]], [True, False]
            )
            stats = loaded["monitor"]["series"][0]
            self.assertEqual(
                (stats["passed"], stats["samples"], stats["p95_ms"]), (2, 3, 15)
            )
            self.assertFalse(path.with_suffix(".history.json").stat().st_mode & 0o077)

    def test_monitor_runs_in_background_without_browser_request(self):
        with tempfile.TemporaryDirectory() as temporary:
            called = threading.Event()

            def probe(kind, target, _query):
                called.set()
                return {"kind": kind, "ok": True, "target": target, "ms": 7}

            service = ServiceChecks(Path(temporary) / "checks.json", probe=probe)
            service.change(
                {
                    "action": "save",
                    "ingress": "tcp://edge.example.org:443",
                    "interval": 300,
                }
            )
            service.start_monitor()
            try:
                self.assertTrue(called.wait(3))
                self.assertEqual(service.view()["current"]["source"], "scheduled")
                deadline = time.monotonic() + 2
                while service.view()["current"]["pending"] and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertFalse(service.view()["current"]["pending"])
            finally:
                service.stop_monitor()
