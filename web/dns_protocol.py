"""Wire parsing and stream handling for the gaming DNS service."""

import asyncio

import dns.flags
import dns.message
import dns.opcode
import dns.rdataclass
import dns.rdatatype
import dns.rrset
from dns_catalog import HOSTNAME

UDP_LIMIT = 1232
MAX_WORK = 192


def client_hello_name(hello):
    """Read the SNI extension from the body of a TLS ClientHello."""
    position = 0

    def take(size):
        nonlocal position
        if position + size > len(hello):
            raise ValueError("truncated ClientHello")
        part = hello[position : position + size]
        position += size
        return part

    def integer(size):
        return int.from_bytes(take(size), "big")

    take(34)
    take(integer(1))  # session ID
    take(integer(2))  # cipher suites
    take(integer(1))  # compression methods
    length = integer(2)
    if length != len(hello) - position:
        raise ValueError("invalid extension length")
    while position < len(hello):
        kind = integer(2)
        data = take(integer(2))
        if kind != 0:
            continue
        if (
            len(data) < 6
            or int.from_bytes(data[:2], "big") != len(data) - 2
            or data[2] != 0
            or int.from_bytes(data[3:5], "big") != len(data) - 5
        ):
            raise ValueError("invalid SNI")
        host = data[5:].decode("ascii").lower()
        if len(host) > 253 or not HOSTNAME.fullmatch(host):
            raise ValueError("invalid SNI host")
        return host
    raise ValueError("missing SNI")


async def read_hello(reader):
    records, handshake = bytearray(), bytearray()
    for _ in range(8):
        header = await reader.readexactly(5)
        length = int.from_bytes(header[3:], "big")
        if (
            header[0] != 22
            or header[1] != 3
            or not 1 <= length <= 16384
            or len(records) + 5 + length > 65535
        ):
            raise ValueError("invalid TLS record")
        record = await reader.readexactly(length)
        records.extend(header + record)
        handshake.extend(record)
        if len(handshake) >= 4:
            if handshake[0] != 1:
                raise ValueError("expected ClientHello")
            length = int.from_bytes(handshake[1:4], "big")
            if len(handshake) >= length + 4:
                return client_hello_name(handshake[4 : 4 + length]), records
    raise ValueError("ClientHello limit exceeded")


def redirected(query, address):
    reply = dns.message.make_response(query)
    reply.flags |= dns.flags.RA
    if query.question[0].rdtype == dns.rdatatype.A:
        reply.answer.append(
            dns.rrset.from_text(query.question[0].name, 30, "IN", "A", address)
        )
    return reply


def parse_query(data):
    query = dns.message.from_wire(data)
    if (
        query.flags & dns.flags.QR
        or query.opcode() != dns.opcode.QUERY
        or len(query.question) != 1
        or query.question[0].rdclass != dns.rdataclass.IN
        or query.question[0].rdtype
        in (dns.rdatatype.ANY, dns.rdatatype.AXFR, dns.rdatatype.IXFR)
        or query.had_tsig
    ):
        raise ValueError("unsupported DNS question")
    return query


async def pipe(left, right, remaining, *, consume=None):
    async def pump(source, destination):
        while (limit := remaining()) > 0:
            chunk = await asyncio.wait_for(source.read(32768), min(120, limit))
            if not chunk:
                break
            if remaining() <= 0:
                return
            if consume is not None and not consume(len(chunk)):
                raise ConnectionError("subscriber usage limit reached")
            destination.write(chunk)
            await asyncio.wait_for(destination.drain(), 30)
        if destination.can_write_eof():
            destination.write_eof()

    tasks = (
        asyncio.create_task(pump(left[0], right[1])),
        asyncio.create_task(pump(right[0], left[1])),
    )
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class DatagramDNS(asyncio.DatagramProtocol):
    def __init__(self, service):
        self.service = service

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, client):
        profile = self.service.authorize(client[0], channel="dns")
        if profile and len(data) <= UDP_LIMIT and self.service.work < MAX_WORK:
            self.service.work += 1
            asyncio.create_task(self.respond(data, client, profile))

    async def respond(self, data, client, profile):
        try:
            response = await self.service.answer(data, profile, udp=True)
            if (
                response
                and not self.transport.is_closing()
                and self.service.authorize(client[0], rate=False, channel="dns") == profile
                and self.service.consume_usage(profile, "dns", len(data) + len(response), query=True)
            ):
                self.transport.sendto(response, client)
        except OSError:
            pass
        finally:
            self.service.work -= 1
