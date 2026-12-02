"""Bounded subscriber UDP sessions carried over the authenticated Paqet link."""
import asyncio
import socket

import dns_link


async def frame(reader):
    size = int.from_bytes(await reader.readexactly(2), "big")
    if not 0 < size <= 4096:
        raise ValueError("invalid datagram")
    return await reader.readexactly(size)


async def write(writer, data):
    writer.write(len(data).to_bytes(2, "big") + data)
    await writer.drain()


async def race(first, second):
    tasks = [asyncio.create_task(first), asyncio.create_task(second)]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def origin(reader, writer, key, context, rules):
    label = (await asyncio.wait_for(dns_link.read_frame(reader, key, b"game" + context, 253), 3)).decode("ascii")
    rule = next((item for item in rules if item["host"] == label), None)
    if not rule:
        await dns_link.send_frame(writer, key, b"reply" + context, dns_link.FAIL)
        return
    if rule["target"] == "echo":
        await dns_link.send_frame(writer, key, b"reply" + context, dns_link.OK)
        while True:
            data = await asyncio.wait_for(frame(reader), 15)
            if len(data) != 16:
                return
            await write(writer, data)
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        await loop.sock_connect(sock, (rule["target"], rule["port"]))
        await dns_link.send_frame(writer, key, b"reply" + context, dns_link.OK)

        async def outgoing():
            while True:
                await loop.sock_sendall(sock, await asyncio.wait_for(frame(reader), 60))

        async def incoming():
            while True:
                data = await loop.sock_recv(sock, 4097)
                if 0 < len(data) <= 4096:
                    await write(writer, data)
        await race(outgoing(), incoming())


class GameIngress(asyncio.DatagramProtocol):
    def __init__(self, service, settings, rule):
        self.service, self.settings, self.rule = service, settings, rule
        self.sessions = {}

    def connection_made(self, transport):
        self.transport = transport

    def connection_lost(self, error):
        for _, task in self.sessions.values():
            task.cancel()

    def datagram_received(self, data, client):
        profile = self.service.authorize(client[0], rate=False)
        if not profile or not 0 < len(data) <= 4096:
            return
        stats = self.service.game_stats
        if client not in self.sessions:
            if len(self.sessions) >= 64 or not self.service.authorize(client[0]):
                return
            queue = asyncio.Queue(16)
            task = asyncio.create_task(self.session(client, profile, queue))
            self.sessions[client] = queue, task
        queue = self.sessions[client][0]
        if queue.full():
            stats["queue_drops"] += 1
        else:
            queue.put_nowait(data)

    async def connect(self, route):
        reader, writer, ctx = await dns_link.connect(route["link_port"], route["key"], dns_link.GAME)
        try:
            await dns_link.send_frame(writer, route["key"], b"game" + ctx, self.rule["host"].encode())
            if await dns_link.read_frame(reader, route["key"], b"reply" + ctx, 1) != dns_link.OK:
                raise dns_link.DestinationUnavailable("game disabled on origin")
            return reader, writer
        except (Exception, asyncio.CancelledError):
            writer.close()
            raise

    async def session(self, client, profile, queue):
        writer = None
        stats = self.service.game_stats
        try:
            routes = self.service.ordered_entry_routes(self.settings, "game")
            timeout = 2 if len(routes) > 1 else 4
            for name, route in routes:
                started = self.service.loop.time()
                try:
                    reader, writer = await asyncio.wait_for(self.connect(route), timeout)
                except dns_link.DestinationUnavailable:
                    self.service.record_route("game", name, started, False)
                    continue
                except dns_link.ERRORS:
                    self.service.record_route("game", name, started, False, cooldown=True)
                    continue
                self.service.record_route("game", name, started, True)
                break
            if not writer:
                stats["failed"] += 1
                return
            stats["sessions"] += 1

            def active():
                return self.service.authorize(client[0], rate=False) == profile

            async def outgoing():
                while active():
                    data = await asyncio.wait_for(queue.get(), 45)
                    if active():
                        await write(writer, data)
                        stats["sent_bytes"] += len(data)

            async def incoming():
                while active():
                    data = await frame(reader)
                    if active():
                        self.transport.sendto(data, client)
                        stats["received_bytes"] += len(data)
            await race(outgoing(), incoming())
        except dns_link.ERRORS:
            pass
        finally:
            self.sessions.pop(client, None)
            if writer:
                writer.close()
