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
        self.assertTrue(service.allow("b.steamstatic.com", service.state["settings"]))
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
            await entry.customer(dict(action="toggle", id=self.key))
            await self.loop.sock_sendto(client, b"revoked", ingress.get_extra_info("sockname"))
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(self.loop.sock_recv(client, 100), .1)

    async def test_real_https_node_sync_and_ingress_outage(self):
        import ssl
        import socket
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
        self.assertEqual(dns.message.from_wire(response.split(b"\r\n\r\n", 1)[1]).answer[0][0].address, "1.1.1.1")
        await service.customer({"action": "revoke", "id": self.key})
        self.assertIn(b"403 Forbidden", await exchange(request))
        self.assertNotIn(urls["doh"].encode(), await exchange(f"GET {path} HTTP/1.1\r\n\r\n".encode()))
