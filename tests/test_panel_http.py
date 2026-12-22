"""Verify the panel's HTTP contract without modifying the host."""

import json
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from panel import Manager
from panel_http import Panel, PanelServer, Sessions
from verify_install import expected_assets, verify


class PanelHTTPTest(unittest.TestCase):
    def setUp(self):
        self.server = PanelServer(("127.0.0.1", 0), Panel)
        self.server.public_http = False
        self.server.manager = Manager(demo=True)
        self.server.manager.demo = False
        self.server.sessions = Sessions("test-token")
        self.base = f"127.0.0.1:{self.server.server_port}"
        self.worker = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}
        )
        self.worker.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def request(self, method, path, *, payload=None, headers=None):
        headers = {
            "Host": self.base,
            "Origin": f"http://{self.base}",
            **(headers or {}),
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        connection = HTTPConnection(self.base, timeout=2)
        try:
            connection.request(
                method, path, None if payload is None else json.dumps(payload), headers
            )
            response = connection.getresponse()
            body = response.read()
            if response.headers.get_content_type() == "application/json":
                body = json.loads(body)
            return response.status, response.headers, body
        finally:
            connection.close()

    def test_tunnel_receipt_survives_lost_response_without_replaying(self):
        manager = self.server.manager
        manager.demo = True
        path = "/api/tunnels/tehran-edge/"
        before = self.request("GET", path + "tune")[2]
        key = "a" * 32
        job = "/api/tunnel-jobs/" + key
        data = {"request_id": key, "revision": before["revision"], "mtu": 1251}
        started, release = threading.Event(), threading.Event()
        tune = manager.tune

        def slow(*args):
            started.set()
            release.wait(5)
            return tune(*args)

        with patch.object(manager, "tune", side_effect=slow) as save:
            try:
                self.assertEqual(self.request("POST", path + "tune", payload=data)[0], 202)
                self.assertTrue(started.wait(1))
                self.assertEqual(self.request("GET", job)[2]["status"], "running")
                self.assertEqual(self.request("GET", path + "logs")[2]["source"], "demo")
                self.assertEqual(self.request("POST", path + "tune", payload=data)[2]["status"], "running")
            finally:
                release.set()
            for _ in range(100):
                receipt = self.request("GET", job)[2]
                if receipt["status"] != "running":
                    break
                time.sleep(0.01)
            self.assertEqual(receipt["status"], "done", receipt)
            self.assertEqual(self.request("POST", path + "tune", payload=data)[2], receipt)
            self.assertEqual(self.request("POST", path + "tune", payload={**data, "mtu": 1270})[0], 400)
            save.assert_called_once()
        self.assertEqual(self.request("GET", path + "tune")[2]["mtu"], "1251")

    def test_authentication_origin_and_logout(self):
        status, _, info = self.request("GET", "/api/session")
        self.assertEqual(status, 200)
        self.assertFalse(info["authenticated"])
        self.assertEqual(self.request("GET", "/api/game-catalog")[0], 401)
        self.assertEqual(
            self.request("GET", "/", headers={"Host": "example.test:8765"})[0], 403
        )

        credentials = {"token": "test-token"}
        wrong_origin = {"Origin": "http://example.test:8765"}
        self.assertEqual(
            self.request(
                "POST", "/api/login", payload=credentials, headers=wrong_origin
            )[0],
            403,
        )
        status, headers, _ = self.request("POST", "/api/login", payload=credentials)
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly; SameSite=Strict", headers["Set-Cookie"])
        cookie = {"Cookie": headers["Set-Cookie"].split(";", 1)[0]}

        self.assertTrue(
            self.request("GET", "/api/session", headers=cookie)[2]["authenticated"]
        )
        self.assertEqual(
            self.request("GET", "/api/game-catalog", headers=cookie)[0], 200
        )
        status, headers, _ = self.request("POST", "/api/logout", headers=cookie)
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(
            self.request("GET", "/api/game-catalog", headers=cookie)[0], 401
        )

    def test_connector_authenticated_routes(self):
        path = "/api/xray-connector"
        self.assertEqual(self.request("GET", path)[0], 401)
        _, headers, _ = self.request("POST", "/api/login", payload={"token": "test-token"})
        cookie = {"Cookie": headers["Set-Cookie"].split(";", 1)[0]}
        with patch("quick_tunnel.operate", return_value={"state": "installing"}) as op:
            self.assertEqual(self.request("POST", path, payload={"action": "start"},
                                          headers=cookie)[2]["state"], "installing")
            op.assert_called_once_with("start")
            for endpoint in (path, "/api/quick-tunnel"):
                self.assertEqual(self.request("GET", endpoint, headers=cookie)[0], 200)
                op.assert_called_with("status")

    def test_malformed_body_and_login_limit(self):
        self.assertEqual(self.request("POST", "/api/login", payload=[])[0], 400)
        for _attempt in range(8):
            self.assertEqual(
                self.request("POST", "/api/login", payload={"token": "invalid"})[0], 401
            )
        self.assertEqual(
            self.request("POST", "/api/login", payload={"token": "test-token"})[0], 429
        )

    def test_xray_profiles_require_login_and_return_matching_private_downloads(self):
        endpoint = "/api/xray-profiles"
        request = {"nodes": ["edge.example.test", "2001:db8::4"],
                   "http_host": "gateway.example.test", "probe_url": "https://probe.example.test/health"}
        self.assertEqual(self.request("POST", endpoint, payload=request)[0], 401)
        _, headers, _ = self.request("POST", "/api/login", payload={"token": "test-token"})
        cookie = {"Cookie": headers["Set-Cookie"].split(";", 1)[0]}
        status, headers, bundle = self.request("POST", endpoint, payload=request, headers=cookie)
        self.assertEqual(status, 201)
        self.assertEqual(headers["Cache-Control"], "no-store")
        links = [urlsplit(link) for link in bundle["links"]]
        self.assertEqual([link.port for link in links], [25565, 24443, 25565, 24443])
        self.assertEqual(links[2].hostname, "2001:db8::4")
        self.assertEqual(bundle["client"]["routing"]["balancers"][0]["strategy"]["type"], "leastPing")
        for inbound, link in zip(bundle["receiver"]["inbounds"], links[:2], strict=True):
            settings = inbound["settings"]
            encryption = parse_qs(link.query)["encryption"][0]
            self.assertEqual(settings["clients"][0]["id"], link.username)
            self.assertEqual(encryption.split(".")[1], inbound["tag"])
            self.assertNotIn(settings["decryption"], json.dumps(bundle["client"]))
            self.assertNotIn(settings["decryption"], json.dumps(bundle["links"]))
        invalid = {**request, "native_port": 24443}
        self.assertEqual(self.request("POST", endpoint, payload=invalid, headers=cookie)[0], 400)
        duplicate = {**request, "nodes": ["EDGE.example.test.", "edge.example.test"]}
        self.assertEqual(self.request("POST", endpoint, payload=duplicate, headers=cookie)[0], 400)
        next_bundle = self.request("POST", endpoint, payload=request, headers=cookie)[2]
        self.assertNotEqual(urlsplit(next_bundle["links"][0]).username, links[0].username)

    def test_tunnel_route_and_module_assets(self):
        self.server.manager.demo = True
        status, _, result = self.request(
            "POST",
            "/api/tunnels",
            payload={
                "name": "integration",
                "role": "server",
                "port": 18443,
            },
        )
        self.assertEqual(status, 201, result)
        self.assertEqual(result["name"], "integration")
        self.assertEqual(self.request("GET", "/api/tunnels/integration/config")[0], 200)
        self.assertEqual(self.request("GET", "/api/tunnels/integration/action")[0], 405)
        self.assertEqual(self.request("GET", "/api/tunnels/missing/logs")[0], 404)

        status, _, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b'type="module" src="/app.js"', page)
        for name in ("app", "ui", "gaming-dns", "game-vpn", "relays", "updates", "xray"):
            with self.subTest(asset=name):
                status, headers, body = self.request("GET", f"/{name}.js")
                self.assertEqual(status, 200)
                self.assertEqual(headers.get_content_type(), "text/javascript")
                self.assertTrue(body)

    def test_installer_detects_mismatched_asset(self):
        assets = expected_assets()
        port = self.server.server_port
        verify(assets, port)
        script, media_type = assets["/ui.js"]
        assets["/ui.js"] = b" " + script[1:], media_type
        with self.assertRaisesRegex(ValueError, "served asset differs"):
            verify(assets, port)

    def test_session_expires_without_extending_lifetime(self):
        sessions = Sessions("test-token")
        with patch("panel_http.time.monotonic", return_value=100):
            key = sessions.authenticate("test-token")
            self.assertTrue(sessions.authenticated(key))
        with patch("panel_http.time.monotonic", return_value=100 + 8 * 60 * 60):
            self.assertFalse(sessions.authenticated(key))

    def test_explicit_https_proxy_origin_and_secure_session_cookie(self):
        self.server.proxy_origin = "https://panel.example.test"
        host = {"Host": "panel.example.test", "Origin": self.server.proxy_origin}
        response = self.request("POST", "/api/login", payload={"token": "test-token"}, headers=host)
        self.assertEqual(response[0], 200)
        cookie = response[1]["Set-Cookie"]
        self.assertIn("; Secure", cookie)
        self.assertEqual(self.request("POST", "/api/login", payload={"token": "test-token"},
                                     headers={**host, "Origin": "https://unrelated.example.test"})[0], 403)
        self.assertEqual(self.request("GET", "/", headers={"Host": "unrelated.example.test",
                                                           "X-Forwarded-Host": "panel.example.test"})[0], 403)
        self.assertEqual(self.request("GET", "/api/session", headers={**host, "Cookie": cookie.split(";")[0]})[2]["authenticated"], True)
