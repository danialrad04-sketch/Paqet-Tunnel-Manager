"""Exercise subscriber access, DNS wire replies and TLS hostname routing."""
import asyncio
from pathlib import Path
import socket
import ssl
import tempfile
import unittest
from unittest.mock import patch

from test_relay import free_port, relay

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

    async def test_dns_over_udp_and_tcp(self):
        service, address = self.service, "127.0.0.1"
        service.dns_port, service.tls_port = free_port(), free_port()
        service.commit({"settings": self.settings, "customers": {
            "test": {"label": "Test", "addresses": [address], "expires": 4_000_000_000, "enabled": True}}})
        await service.start()
        self.addCleanup(service.close_listeners)
        self.assertTrue((await service.view())["online"])
        query = dns.message.make_query("id.playstation.com", "A")
        payload = query.to_wire()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            await self.loop.sock_sendto(sock, payload, (address, service.dns_port))
            answer = dns.message.from_wire(await asyncio.wait_for(self.loop.sock_recv(sock, 1232), 1))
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
