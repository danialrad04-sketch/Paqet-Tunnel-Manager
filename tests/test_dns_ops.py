import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_gaming_dns import gaming


@unittest.skipUnless(gaming, "DNS dependencies required")
class OperationsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.loop = asyncio.get_running_loop()
        self.service = gaming.GamingDNS(self.directory, self.loop, True)
        self.service.state["settings"].update(enabled=True, services=["steam"], address="1.1.1.1", activation_domain="dns.example.org")
        result = await self.service.customer(dict(action="save", label="test", addresses=["8.8.8.8"], days=3))
        self.key = result["customers"][0]["id"]

    async def test_policy_backup_replication_and_rollback(self):
        service = self.service
        args = dict(rules="steam direct suffix steamstatic.com\nsteam route exact a.steamstatic.com", revision=0)
        self.assertEqual(len((await service.operation(dict(action="policy-preview", **args)))["added"]), 2)
        await service.operation(dict(action="policy-save", **args))
        self.assertFalse(service.allow("b.steamstatic.com", service.state["settings"]))
        self.assertTrue(service.allow("a.steamstatic.com", service.state["settings"]))
        with self.assertRaises(gaming.p.Problem):
            await service.operation(dict(action="policy-save", **args))
        box = await service.operation(dict(action="backup", password="sample-long-passphrase"))
        self.assertNotIn("8.8.8.8", json.dumps(box))
        with self.assertRaises(gaming.p.Problem):
            await service.operation(dict(action="verify", password="wrong-long-passphrase", box=box))
        await service.operation(dict(action="policy-rollback", revision=1))
        self.assertFalse(service.allow("b.steamstatic.com", service.state["settings"]))
        self.assertTrue(service.allow("store.steampowered.com", service.state["settings"]))
        await service.operation(dict(action="restore", box=box, password="sample-long-passphrase"))
        replica = gaming.GamingDNS(self.directory, self.loop, True)
        config = dict(domain="dns.example.org", token="ab" * 32)
        with patch.object(replica, "replica_fetch", side_effect=lambda *args: service.snapshot()):
            await replica.operation(dict(action="node-pair", **config))
            self.assertEqual(replica.snapshot(), service.snapshot())
            with self.assertRaises(gaming.p.Problem):
                await replica.customer(dict(action="delete", id=self.key))
            await service.customer(dict(action="toggle", id=self.key))
            await replica.sync_once(config)
            self.assertFalse(replica.state["customers"][self.key]["enabled"])

    async def test_doh_and_revoke(self):
        result = await self.service.activation_link(self.key)
        token = result["doh"].split("/")[-1]
        self.assertEqual(self.service.authorize("9.9.9.9", credential=token), self.key)
        self.assertIsNone(self.service.authorize("9.9.9.9"))
        self.assertNotIn(token, json.dumps(await self.service.view()))
        await self.service.customer(dict(action="revoke", id=self.key))
        self.assertIsNone(self.service.authorize("9.9.9.9", credential=token))
        with self.assertRaises(gaming.p.Problem):
            await self.service.enroll(result["url"].split("/")[-1], "8.8.8.8", True)

    async def test_udp_round_trip_through_authenticated_link(self):
        import socket
        import dns_game

        class Echo(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.transport = transport

            def datagram_received(self, data, addr):
                self.transport.sendto(data, addr)

        echo, _ = await self.loop.create_datagram_endpoint(Echo, local_addr=("127.0.0.1", 0))
        self.addCleanup(echo.close)
        game = {"host": "voice.example.org", "port": echo.get_extra_info("sockname")[1], "target": "127.0.0.1"}
        origin = gaming.GamingDNS(self.directory, self.loop, True)
        origin.state["settings"].update(enabled=True, mode="origin", key="ab" * 32, game_rules=[game])
        receiver = await asyncio.start_server(origin.origin, "127.0.0.1", 0)
        self.addCleanup(receiver.close)
        entry = self.service
        entry.state["settings"].update(mode="entry", key="ab" * 32, link_port=receiver.sockets[0].getsockname()[1])
        entry.index["127.0.0.1"] = self.key
        ingress, _ = await self.loop.create_datagram_endpoint(lambda: dns_game.GameIngress(entry, entry.state["settings"], game),
                                                               local_addr=("127.0.0.1", 0))
        self.addCleanup(ingress.close)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.setblocking(False)
            await self.loop.sock_sendto(client, b"voice", ingress.get_extra_info("sockname"))
            self.assertEqual(await asyncio.wait_for(self.loop.sock_recv(client, 100), 2), b"voice")
            usage = (await entry.view())["customers"][0]["usage"]
            self.assertEqual(usage["channels"]["game"], 10)
            unavailable = asyncio.Event()
            async def no_receiver(reader, writer):
                await unavailable.wait()
                writer.close()
                await writer.wait_closed()

            primary = await asyncio.start_server(no_receiver, "127.0.0.1", 0)
            self.addCleanup(primary.close)
            self.addCleanup(unavailable.set)
            settings = entry.state["settings"]
            settings["backup"] = {"link_port": settings["link_port"], "key": settings["key"]}
            settings["link_port"] = primary.sockets[0].getsockname()[1]
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as another:
                another.setblocking(False)
                await self.loop.sock_sendto(another, b"failover", ingress.get_extra_info("sockname"))
                self.assertEqual(await asyncio.wait_for(self.loop.sock_recv(another, 100), 3), b"failover")
            self.assertEqual(entry.last_route["game"], "backup")
            self.assertEqual(entry.ordered_entry_routes(settings, "game")[0][0], "backup")
            await entry.customer(dict(action="toggle", id=self.key))
            await self.loop.sock_sendto(client, b"revoked", ingress.get_extra_info("sockname"))
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(self.loop.sock_recv(client, 100), .1)

    async def test_real_https_node_sync_and_ingress_outage(self):
        import ssl
        import dns.asyncquery
        import dns.message
        import dns_ops
        from test_acme import generate_certificate

        primary = self.service
        cert, key = generate_certificate(self.directory, "node", "localhost")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        node = await primary.operation({"action": "node-key"})
        listener = await asyncio.start_server(primary.activation, "127.0.0.1", 0, ssl=context)
        self.addCleanup(listener.close)
        port = listener.sockets[0].getsockname()[1]
        replica = gaming.GamingDNS(self.directory, self.loop, True)
        replica.ssl.load_verify_locations(cert)
        with patch.object(dns_ops, "PORT", port):
            with self.assertRaises(ValueError):
                await asyncio.to_thread(replica.replica_fetch, "localhost", "00" * 32)
            replica.state["replica"] = {"domain": "localhost", "token": node["token"]}
            await replica.sync_once(replica.state["replica"])
            self.assertEqual(primary.snapshot(), replica.snapshot())
        sockets = []
        for svc in (primary, replica):
            svc.state["settings"].update(enabled=True, address="1.1.1.1")
            svc.index["127.0.0.1"] = self.key
            transport, _ = await self.loop.create_datagram_endpoint(lambda s=svc: gaming.DatagramDNS(s),
                                                                    local_addr=("127.0.0.1", 0))
            self.addCleanup(transport.close)
            sockets.append(transport)
        ports = [t.get_extra_info("sockname")[1] for t in sockets]
        query = dns.message.make_query("cdn.steampowered.com", "A")
        for port in ports:
            self.assertEqual((await dns.asyncquery.udp(query, "127.0.0.1", port=port)).answer[0][0].address, "1.1.1.1")
        sockets[0].close()
        await asyncio.sleep(0)
        self.assertEqual((await dns.asyncquery.udp(query, "127.0.0.1", port=ports[1])).answer[0][0].address, "1.1.1.1")

    async def test_activation_page_and_connection_test_use_same_subscription(self):
        import dns.message

        service = self.service
        urls = await service.activation_link(self.key)
        token = urls["url"].rsplit("/", 1)[1]
        listener = await asyncio.start_server(service.activation, "127.0.0.1", 0)
        self.addCleanup(listener.close)
        port = listener.sockets[0].getsockname()[1]

        async def exchange(data):
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            try:
                writer.write(data)
                await writer.drain()
                return await asyncio.wait_for(reader.read(), 2)
            finally:
                writer.close()
                await writer.wait_closed()

        path = f"/activate/{token}"
        page = await exchange(f"GET {path} HTTP/1.1\r\n\r\n".encode())
        self.assertIn(b"200 OK", page)
        self.assertIn(urls["doh"].encode(), page)
        self.assertIn(b"Cache-Control: no-store", page)
        image = await exchange(b"GET /portal/core.webp HTTP/1.1\r\n\r\n")
        self.assertIn(b"Content-Type: image/webp", image)

        query = dns.message.make_query("cdn.steampowered.com", "A").to_wire()
        request = (f"POST {path}/test HTTP/1.1\r\nContent-Type: application/dns-message\r\n"
                   f"Content-Length: {len(query)}\r\n\r\n").encode() + query
        self.assertIn(b"403 Forbidden", await exchange(request))
        other = "b" * 16
        service.state["customers"][other] = {**service.state["customers"][self.key],
                                             "activation_key": "", "doh_key": ""}
        service.index["127.0.0.1"] = other
        self.assertEqual(service.authorize("127.0.0.1", rate=False), other)
        self.assertIn(b"403 Forbidden", await exchange(request))
        service.index["127.0.0.1"] = self.key
        response = await exchange(request)
        self.assertIn(b"200 OK", response)
        payload = response.split(b"\r\n\r\n", 1)[1]
        self.assertEqual(dns.message.from_wire(payload).answer[0][0].address, "1.1.1.1")
        usage = (await service.view())["customers"][0]["usage"]
        self.assertEqual(usage["channels"]["doh"], len(query) + len(payload))
        service.state["customers"][self.key]["quota_bytes"] = usage["bytes"] + 1
        self.assertIn(b"403 Forbidden", await exchange(request))
        self.assertEqual((await service.view())["customers"][0]["usage"]["bytes"], usage["bytes"])
        await service.customer({"action": "revoke", "id": self.key})
        self.assertIn(b"403 Forbidden", await exchange(request))
        self.assertNotIn(urls["doh"].encode(), await exchange(f"GET {path} HTTP/1.1\r\n\r\n".encode()))

    async def test_custom_rule_and_watch_repair(self):
        from unittest.mock import AsyncMock, patch

        service = self.service
        service.demo = False
        service.state["settings"].update(mode="entry", link_port=30000, custom_https=True, watch_sites=["blocked.example.org", "keep.example.org"])
        await service.change_site({"action": "site-save", "host": "keep.example.org", "route": "direct"})
        async def probe(host, settings, **kwargs):
            via_tunnel = settings["mode"] == "entry"
            return {"status": 200 if via_tunnel else 451, "stage": "http", "ms": 5}

        with patch.object(service, "probe_site", AsyncMock(side_effect=probe)):
            service.watch_site("blocked.example.org", service.state["settings"])
            await service.site_tasks["blocked.example.org"]
            self.assertTrue(service.allow("blocked.example.org", service.state["settings"]))
            self.assertFalse(service.allow("sub.blocked.example.org", service.state["settings"]))
            self.assertFalse((await service.diagnose_site("keep.example.org", repair=True))["applied"])
            self.assertFalse((await service.diagnose_site("unwatched.example.org", repair=True))["applied"])
        self.assertIn("policy-auto-website", [row["action"] for row in service.state["audit"]])
        await service.operation({"action": "policy-rollback", "revision": service.state["revision"]})
        self.assertFalse(service.allow("blocked.example.org", service.state["settings"]))

    async def test_catalog_exact_hosts_and_managed_capability(self):
        import dns_link

        service = self.service
        self.assertTrue(gaming.approved_host("www.marvelrivals.com", ["marvel-rivals"]))
        self.assertFalse(gaming.approved_host("udp.www.marvelrivals.com", ["marvel-rivals"]))
        key = "a" * 64
        settings = service.state["settings"]
        settings.update(mode="origin", key=key)
        listener = await asyncio.start_server(service.origin, "127.0.0.1", 0)
        self.addCleanup(listener.close)
        port = listener.sockets[0].getsockname()[1]
        self.assertEqual(await dns_link.request(port, key, dns_link.MANAGED_CAPS), dns_link.FAIL)
        settings["custom_https"] = True
        self.assertEqual(await dns_link.request(port, key, dns_link.MANAGED_CAPS), dns_link.OK)

    async def test_health_distinguishes_dns_reply_from_resolution_failure(self):
        import dns.message
        import dns.rcode
        import dns.rrset

        service = self.service
        service.demo = False

        async def missing(query, _provider, **kwargs):
            response = dns.message.make_response(query)
            response.set_rcode(dns.rcode.NXDOMAIN)
            return response

        with patch.object(service, "resolver", missing):
            status = await service.check()
            self.assertFalse(status["upstream"])
            self.assertEqual((await service.view())["health"]["last_check"], status)

        async def answered(query, _provider, **kwargs):
            response = dns.message.make_response(query)
            response.answer.append(dns.rrset.from_text("example.org.", 60, "IN", "A", "93.184.215.14"))
            return dns.message.from_wire(response.to_wire())

        with patch.object(service, "resolver", answered):
            self.assertTrue((await service.check())["upstream"])

    async def test_backup_cuts_dns_stall_and_steam_keeps_game_addresses(self):
        import dns.message
        import dns.rrset
        import dns_link

        service = self.service
        self.assertTrue(service.allow("store.steampowered.com", service.state["settings"]))
        self.assertFalse(service.allow("eu1.cm.steampowered.com", service.state["settings"]))
        self.assertFalse(service.allow("download.steamcontent.com", service.state["settings"]))
        self.assertTrue(service.allow("my1.konami.net", {**service.state["settings"], "services": ["efootball"]}))
        self.assertFalse(service.allow("match.konami.net", {**service.state["settings"], "services": ["efootball"]}))
        entry = {"link_port": 31000, "key": "a" * 64, "backup": {"link_port": 31001, "key": "b" * 64}}
        query = dns.message.make_query("example.org", "A")

        async def relay_reply(port, _key, _kind, payload):
            if port == 31000:
                await asyncio.sleep(.8)
            response = dns.message.make_response(dns.message.from_wire(payload))
            response.answer.append(dns.rrset.from_text("example.org.", 60, "IN", "A", "93.184.215.14"))
            return response.to_wire()

        with patch.object(dns_link, "request", relay_reply):
            result = await asyncio.wait_for(service.fetch_entry_dns(query, entry), .65)
        self.assertTrue(query.is_response(result))
        self.assertEqual(service.last_route["dns"], "backup")
        self.assertNotIn(("dns", "primary"), service.route_health)
