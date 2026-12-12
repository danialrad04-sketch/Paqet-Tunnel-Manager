"""Bounded stream copying, header reads and TLS for the panel data plane."""

import asyncio
import ssl


async def read_header(reader):
    try:
        return await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 4)
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError) as error:
        raise OSError("Invalid HTTP response") from error


async def close(writer):
    writer.close()
    try:
        await asyncio.wait_for(writer.wait_closed(), 2)
    except (OSError, asyncio.TimeoutError):
        writer.transport.abort()


async def copy(source, dest, count):
    while chunk := await source.read(65536):
        dest.write(chunk)
        await dest.drain()
        count(len(chunk))
    if dest.can_write_eof():
        dest.write_eof()


async def bridge(left, right, count):
    loop = asyncio.get_running_loop()
    activity = loop.time()

    def progress(size):
        nonlocal activity
        activity = loop.time()
        count(size)

    tasks = [
        asyncio.create_task(copy(left[0], right[1], progress)),
        asyncio.create_task(copy(right[0], left[1], progress)),
    ]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        # Keep a half-closed download alive while bytes are still flowing.
        activity = loop.time()
        while pending:
            remaining = 30 - (loop.time() - activity)
            if remaining <= 0:
                raise asyncio.TimeoutError
            done, pending = await asyncio.wait(pending, timeout=remaining)
            for task in done:
                task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class ProbeTLS:
    """TLS over an existing stream, including over TLS on Python 3.10."""

    def __init__(self, context, host, reader, writer):
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.session = context.wrap_bio(
            self.incoming, self.outgoing, server_hostname=host
        )
        self.reader, self.writer = reader, writer

    async def perform(self, operation, *args):
        while True:
            try:
                return operation(*args)
            except ssl.SSLWantReadError:
                await self.flush()
                chunk = await self.reader.read(16384)
                if not chunk:
                    self.incoming.write_eof()
                else:
                    self.incoming.write(chunk)
            finally:
                await self.flush()

    async def flush(self):
        if self.outgoing.pending:
            self.writer.write(self.outgoing.read())
            await self.writer.drain()

    async def read(self, size):
        try:
            return await self.perform(self.session.read, size)
        except (ssl.SSLZeroReturnError, ssl.SSLEOFError):
            return b""

    async def write(self, data):
        await self.perform(self.session.write, data)


async def read_probe_header(read):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = await read(4096)
        if not chunk or len(data) + len(chunk) > 16384:
            raise OSError("Invalid application response")
        data += chunk
    return data.split(b"\r\n\r\n", 1)
