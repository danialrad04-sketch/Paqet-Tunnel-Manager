"""A customer-only HTTPS endpoint, separate from the administration server."""
import asyncio
import base64
import binascii
import json
import hmac
import hashlib
import html
import re
import secrets
import ssl
import time

import acme
import panel as p


PORT = 8447
ROUTE = re.compile(rb"(GET|POST) /activate/([a-f0-9]{64}) HTTP/1\.[01]\r\n")
DOH = re.compile(rb"(GET|POST) /dns-query(?:/([a-f0-9]{64}))?(?:\?dns=([A-Za-z0-9_-]+))? HTTP/1\.[01]\r\n")
MAX_QUERY = 4096
FORM_KEY = secrets.token_bytes(32)
FORM_LIFETIME = 600
PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>فعال‌سازی DNS</title>
<style>body{{margin:0;padding:24px;background:#0b0c11;color:#e9fff9;font:16px/1.85 system-ui}}
main{{max-width:440px;margin:9vh auto;padding:26px;background:#121a20;border:1px solid #264039;border-radius:20px}}
h1{{font-size:25px;margin:0 0 12px}}p{{color:#bae2d6}}code{{display:block;direction:ltr;text-align:right;font-size:19px}}
button{{color:#091a15;background:#67e7c7;padding:12px 18px;font:inherit;border:0;border-radius:9px;cursor:pointer}}</style>
<main><h1>{title}</h1><p>{message}</p>{details}{form}</main></html>"""

# Query example.org A through this browser's HTTPS connection. Use a fresh ID per run.
PORTAL_JS = """document.getElementById('check').onclick=async function(){
  const output=document.getElementById('result');
  this.disabled=true;
  const query=Uint8Array.from([0,0,1,0,0,1,0,0,0,0,0,0,7,101,120,97,109,112,108,101,3,111,114,103,0,0,1,0,1]);
  crypto.getRandomValues(query.subarray(0,2));
  const start=performance.now();
  try{
    const reply=await fetch('/dns-query',{method:'POST',headers:{'Content-Type':'application/dns-message'},body:query,cache:'no-store'});
    if(reply.status===403) throw Error('IP این اتصال اجازهٔ استفاده از DNS را ندارد.');
    if(!reply.ok) throw Error('پاسخ HTTP '+reply.status);
    const packet=new Uint8Array(await reply.arrayBuffer());
    if(packet.length<12 || packet[0]!==query[0] || packet[1]!==query[1] || !(packet[2]&128) || (packet[3]&15) || !(packet[6]||packet[7])) throw Error('پاسخ DNS معتبر دریافت نشد.');
    output.textContent='پاسخ DNS از شبکهٔ فعلی در '+Math.round(performance.now()-start)+' ms دریافت شد.';
  }catch(error){output.textContent=error.message;}finally{this.disabled=false;}
};"""
SCRIPT_HASH = base64.b64encode(hashlib.sha256(PORTAL_JS.encode()).digest()).decode()


def context(domain):
    if acme.inspect(domain)["status"] != "ready":
        raise p.Problem("گواهی معتبر دامنهٔ ثبت IP آماده نیست.")
    result = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    result.minimum_version = ssl.TLSVersion.TLSv1_2
    result.load_cert_chain(*acme.paths(domain))
    return result


async def respond(writer, title, message, *, address="", client="", days=None, proof="", portal=None, status="200 OK"):
    details = ''
    if days is not None:
        details = f'<p>زمان باقی‌مانده: {days} روز</p>'
    if portal and "registered" in portal:
        registered = "ثبت شده" if portal["registered"] else "نیازمند ثبت"
        expiry = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(portal["expires"]))
        details += f'<p>پلن {html.escape(portal["plan"])} · IP {registered}</p><p>پایان اشتراک <code>{expiry}</code></p>'
        if portal.get("secondary"):
            details += f'<p>DNS دوم <code>{html.escape(portal["secondary"])}</code></p>'
    if address:
        details += f'<p>DNS اصلی <code>{html.escape(address)}</code></p>'
    if client:
        details += f'<p>IP فعلی <code>{html.escape(client)}</code></p>'
    button = (f'<form method="post"><input type="hidden" name="proof" value="{proof}">'
              '<button type="submit">ثبت IP فعلی</button></form>') if proof else ''
    if portal and "registered" in portal:
        button += ('<p><button id="check" type="button">آزمون DNS از همین مرورگر (DoH)</button></p>'
                   '<p role="status" id="result"></p><script>' + PORTAL_JS + '</script>')
    body = PAGE.format(title=html.escape(title), message=html.escape(message), details=details, form=button).encode()
    headers = (f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body)}\r\n"
               "Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n"
               f"Content-Security-Policy: connect-src 'self'; script-src 'sha256-{SCRIPT_HASH}'; default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'\r\n"
               "Connection: close\r\n\r\n").encode("ascii")
    writer.write(headers + body)
    await asyncio.wait_for(writer.drain(), 3)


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
    method, token, encoded = match.groups()
    auth = {"credential": token.decode()} if token else {}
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
            if result and service.authorize(client, rate=False, **auth) == profile:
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
            await doh(service, reader, writer, query, lines[1:], client)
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
        await respond(writer, "IP ثبت شد" if method == b"POST" else "فعال‌سازی DNS اختصاصی",
                      "DNS زیر را در تنظیمات دستگاه وارد کنید." if method == b"POST" else
                      "گوشی و دستگاه بازی را به یک اینترنت مشترک وصل کنید. سپس IP فعلی را ثبت کنید.",
                      portal=report, address=report["address"], client=client, days=report["days"],
                      proof=form_proof(token, client, int(time.time())) if method == b"GET" else "")
    except p.Problem as error:
        try:
            await respond(writer, "ثبت IP انجام نشد", str(error), status="409 Conflict")
        except (OSError, asyncio.TimeoutError):
            pass
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()
