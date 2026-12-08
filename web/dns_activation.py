"""A customer-only HTTPS endpoint, separate from the administration server."""
import asyncio
import base64
import binascii
import json
import hmac
import html
import re
import secrets
import ssl
import time
from pathlib import Path
from string import Template

import acme
import panel_common as p


PORT = 8447
ROUTE = re.compile(rb"(GET|POST) /activate/([a-f0-9]{64}) HTTP/1\.[01]\r\n")
DOH = re.compile(rb"(GET|POST) /dns-query(?:/([a-f0-9]{64}))?(?:\?dns=([A-Za-z0-9_-]+))? HTTP/1\.[01]\r\n")
MAX_QUERY = 4096
FORM_KEY = secrets.token_bytes(32)
FORM_LIFETIME = 600
STATIC = Path(__file__).with_name("static")
PAGE = Template((STATIC / "activation.html").read_text(encoding="utf-8"))
ASSETS = {
    b"/portal/style.css": ("activation.css", "text/css; charset=utf-8"),
    b"/portal/app.js": ("activation.js", "text/javascript; charset=utf-8"),
    b"/portal/core.webp": ("activation-core.webp", "image/webp"),
    b"/portal/vazirmatn.woff2": ("fonts/vazirmatn.woff2", "font/woff2"),
}
TEST = re.compile(rb"POST /activate/([a-f0-9]{64})/test HTTP/1\.[01]\r\n")


async def send(writer, status, kind, body, *, cache="no-store", policy=""):
    headers = (f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
               f"Cache-Control: {cache}\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n"
               f"{policy}Connection: close\r\n\r\n").encode("ascii")
    writer.write(headers + body)
    await asyncio.wait_for(writer.drain(), 3)


def volume(value):
    for unit in ("بایت", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f}".removesuffix(".0") + " " + unit
        value /= 1024


def context(domain):
    if acme.inspect(domain)["status"] != "ready":
        raise p.Problem("گواهی معتبر دامنهٔ ثبت IP آماده نیست.")
    result = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    result.minimum_version = ssl.TLSVersion.TLSv1_2
    result.load_cert_chain(*acme.paths(domain))
    return result


async def respond(writer, title, message, *, client="", proof="", portal=None, status="200 OK"):
    report = portal or {}
    registered = report.get("registered", False)
    active = report.get("status", "active") == "active"
    usage = report.get("usage")
    usage_ready = usage and usage["available"]
    expiry = time.gmtime(report["expires"]) if report.get("expires") else None
    register = ""
    if not active:
        register = '<p>برای ادامهٔ استفاده از اشتراک با مدیر سرویس تماس بگیر.</p>'
    elif registered:
        register = '<p>این شبکه برای اشتراک شما آمادهٔ استفاده است.</p>'
    elif proof and report.get("can_register", True):
        register = (f'<form method="post" data-registration><input type="hidden" name="proof" value="{proof}">'
                    '<button type="submit" class="button primary">ثبت IP فعلی</button></form>')
    elif portal:
        register = '<p>برای ثبت IP از لینک ورودی اصلی استفاده کن.</p>'
    recovery = '<a class="button secondary recovery" href="">بازگشت به صفحهٔ فعال‌سازی</a>' if status == "403 Forbidden" or status == "409 Conflict" else ""
    fields = dict(title=title, message=message, client=client, plan=report.get("plan", ""),
                  expiry=time.strftime("%Y-%m-%d %H:%M UTC", expiry) if expiry else "",
                  expiry_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", expiry) if expiry else "",
                  remaining=f"{report['days']} روز" if "days" in report else "",
                  volume_used=volume(usage["bytes"]) if usage_ready else "—",
                  volume_left=("—" if not usage_ready else "نامحدود" if usage["remaining_bytes"] is None
                               else volume(usage["remaining_bytes"])),
                  address=report.get("address", ""), secondary=report.get("secondary", ""), doh=report.get("doh", ""),
                  customer_hidden="" if portal else "hidden",
                  primary_hidden="" if active and report.get("plain_dns") else "hidden",
                  secondary_hidden="" if active and report.get("plain_dns") and report.get("secondary") else "hidden",
                  doh_hidden="" if active and report.get("doh") else "hidden",
                  endpoints_hidden="" if active and (report.get("plain_dns") or report.get("doh")) else "hidden",
                  test_hidden="" if active and report.get("doh_allowed") else "hidden",
                  state_class="ready" if registered else "", state_label="IP ثبت شده" if registered else "در انتظار ثبت IP")
    body = PAGE.substitute({key: html.escape(value) for key, value in fields.items()},
                           register=register, recovery=recovery).encode()
    policy = ("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
              "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'\r\n")
    await send(writer, status, "text/html; charset=utf-8", body, policy=policy)


