"""Exercise subscriber access, DNS wire replies and TLS hostname routing."""
import asyncio
import base64
from contextlib import suppress
from pathlib import Path
import re
import shutil
import socket
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_acme import generate_certificate
from test_relay import free_port, relay
import panel

try:
    import dns.message
    import dns.rrset
    import gaming_dns as gaming
except ImportError:
    gaming = None


@unittest.skipUnless(gaming, "dnspython is required")
class GamingDNSTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.loop = asyncio.get_running_loop()
        self.service = gaming.GamingDNS(Path(directory.name), self.loop)
        self.settings = {"enabled": True, "bind": "127.0.0.1", "address": "8.8.4.4", "upstream": "cloudflare",
                         "services": ["playstation"]}

    async def test_subscription_expiry_conflict_and_renewal(self):
        service = self.service
        service.state["settings"] = self.settings
        data = {"action": "save", "label": "Test", "addresses": ["8.8.8.8"], "days": "30"}
        with patch.object(gaming.time, "time", return_value=1000):
            saved = (await service.customer(data))["customers"][0]
            self.assertEqual(service.authorize("8.8.8.8"), saved["id"])
            self.assertIsNone(service.authorize("1.1.1.1"))
            with self.assertRaises(relay.p.Problem):
                await service.customer({**data, "label": "Conflicting"})
        with patch.object(gaming.time, "time", return_value=saved["expires"] + 100):
            self.assertIsNone(service.authorize("8.8.8.8"))
            result = await service.customer({**data, "id": saved["id"], "days": "15"})
            self.assertFalse(result["customers"][0]["expired"])
            await service.customer({"action": "toggle", "id": saved["id"]})
            self.assertIsNone(service.authorize("8.8.8.8"))

    async def test_quota_persists_across_restart_and_resets_explicitly(self):
        service = self.service
        service.state["settings"] = self.settings
        data = {"action": "save", "label": "Metered", "addresses": ["8.8.8.8"], "days": 7,
                "quota_bytes": 100, "access": ["doh", "https"]}
        key = (await service.customer(data))["customers"][0]["id"]
        service = gaming.GamingDNS(service.file.parent, self.loop)
        self.assertIsNone(service.authorize("8.8.8.8", channel="dns"))
        self.assertEqual(service.authorize("8.8.8.8", channel="doh"), key)
        self.assertTrue(service.consume_usage(key, "doh", 37, query=True))
        self.assertFalse(service.consume_usage(key, "https", 64))
        self.assertTrue(service.consume_usage(key, "https", 63))
        await service.stop()

        service = gaming.GamingDNS(service.file.parent, self.loop)
        self.assertIsNone(service.authorize("8.8.8.8", channel="doh"))
        renewed = (await service.customer({**data, "id": key, "days": 30}))["customers"][0]
        self.assertEqual(renewed["status"], "exhausted")
        self.assertEqual(renewed["usage"]["bytes"], 100)
        self.assertEqual(renewed["usage"]["queries"], 1)
        self.assertEqual(renewed["usage"]["remaining_bytes"], 0)
        reset = (await service.customer({**data, "id": key, "days": "", "reset_usage": True}))["customers"][0]
        self.assertEqual(reset["status"], "active")
        self.assertEqual(reset["usage"]["remaining_bytes"], 100)
        self.assertEqual(reset["expires"], renewed["expires"])
        await service.stop()
        service = gaming.GamingDNS(service.file.parent, self.loop)
        self.assertEqual(service.authorize("8.8.8.8", channel="doh"), key)
        self.assertEqual((await service.view())["customers"][0]["usage"]["bytes"], 0)

    async def test_unreadable_meter_blocks_finite_quota_and_preserves_legacy_access(self):
        service = self.service
        service.state["settings"] = self.settings
        for label, ip, limit in [("Metered", "8.8.8.8", 100), ("Unlimited", "1.1.1.1", None)]:
            await service.customer({"action": "save", "label": label, "addresses": [ip], "days": 7, "quota_bytes": limit})
        service.usage.path.write_text("invalid")
        with self.assertLogs("dns_subscribers", "WARNING"):
            service = gaming.GamingDNS(service.file.parent, self.loop)
        view = await service.view()
        self.assertTrue(view["accounting"]["error"])
        self.assertIsNone(service.authorize("8.8.8.8", channel="dns"))
        legacy = service.authorize("1.1.1.1", channel="dns")
        self.assertIsNotNone(legacy)
        self.assertTrue(service.consume_usage(legacy, "dns", 40))
        await service.stop()
        self.assertEqual(service.usage.path.read_text(), "invalid")

    async def test_subscriber_packages_and_direct_rule_are_respected(self):
        service = self.service
        service.state["settings"] = {**self.settings, "mode": "entry", "dns_path": "split", "link_port": 24553,
                                     "services": ["playstation", "steam"], "custom_https": True,
                                     "game_rules": [{"host": "voice.example.org", "port": 30000},
                                                    {"host": "id.playstation.com", "port": 30001}]}
        key = (await service.customer({"action": "save", "label": "Scoped", "addresses": ["8.8.8.8"], "days": 7,
                                       "packages": ["playstation"]}))["customers"][0]["id"]
        state = service.state
        settings = state["settings"]
        record = dns.rdatatype.A
        self.assertEqual(service.dns_path("id.playstation.com", record, settings, key), "rewrite")
        self.assertEqual((await service.inspect_dns("id.playstation.com", "A", key))["addresses"], ["8.8.4.4"])
        self.assertEqual(service.dns_path("store.steampowered.com", record, settings, key), "dns-direct")
        self.assertEqual(service.dns_path("voice.example.org", record, settings, key), "dns-direct")
        self.assertFalse(service.customer_game("voice.example.org", settings, key))
        state["policy"] = [["playstation", "direct", "exact", "id.playstation.com"]]
        self.assertEqual(service.dns_path("id.playstation.com", record, settings, key), "dns-direct")
        self.assertFalse(service.customer_game("id.playstation.com", settings, key))
        with self.assertRaises(gaming.p.Problem):
            await service.inspect_dns("id.playstation.com", "A", "unknown")
        self.assertEqual(service.import_snapshot(service.snapshot())["customers"][key]["packages"], ["playstation"])
        state["customers"][key]["packages"] = ["unknown"]
        with self.assertRaises(gaming.p.Problem):
            service.import_snapshot(service.snapshot())

    async def test_dns_over_udp_and_tcp(self):
        service, address = self.service, "127.0.0.1"
        service.dns_port, service.tls_port = free_port(), free_port()
        service.commit({"settings": self.settings, "customers": {
            "test": {"label": "Test", "addresses": [address], "expires": 4_000_000_000, "enabled": True}}})
        await service.start()
        self.addCleanup(service.close_listeners)
        health = (await service.view())["health"]
        listeners = {(item["protocol"], item["port"]): item["ready"] for item in health["listeners"]}
        self.assertEqual(listeners, {("udp", service.dns_port): True, ("tcp", service.dns_port): True,
                                     ("tcp", service.tls_port): True})
        query = dns.message.make_query("id.playstation.com", "A")
        payload = query.to_wire()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            await self.loop.sock_sendto(sock, payload, (address, service.dns_port))
            udp = await asyncio.wait_for(self.loop.sock_recv(sock, 1232), 1)
            answer = dns.message.from_wire(udp)
            self.assertEqual(answer.answer[0][0].address, self.settings["address"])

        reader, writer = await asyncio.open_connection(address, service.dns_port)
        try:
            packet = dns.message.make_query("id.playstation.com", "AAAA").to_wire()
            writer.write(len(packet).to_bytes(2, "big") + packet)
            await writer.drain()
            size = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), 1), "big")
            response = dns.message.from_wire(await asyncio.wait_for(reader.readexactly(size), 1))
            self.assertEqual(response.rcode(), dns.rcode.NOERROR)
            self.assertEqual(response.answer, [])
        finally:
            writer.close()
            await writer.wait_closed()

        usage = (await service.view())["customers"][0]["usage"]
        self.assertEqual(usage["channels"]["dns"], len(payload) + len(udp) + len(packet) + size)
        self.assertEqual(usage["queries"], 2)

        await service.customer({"action": "toggle", "id": "test"})
        reader, writer = await asyncio.open_connection(address, service.dns_port)
        try:
            self.assertEqual(await asyncio.wait_for(reader.read(1), 1), b"")
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_dns_fallback_cache_and_egress_filter(self):
        query = dns.message.make_query("id.playstation.com", "A")
        attempts = []

        async def upstream(message, provider):
            attempts.append(provider)
            if provider == "cloudflare":
                raise OSError("simulated timeout")
            reply = dns.message.make_response(message)
            reply.answer.append(dns.rrset.from_text("id.playstation.com.", 30, "IN", "CNAME", "edge.example.org."))
            reply.answer.append(dns.rrset.from_text("edge.example.org.", 30, "IN", "A", "8.8.8.8", "8.8.4.4", "10.0.0.1"))
            return reply

        self.service.query_tls = upstream
        self.assertEqual(await self.service.remote_ips("id.playstation.com", self.settings), ["8.8.8.8"])
        reply = await self.service.resolver(query, "cloudflare")
        self.assertEqual(reply.id, query.id)
        self.assertEqual(attempts, ["cloudflare", "quad9"])

    async def test_fragmented_tls_hello_matches_only_the_selected_service(self):
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = ssl.create_default_context().wrap_bio(incoming, outgoing, server_hostname="id.playstation.com")
        with self.assertRaises(ssl.SSLWantReadError):
            client.do_handshake()
        packet = outgoing.read()
        handshake = packet[5:]
        parts = [handshake[:20], handshake[20:]]
        fragmented = b"".join(packet[:3] + len(part).to_bytes(2, "big") + part for part in parts)
        reader = asyncio.StreamReader()
        reader.feed_data(fragmented)
        hostname, replay = await gaming.read_hello(reader)
        self.assertEqual(replay, fragmented)
        self.assertTrue(gaming.approved_host(hostname, ["playstation"]))
        self.assertFalse(gaming.approved_host(hostname, ["xbox"]))
        self.assertFalse(gaming.approved_host("playstation.com.example.org", ["playstation"]))

    async def test_gateway_only_relays_allowed_tls_to_a_resolved_address(self):
        def hello(hostname):
            incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
            client = ssl.create_default_context().wrap_bio(incoming, outgoing, server_hostname=hostname)
            with self.assertRaises(ssl.SSLWantReadError):
                client.do_handshake()
            return outgoing.read()

        allowed = hello("id.playstation.com")
        address = "127.0.0.1"
        service = self.service
        service.commit({"settings": self.settings, "customers": {
            "test": {"label": "Test", "addresses": [address], "expires": 4_000_000_000, "enabled": True}}})
        seen = []

        async def backend(reader, writer):
            try:
                seen.append(await reader.readexactly(len(allowed)))
                writer.write(b"response")
                await writer.drain()
            finally:
                writer.close()

        async def destinations(name, settings):
            self.assertEqual(name, "id.playstation.com")
            return ["8.8.8.8"]

        origin = await asyncio.start_server(backend, address, 0)
        gateway = await asyncio.start_server(service.gateway, address, 0)
        self.addCleanup(origin.close)
        self.addCleanup(gateway.close)
        service.remote_ips = destinations
        connect = asyncio.open_connection

        async def local_fixture(host, port, *args, **kwargs):
            self.assertEqual((host, port), ("8.8.8.8", 443))
            return await connect(address, origin.sockets[0].getsockname()[1])

        for packet, expected in ((hello("example.org"), b""), (allowed, b"response")):
            reader, writer = await connect(address, gateway.sockets[0].getsockname()[1])
            try:
                with patch.object(asyncio, "open_connection", side_effect=local_fixture):
                    writer.write(packet)
                    await writer.drain()
                    writer.write_eof()
                    self.assertEqual(await asyncio.wait_for(reader.read(), 1), expected)
            finally:
                writer.close()
                await writer.wait_closed()
        self.assertEqual(seen, [allowed])
        usage = (await service.view())["customers"][0]["usage"]
        self.assertEqual(usage["channels"]["https"], len(allowed) + len(b"response"))

    async def test_entry_routes_dns_and_https_to_authenticated_origin(self):
        address = "127.0.0.1"
        outside = self.service
        port = free_port()
        report = await outside.save_settings({"mode": "origin", "origin_port": port, "enabled": True,
                                              "services": ["playstation"]})
        self.addCleanup(outside.close_listeners)
        pair_key = (await outside.profile())["key"]
        self.assertNotIn(pair_key, str(report))
        inside = gaming.GamingDNS(outside.file.parent, self.loop, demo=True)
        inside.demo = False
        inside.state["settings"] = {**self.settings, "mode": "entry", "key": pair_key,
                                    "link_port": port, "log_sites": True}

        async def upstream(message, provider, **options):
            reply = dns.message.make_response(message)
            reply.answer.append(dns.rrset.from_text("example.org.", 30, "IN", "A", "9.9.9.9"))
            return reply

        outside.resolver = upstream
        self.assertEqual(await inside.link_catalog(inside.state["settings"]), ["playstation"])
        self.assertIsNone(await inside.link_catalog({**inside.state["settings"], "key": "b3" * 32}))
        wire = await inside.answer(dns.message.make_query("example.org", "A").to_wire(), "client")
        self.assertEqual(dns.message.from_wire(wire).answer[0][0].address, "9.9.9.9")
        self.assertEqual(inside.recent[0]["route"], "dns-tunnel")
        wire = await inside.answer(dns.message.make_query("id.playstation.com", "A").to_wire(), "client")
        self.assertEqual(dns.message.from_wire(wire).answer[0][0].address, inside.state["settings"]["address"])

        async def backend(reader, writer):
            try:
                host, _ = await gaming.read_hello(reader)
                writer.write(host.encode("ascii"))
                await writer.drain()
            finally:
                writer.close()

        destination = await asyncio.start_server(backend, address, 0)
        self.addCleanup(destination.close)

        async def dial(host, settings):
            self.assertIn(host, ("id.playstation.com", "custom.example.org"))
            return await asyncio.open_connection(address, destination.sockets[0].getsockname()[1])

        def hello(host):
            incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
            client = ssl.create_default_context().wrap_bio(incoming, outgoing, server_hostname=host)
            with self.assertRaises(ssl.SSLWantReadError):
                client.do_handshake()
            return outgoing.read()

        outside.dial_destination = dial
        with self.assertRaises(gaming.dns_link.DestinationUnavailable):
            await gaming.dns_link.open_tls(port, pair_key, hello("custom.example.org"), managed=True)
        outside.state["settings"]["custom_https"] = True
        for host, managed in (("id.playstation.com", False), ("custom.example.org", True)):
            reader, writer = await asyncio.wait_for(gaming.dns_link.open_tls(port, pair_key, hello(host), managed=managed), 2)
            try:
                writer.write_eof()
                self.assertEqual(await asyncio.wait_for(reader.read(), 2), host.encode("ascii"))
            finally:
                writer.close()
                await writer.wait_closed()

    async def test_activation_replaces_only_the_self_registered_address(self):
        service = self.service
        service.demo = True
        service.state["settings"] = {**self.settings, "activation_domain": "activate.example.org"}
        report = await service.customer({"action": "save", "label": "Test", "addresses": [], "days": "30", "plan": "monthly"})
        key = report["customers"][0]["id"]
        url = (await service.activation_link(key))["url"]
        token = url.rsplit("/", 1)[-1]
        self.assertNotIn(token, str(await service.view()))
        for index in (8, 9, 10):
            address = f"8.8.8.{index}"
            await service.enroll(token, address, True)
            self.assertEqual(service.authorize(address), key)
        self.assertIsNone(service.authorize("8.8.8.8"))
        with self.assertRaises(relay.p.Problem):
            await service.enroll(token, "8.8.8.11", True)
        await service.customer({"action": "toggle", "id": key})
        with self.assertRaises(relay.p.Problem):
            await service.enroll(token, "8.8.8.10", False)

    async def test_automatic_paqet_forward_is_reused_and_can_be_reverted(self):
        manager = panel.Manager(True)
        name = "tehran-edge"
        original = manager.full_config(name)["yaml"]
        port, rollback = manager.gaming_dns_forward(name, 24777)
        self.assertIn({"listen": f"127.0.0.1:{port}", "target": "127.0.0.1:24777", "protocol": "tcp"},
                      manager.full_config(name)["forwards"])
        self.assertEqual(manager.gaming_dns_forward(name, 24777), (port, None))
        manager.replace_config(name, rollback)
        self.assertEqual(manager.full_config(name)["yaml"], original)

    async def test_doh_is_limited_to_enrolled_clients(self):
        service, address = self.service, "127.0.0.1"
        service.demo = True
        service.commit({"settings": {**self.settings, "activation_domain": "activate.example.org"}, "customers": {
            "test": {"label": "Test", "addresses": [address], "expires": 4_000_000_000, "enabled": True}}})
        listener = await asyncio.start_server(service.activation, address, 0)
        self.addCleanup(listener.close)
        port = listener.sockets[0].getsockname()[1]
        payload = dns.message.make_query("id.playstation.com", "A").to_wire()
        encoded = base64.urlsafe_b64encode(payload).rstrip(b"=")
        get = b"GET /dns-query?dns=" + encoded + b" HTTP/1.1\r\nHost: activate.example.org\r\n\r\n"
        post = (b"POST /dns-query HTTP/1.1\r\nContent-Type: application/dns-message\r\nContent-Length: "
                + str(len(payload)).encode() + b"\r\n\r\n" + payload)

        async def exchange(message):
            reader, writer = await asyncio.open_connection(address, port)
            try:
                writer.write(message)
                await writer.drain()
                return await asyncio.wait_for(reader.read(), 1)
            finally:
                writer.close()
                await writer.wait_closed()

        for request in (get, post):
            headers, response = (await exchange(request)).split(b"\r\n\r\n", 1)
            self.assertIn(b"200 OK", headers)
            self.assertEqual(dns.message.from_wire(response).answer[0][0].address, self.settings["address"])
        await service.customer({"action": "toggle", "id": "test"})
        self.assertIn(b"403 Forbidden", await exchange(get))

    async def test_registration_accepts_referrerless_browser_with_signed_form(self):
        service = self.service
        service.demo = True
        service.state["settings"] = {**self.settings, "activation_domain": "activate.example.org"}
        token = b"f" * 64
        mutations = []

        async def enroll(candidate, address, apply):
            self.assertEqual(candidate, token.decode())
            if apply:
                mutations.append(address)
            return {"address": "8.8.4.4", "days": 7}

        service.enroll = enroll
        listener = await asyncio.start_server(service.activation, "127.0.0.1", 0)
        self.addCleanup(listener.close)

        async def exchange(message):
            reader, writer = await asyncio.open_connection("127.0.0.1", listener.sockets[0].getsockname()[1])
            try:
                writer.write(message)
                await writer.drain()
                return await asyncio.wait_for(reader.read(), 2)
            finally:
                writer.close()
                await writer.wait_closed()

        path = b"/activate/" + token + b" HTTP/1.1\r\n"
        page = await exchange(b"GET " + path + b"\r\n")
        self.assertIn(b"Referrer-Policy: no-referrer", page)
        proof = re.search(rb'name="proof" value="([^"]+)"', page)[1]
        health = await exchange(b"GET /healthz HTTP/1.1\r\n\r\n")
        self.assertTrue(health.endswith(b"paqet-dns-ready\r\n"))

        def submission(data, origin=b"null", site=b"same-origin"):
            return (b"POST " + path + b"Origin: " + origin + b"\r\nSec-Fetch-Site: " + site
                    + b"\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: "
                    + str(len(data)).encode() + b"\r\n\r\n" + data)

        self.assertIn(b"403 Forbidden", await exchange(submission(b"proof=wrong")))
        self.assertIn(b"403 Forbidden", await exchange(submission(b"proof=" + proof, site=b"cross-site")))
        self.assertIn(b"200 OK", await exchange(submission(b"proof=" + proof)))
        self.assertEqual(mutations, ["127.0.0.1"])

    async def test_catalog_matches_child_domains_and_completes_split_cname(self):
        self.assertTrue(gaming.approved_host("cdn.login.playvalorant.com", ["riot"]))
        self.assertFalse(gaming.approved_host("playvalorant.com.example.org", ["riot"]))
        self.assertFalse(gaming.approved_host("login.playvalorant.com", ["github"]))
        seen = []

        async def resolver(query, provider):
            name = str(query.question[0].name)
            seen.append(name)
            result = dns.message.make_response(query)
            if name == "login.playvalorant.com.":
                result.answer.append(dns.rrset.from_text(name, 60, "IN", "CNAME", "edge.example.org."))
            else:
                result.answer.append(dns.rrset.from_text(name, 60, "IN", "A", "9.9.9.9", "10.1.1.1"))
            return result

        self.service.resolver = resolver
        self.assertEqual(await self.service.remote_ips("login.playvalorant.com", self.settings), ["9.9.9.9"])
        self.assertEqual(seen, ["login.playvalorant.com.", "edge.example.org."])

    @unittest.skipUnless(shutil.which("openssl"), "openssl is required")
    async def test_web_probe_distinguishes_http_denial_and_wrong_certificate(self):
        self.addCleanup(self.loop.set_debug, self.loop.get_debug())
        self.loop.set_debug(False)  # The intentionally rejected TLS handshake should not emit a debug traceback.
        host = "id.playstation.com"
        service = self.service
        service.state["settings"] = self.settings
        cert, key = generate_certificate(service.file.parent, "probe", host)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)

        async def web(reader, writer):
            try:
                await reader.readuntil(b"\r\n\r\n")
                writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                await writer.drain()
            except (OSError, asyncio.IncompleteReadError):
                pass
            finally:
                writer.close()

        listener = await asyncio.start_server(web, "127.0.0.1", 0, ssl=context)
        self.addCleanup(listener.close)

        async def connect(hostname, settings):
            return await asyncio.open_connection("127.0.0.1", listener.sockets[0].getsockname()[1])

        service.dial_destination = connect
        service.ssl = ssl.create_default_context(cafile=str(cert))
        report = await service.test_site(host)
        self.assertEqual((report["stage"], report["status"]), ("http", 403))
        report = await service.test_site("another.playstation.com")
        self.assertEqual((report["stage"], report["status"]), ("certificate", None))

        peer_key = "a4" * 32
        service.state["settings"] = {**self.settings, "mode": "origin", "key": peer_key}
        origin = await asyncio.start_server(service.origin, "127.0.0.1", 0)
        self.addCleanup(origin.close)
        local = gaming.GamingDNS(service.file.parent, self.loop)
        local.state["settings"] = {**self.settings, "mode": "entry", "key": peer_key,
                                   "link_port": origin.sockets[0].getsockname()[1]}
        local.ssl = service.ssl
        report = await local.test_site(host)
        self.assertEqual((report["route"], report["stage"], report["status"]), ("tunnel", "http", 403))

    async def test_backup_carries_new_dns_and_https_when_primary_is_down(self):
        primary_port, standby_port = free_port(), free_port()
        while standby_port == primary_port:
            standby_port = free_port()
        receiver = self.service
        report = await receiver.save_settings({"mode": "origin", "origin_port": standby_port,
                                               "enabled": True, "services": ["playstation"]})
        self.addCleanup(receiver.close_listeners)
        standby_key = (await receiver.profile())["key"]
        self.assertNotIn(standby_key, str(report))
        inside = gaming.GamingDNS(receiver.file.parent, self.loop, demo=True)
        inside.demo = False
        inside.state["settings"] = {**self.settings, "mode": "entry", "key": "fa" * 32, "link_port": primary_port,
                                    "backup": {"link_port": standby_port, "key": standby_key}}

        async def upstream(query, provider):
            reply = dns.message.make_response(query)
            reply.answer.append(dns.rrset.from_text(query.question[0].name, 30, "IN", "A", "9.9.9.9"))
            return reply

        receiver.resolver = upstream
        for name in ("example.org", "example.net"):
            wire = await inside.answer(dns.message.make_query(name, "A").to_wire(), "test")
            self.assertEqual(dns.message.from_wire(wire).answer[0][0].address, "9.9.9.9")
        routes = inside.routing_view()
        self.assertEqual(routes["last"]["dns"], "backup")
        self.assertEqual(routes["routes"][0]["dns"]["fail"], 1)
        self.assertNotIn(standby_key, str(await inside.view()))

        async def backend(reader, writer):
            try:
                name, _ = await gaming.read_hello(reader)
                writer.write(name.encode())
                await writer.drain()
            finally:
                writer.close()

        server = await asyncio.start_server(backend, "127.0.0.1", 0)
        self.addCleanup(server.close)

        async def dial(name, settings):
            return await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])

        receiver.dial_destination = dial
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        session = ssl.create_default_context().wrap_bio(incoming, outgoing, server_hostname="id.playstation.com")
        with self.assertRaises(ssl.SSLWantReadError):
            session.do_handshake()
        reader, writer, location = await inside.open_web_stream("id.playstation.com", outgoing.read(), inside.state["settings"])
        try:
            writer.write_eof()
            self.assertEqual(location, "backup")
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), b"id.playstation.com")
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_failed_dns_apply_reverts_both_forward_updates(self):
        manager = panel.Manager(True)
        primary = "tehran-edge"
        backup = "other-egress"
        original, state, enabled = manager.samples[primary]
        manager.samples[backup] = ({**original, "server": {"addr": "203.0.113.15:443"}}, state, enabled)
        before = {name: manager.full_config(name)["yaml"] for name in (primary, backup)}

        def fake_service(operation, data=None):
            if operation == "view":
                return {"settings": {}}
            self.assertEqual(len(manager.full_config(primary)["forwards"]), 2)
            self.assertEqual(len(manager.full_config(backup)["forwards"]), 2)
            raise relay.p.Problem("simulated setup failure")

        def config(tunnel, key):
            return {"tunnel": tunnel, "profile": {"format": "paqet-gaming-dns-v1", "port": 24553, "key": key * 32}}

        with patch.object(self.service, "call", side_effect=fake_service):
            with self.assertRaisesRegex(relay.p.Problem, "simulated setup failure"):
                manager.apply_gaming_dns(self.service, {"mode": "entry", "enabled": True,
                    **config(primary, "a4"), "backup": config(backup, "b5")})
        self.assertEqual({name: manager.full_config(name)["yaml"] for name in (primary, backup)}, before)

    async def test_destination_tcp_tries_second_ip_without_waiting_for_first_timeout(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()
        stream = (object(), Mock())

        async def addresses(host, settings):
            return ["8.8.8.8", "9.9.9.9"]

        async def open_connection(ip, port):
            self.assertEqual(port, 443)
            if ip == "8.8.8.8":
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    cancelled.set()
            self.assertTrue(started.is_set())
            return stream

        self.service.remote_ips = addresses
        with patch.object(asyncio, "open_connection", side_effect=open_connection):
            result = await asyncio.wait_for(self.service.dial_destination("id.playstation.com", self.settings), 1.5)
        self.assertIs(result, stream)
        await asyncio.wait_for(cancelled.wait(), 1)
        stream[1].close.assert_not_called()

    async def test_split_dispatch_and_legacy_entry_through_wire_queries(self):
        service = self.service
        peer = {"format": "paqet-gaming-dns-v1", "key": "fa" * 32, "port": 24553}
        settings = {"mode": "entry", "profile": peer, "link_port": 24553, "address": "8.8.4.4",
                    "services": ["steam"], "tunnel_domains": ["Match.Example.Net"]}
        calls = []

        async def upstream(query, provider, entry):
            calls.append(bool(entry))
            reply = dns.message.make_response(query)
            reply.answer.append(dns.rrset.from_text(query.question[0].name, 30, "IN", "A",
                                                    "9.9.9.9" if entry else "1.1.1.1"))
            return reply

        async def result(name):
            wire = await service.answer(dns.message.make_query(name, "A").to_wire(), "client")
            return dns.message.from_wire(wire).answer[0][0].address

        with patch.object(service, "fetch_dns", upstream):
            await service.save_settings(settings)
            self.assertEqual(await result("cdn.example.org"), "9.9.9.9")
            saved = await service.save_settings({**settings, "dns_path": "split", "upstream": "quad9_secure"})
            self.assertEqual(saved["settings"]["tunnel_domains"], ["match.example.net"])
            self.assertEqual(await result("cdn.example.org"), "1.1.1.1")
            self.assertEqual(await result("eu.match.example.net"), "9.9.9.9")
            self.assertEqual(await result("match.example.net"), "9.9.9.9")
            self.assertEqual(await result("badmatch.example.net"), "1.1.1.1")
            self.assertEqual(await result("store.steampowered.com"), "8.8.4.4")
            self.assertEqual(calls, [True, False, True, True, False])
        reloaded = gaming.GamingDNS(service.file.parent, self.loop)
        self.assertEqual(reloaded.state["settings"], service.state["settings"])

    async def test_protected_profile_preserves_provider_during_failure(self):
        service = self.service
        calls = []

        async def refused(query, provider):
            calls.append(provider)
            if provider == "quad9":
                raise OSError("down")
            reply = dns.message.make_response(query)
            reply.set_rcode(dns.rcode.NXDOMAIN)
            return reply

        with patch.object(service, "query_tls", refused):
            query = dns.message.make_query("blocked.example.org", "A")
            result = await service.resolver(query, "quad9_secure")
            self.assertEqual(result.rcode(), dns.rcode.NXDOMAIN)
            self.assertEqual(calls, ["quad9", "quad9_alt"])
            await service.resolver(query, "quad9_secure")
            self.assertEqual(calls[-1], "quad9_alt")
            self.assertEqual(len(calls), 3)

    async def test_domain_diagnostics_uses_selected_path_without_warming_ingress(self):
        service = self.service
        service.state["settings"] = {**self.settings, "mode": "entry", "dns_path": "split", "tunnel_domains": ["match.example.org"],
                                     "key": "fa" * 32, "link_port": 24553}
        paths = []

        async def upstream(query, _provider, entry):
            paths.append(bool(entry))
            response = dns.message.make_response(query)
            response.set_rcode(dns.rcode.NXDOMAIN)
            return response

        with patch.object(service, "fetch_dns", upstream):
            for host, route in (("lobby.match.example.org.", "dns-tunnel"), ("cdn.example.org", "dns-direct")):
                report = await service.inspect_dns(host, "A")
                self.assertEqual((report["route"], report["rcode"], report["addresses"]), (route, "NXDOMAIN", []))
            report = await service.inspect_dns("id.playstation.com", "A")
            self.assertEqual(report["addresses"], [self.settings["address"]])
            self.assertEqual((await service.inspect_dns("id.playstation.com", "AAAA"))["addresses"], [])
        self.assertEqual(paths, [True, False])
        self.assertEqual(service.cache.view()["miss"], 0)

    @unittest.skipUnless(shutil.which("openssl"), "test certificate requires openssl")
    async def test_doh_reuses_authenticated_tls_and_reconnects_on_idle_close(self):
        service = self.service
        cert, key = generate_certificate(service.file.parent, "resolver", "localhost")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        service.ssl.load_verify_locations(cert)
        connections = []
        closed = asyncio.Event()
        stopped = asyncio.Event()

        async def handle(reader, writer):
            connections.append(writer)
            try:
                while True:
                    line = await reader.readline()
                    if not line:
                        return
                    headers = await reader.readuntil(b"\r\n\r\n")
                    length = int(re.search(rb"Content-Length: (\d+)", headers, re.I)[1])
                    query = dns.message.from_wire(await reader.readexactly(length))
                    response = dns.message.make_response(query).to_wire()
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\nContent-Length: "
                                 + str(len(response)).encode() + b"\r\n\r\n" + response)
                    await writer.drain()
                    if query.id == 2:
                        return
            finally:
                writer.close()
                closed.set()
                # A POST may cross the deliberately early TLS close_notify.
                with suppress(ssl.SSLError, ConnectionError):
                    await writer.wait_closed()
                if writer is connections[-1] and len(connections) == 2:
                    stopped.set()

        server = await asyncio.start_server(handle, "127.0.0.1", 0, ssl=context)
        self.addCleanup(server.close)
        port = server.sockets[0].getsockname()[1]
        def client(_address, _name, tls):
            return gaming.http.client.HTTPSConnection("localhost", port, context=tls, timeout=1.6)

        with patch.object(gaming, "ResolverHTTPS", client):
            for number in range(1, 4):
                query = dns.message.make_query("example.org", "A")
                query.id = number
                response = await asyncio.to_thread(service.query_https, query, "quad9")
                self.assertTrue(query.is_response(response))
                if number == 2:
                    await asyncio.wait_for(closed.wait(), 2)
            self.assertEqual(len(connections), 2)
            _, idle = service.https_idle["quad9"].get_nowait()
            idle.close()
            await asyncio.wait_for(stopped.wait(), 2)
