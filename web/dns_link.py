"""Authenticated loopback peer for Gaming DNS carried by a Paqet TCP forward."""
import asyncio
import hmac
import secrets


MAGIC = b"PD1"
PING, LOOKUP, TLS = b"P", b"D", b"T"
GAME, GAME_ROUTES, MANAGED_TLS, MANAGED_CAPS = b"G", b"R", b"M", b"C"
FAIL, OK = b"\x00", b"\x01"
ERRORS = (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError)


class DestinationUnavailable(ConnectionError):
    pass


def signature(key, message):
    return hmac.digest(bytes.fromhex(key), message, "sha256")


async def read_frame(reader, key, context, limit):
    size = int.from_bytes(await reader.readexactly(2), "big")
    if size > limit:
        raise ValueError("frame exceeds limit")
    frame = await reader.readexactly(size)
    tag = await reader.readexactly(32)
    if not hmac.compare_digest(tag, signature(key, context + frame)):
        raise ValueError("invalid frame")
    return frame


async def send_frame(writer, key, context, frame):
    writer.write(len(frame).to_bytes(2, "big") + frame + signature(key, context + frame))
    await writer.drain()


async def accept(reader, writer, key):
    nonce = secrets.token_bytes(16)
    writer.write(MAGIC + nonce)
    await writer.drain()
    mode = await reader.readexactly(1)
    tag = await reader.readexactly(32)
    if mode not in (PING, LOOKUP, TLS, GAME, GAME_ROUTES, MANAGED_TLS, MANAGED_CAPS) or not hmac.compare_digest(tag, signature(key, b"entry" + nonce + mode)):
        raise ValueError("peer rejected")
    return nonce + mode, mode


async def connect(port, key, mode):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        challenge = await reader.readexactly(19)
        if not challenge.startswith(MAGIC):
            raise ValueError("unexpected peer")
        context = challenge[3:] + mode
        writer.write(mode + signature(key, b"entry" + context))
        await writer.drain()
        return reader, writer, context
    except (Exception, asyncio.CancelledError):
        writer.close()
        raise


async def request(port, key, mode, payload=None):
    reader, writer, context = await connect(port, key, mode)
    try:
        if payload is not None:
            await send_frame(writer, key, b"query" + context, payload)
        return await read_frame(reader, key, b"reply" + context, 65535)
    finally:
        writer.close()


async def open_tls(port, key, hello, *, managed=False):
    reader, writer, context = await connect(port, key, MANAGED_TLS if managed else TLS)
    try:
        await send_frame(writer, key, b"hello" + context, hello)
        if await read_frame(reader, key, b"reply" + context, 1) != OK:
            raise DestinationUnavailable("origin could not connect")
        return reader, writer
    except (Exception, asyncio.CancelledError):
        writer.close()
        raise