def header(lines, name):
    values = [line.partition(b":")[2].strip() for line in lines if line.partition(b":")[0].lower() == name]
    return values[0] if len(values) == 1 else b""


def form_proof(token, client, timestamp):
    tag = hmac.digest(FORM_KEY, b"|".join((token, client.encode("ascii"), str(timestamp).encode())), "sha256")
    return f"{timestamp}.{tag.hex()}"


async def valid_form(reader, headers, token, client, origin):
    presented_origin = header(headers, b"origin")
    if presented_origin not in (b"", b"null", origin.encode("ascii")) or header(headers, b"sec-fetch-site") == b"cross-site":
        return False
    kind = header(headers, b"content-type").partition(b";")[0].lower()
    length = header(headers, b"content-length")
    if kind != b"application/x-www-form-urlencoded" or not re.fullmatch(rb"[0-9]{1,3}", length) or int(length) > 128:
        return False
    body = await asyncio.wait_for(reader.readexactly(int(length)), 3)
    match = re.fullmatch(rb"proof=([0-9]{1,12})\.([a-f0-9]{64})", body)
    if not match:
        return False
    timestamp = int(match[1])
    now = int(time.time())
    return (0 <= now - timestamp <= FORM_LIFETIME
            and hmac.compare_digest(body[6:], form_proof(token, client, timestamp).encode()))


async def doh(service, reader, writer, match, headers, client):
    method, token, encoded = match
    auth = {"channel": "doh", "credential": token.decode() if token else None}
    profile = service.authorize(client, **auth)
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
            if result:
                status = "403 Forbidden"
                if (service.authorize(client, rate=False, **auth) == profile
                        and service.consume_usage(profile, "doh", len(packet) + len(result), query=True)):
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
        parts = request.split()
        if origin and len(parts) == 3 and parts[0] == b"GET" and parts[2] in (b"HTTP/1.0", b"HTTP/1.1") and parts[1] in ASSETS:
            filename, kind = ASSETS[parts[1]]
            body = (STATIC / filename).read_bytes()
            await send(writer, "200 OK", kind, body, cache="public, max-age=3600")
            return
        if origin and request == b"GET /node/snapshot HTTP/1.1\r\n":
            key = service.state.get("node_key")
            allowed = key and secrets.compare_digest(header(lines[1:], b"authorization"), ("Bearer " + key).encode())
            payload = json.dumps(service.snapshot()).encode() if allowed else b""
            status = "200 OK" if allowed else "403 Forbidden"
            writer.write((f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n"
                          f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode() + payload)
            await asyncio.wait_for(writer.drain(), 3)
            return
        if origin and request in (b"GET /healthz HTTP/1.1\r\n", b"GET /healthz HTTP/1.0\r\n"):
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n"
                         b"Connection: close\r\nContent-Length: 17\r\n\r\npaqet-dns-ready\r\n")
            await asyncio.wait_for(writer.drain(), 3)
            return
        if origin and (query := DOH.fullmatch(request)):
            await doh(service, reader, writer, query.groups(), lines[1:], client)
            return
        if origin and (test := TEST.fullmatch(request)):
            try:
                report = await service.enroll(test[1].decode("ascii"), client, False)
            except p.Problem:
                report = {}
            if not report.get("registered") or report.get("status") != "active" or not report.get("doh_allowed"):
                await send(writer, "403 Forbidden", "application/dns-message", b"")
                return
            await doh(service, reader, writer, (b"POST", None, None), lines[1:], client)
            return
        match = ROUTE.fullmatch(request)
        if not match or not origin:
            await respond(writer, "لینک پیدا نشد", "لینک ثبت IP را از مدیر سرویس بگیرید.", status="404 Not Found")
            return
        method, token = match.groups()
        if method == b"POST" and not await valid_form(reader, lines[1:], token, client, origin):
            await respond(writer, "درخواست پذیرفته نشد", "لینک اصلی را دوباره از همین اینترنت باز کنید و IP را ثبت کنید.", status="403 Forbidden")
            return
        report = await service.enroll(token.decode("ascii"), client, method == b"POST")
        message = {"exhausted": "حجم این اشتراک تمام شده است.",
                   "meter-unavailable": "سرویس ثبت مصرف موقتاً در دسترس نیست."}.get(report.get("status"))
        if not message:
            message = ("IP ثبت شد. حالا DNS را روی دستگاه تنظیم کن." if method == b"POST"
                       else "از این صفحه می‌توانی شبکه‌ات را ثبت کنی و وضعیت اشتراکت را ببینی.")
        await respond(writer, "DNS اختصاصی بازی", message,
                      portal=report, client=client, proof=form_proof(token, client, int(time.time())))
    except p.Problem as error:
        try:
            await respond(writer, "ثبت IP انجام نشد", str(error), status="409 Conflict")
        except (OSError, asyncio.TimeoutError):
            pass
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()
