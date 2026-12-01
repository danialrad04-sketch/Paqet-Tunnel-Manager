"""A customer-only HTTPS endpoint, separate from the administration server."""
import asyncio
import base64
import binascii
import html
import re
import ssl

import acme
import panel as p


PORT = 8447
ROUTE = re.compile(rb"(GET|POST) /activate/([a-f0-9]{64}) HTTP/1\.[01]\r\n")
DOH = re.compile(rb"(GET|POST) /dns-query(?:\?dns=([A-Za-z0-9_-]+))? HTTP/1\.[01]\r\n")
MAX_QUERY = 4096
PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>فعال‌سازی DNS</title>
<style>body{{margin:0;padding:24px;background:#0b0c11;color:#e9fff9;font:16px/1.85 system-ui}}
main{{max-width:440px;margin:9vh auto;padding:26px;background:#121a20;border:1px solid #264039;border-radius:20px}}
h1{{font-size:25px;margin:0 0 12px}}p{{color:#bae2d6}}code{{display:block;direction:ltr;text-align:right;font-size:19px}}
button{{color:#091a15;background:#67e7c7;padding:12px 18px;font:inherit;border:0;border-radius:9px;cursor:pointer}}</style>
<main><h1>{title}</h1><p>{message}</p>{details}{form}</main></html>"""


def context(domain):
    if acme.inspect(domain)["status"] != "ready":
        raise p.Problem("گواهی معتبر دامنهٔ ثبت IP آماده نیست.")
    result = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    result.minimum_version = ssl.TLSVersion.TLSv1_2
    result.load_cert_chain(*acme.paths(domain))
    return result


async def respond(writer, title, message, *, address="", client="", days=None, form=False, status="200 OK"):
    details = ''
    if days is not None:
        details = f'<p>زمان باقی‌مانده: {days} روز</p>'
    if address:
        details += f'<p>DNS اصلی <code>{html.escape(address)}</code></p>'
    if client:
        details += f'<p>IP فعلی <code>{html.escape(client)}</code></p>'
    button = '<form method="post"><button type="submit">ثبت IP فعلی</button></form>' if form else ''
    body = PAGE.format(title=html.escape(title), message=html.escape(message), details=details, form=button).encode()
    headers = (f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body)}\r\n"
               "Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n"
               "Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'\r\n"
               "Connection: close\r\n\r\n").encode("ascii")
    writer.write(headers + body)
    await asyncio.wait_for(writer.drain(), 3)


def header(lines, name):
    values = [line.partition(b":")[2].strip() for line in lines if line.partition(b":")[0].lower() == name]
    return values[0] if len(values) == 1 else b""


async def doh(service, reader, writer, match, headers, client):
    method, encoded = match.groups()
    profile = service.authorize(client)
    status, payload = "403 Forbidden", b""
    if profile:
        status = "400 Bad Request"
        packet = None
        if method == b"GET" and encoded and len(encoded) <= (MAX_QUERY * 4 + 2) // 3:
            try:
                packet = base64.b64decode(encoded + b"=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            except binascii.Error:
                pass
        elif method == b"POST" and encoded is None:
            length = header(headers, b"content-length")
            kind = header(headers, b"content-type").partition(b";")[0].lower()
            if kind == b"application/dns-message" and re.fullmatch(rb"[0-9]{1,4}", length) and not header(headers, b"transfer-encoding"):
                size = int(length)
                if 12 <= size <= MAX_QUERY:
                    packet = await asyncio.wait_for(reader.readexactly(size), 3)
        if packet and 12 <= len(packet) <= MAX_QUERY:
            result = await service.answer(packet, profile)
            if result and service.authorize(client, rate=False) == profile:
                status, payload = "200 OK", result
    writer.write((f"HTTP/1.1 {status}\r\nContent-Type: application/dns-message\r\nContent-Length: {len(payload)}\r\n"
                  "Cache-Control: no-store\r\nConnection: close\r\n\r\n").encode("ascii") + payload)
    await asyncio.wait_for(writer.drain(), 3)


async def handle(service, reader, writer):
    try:
        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 4)
        lines = raw.split(b"\r\n")
        request = lines[0] + b"\r\n"
        origin = service.activation_base()
        client = writer.get_extra_info("peername")[0]
        if origin and (query := DOH.fullmatch(request)):
            await doh(service, reader, writer, query, lines[1:], client)
            return
        match = ROUTE.fullmatch(request)
        if not match or not origin:
            await respond(writer, "لینک پیدا نشد", "لینک ثبت IP را از مدیر سرویس بگیرید.", status="404 Not Found")
            return
        method, token = match.groups()
        if method == b"POST":
            if header(lines[1:], b"origin") != origin.encode("ascii"):
                await respond(writer, "درخواست پذیرفته نشد", "لینک اصلی را در مرورگر باز کنید.", status="403 Forbidden")
                return
        report = await service.enroll(token.decode("ascii"), client, method == b"POST")
        await respond(writer, "IP ثبت شد" if method == b"POST" else "فعال‌سازی DNS اختصاصی",
                      "DNS زیر را در تنظیمات دستگاه وارد کنید." if method == b"POST" else
                      "گوشی و دستگاه بازی را به یک اینترنت مشترک وصل کنید. سپس IP فعلی را ثبت کنید.",
                      address=report["address"], client=client, days=report["days"], form=method == b"GET")
    except p.Problem as error:
        try:
            await respond(writer, "ثبت IP انجام نشد", str(error), status="409 Conflict")
        except (OSError, asyncio.TimeoutError):
            pass
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()
