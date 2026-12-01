"""Subscriber-scoped DNS and a fixed-policy TLS gateway for selected services."""
import asyncio
from collections import Counter, OrderedDict
import ipaddress
import json
import logging
import re
import secrets
import ssl
import time

import dns.exception
import dns.flags
import dns.message
import dns.name
import dns.opcode
import dns.rdataclass
import dns.rcode
import dns.rdatatype
import dns.rrset

import panel as p


DNS_PORT = 53
TLS_PORT = 443
UDP_LIMIT = 1232
MAX_PACKET = 4096
MAX_WORK = 192
UPSTREAMS = {
    "cloudflare": ("1.1.1.1", "cloudflare-dns.com"),
    "quad9": ("9.9.9.9", "dns.quad9.net"),
}
SERVICES = {
    "playstation": ("PlayStation", ("playstation.com", "playstation.net", "pscdn.co", "sonyentertainmentnetwork.com")),
    "xbox": ("Xbox", ("xbox.com", "xboxlive.com", "gamepass.com")),
    "steam": ("Steam", ("steampowered.com", "steamcommunity.com", "steamstatic.com", "valvesoftware.com")),
    "epic": ("Epic Games", ("epicgames.com",)),
    "battle": ("Battle.net", ("battle.net", "blizzard.com")),
}
HOSTNAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
REDIRECT_TYPES = {dns.rdatatype.A, dns.rdatatype.AAAA, dns.rdatatype.SVCB, dns.rdatatype.HTTPS}


def ipv4(value, *, public=False):
    address = ipaddress.IPv4Address(value)
    if address.is_multicast or address.is_reserved or (public and not address.is_global):
        raise ValueError("invalid IPv4")
    return str(address)


def approved_host(host, services):
    return bool(HOSTNAME.fullmatch(host)) and any(host == domain or host.endswith("." + domain)
               for key in services for domain in SERVICES[key][1])


def client_hello_name(hello):
    """Read the SNI extension from the body of a TLS ClientHello."""
    position = 0

    def take(size):
        nonlocal position
        if position + size > len(hello):
            raise ValueError("truncated ClientHello")
        part = hello[position:position + size]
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
        if (len(data) < 6 or int.from_bytes(data[:2], "big") != len(data) - 2
                or data[2] != 0 or int.from_bytes(data[3:5], "big") != len(data) - 5):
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
        if header[0] != 22 or header[1] != 3 or not 1 <= length <= 16384 or len(records) + length > 65536:
            raise ValueError("invalid TLS record")
        record = await reader.readexactly(length)
        records.extend(header + record)
        handshake.extend(record)
        if len(handshake) >= 4:
            if handshake[0] != 1:
                raise ValueError("expected ClientHello")
            length = int.from_bytes(handshake[1:4], "big")
            if len(handshake) >= length + 4:
                return client_hello_name(handshake[4:4 + length]), records
    raise ValueError("ClientHello limit exceeded")


def redirected(query, address):
    reply = dns.message.make_response(query)
    reply.flags |= dns.flags.RA
    if query.question[0].rdtype == dns.rdatatype.A:
        reply.answer.append(dns.rrset.from_text(query.question[0].name, 30, "IN", "A", address))
    return reply


class DatagramDNS(asyncio.DatagramProtocol):
    def __init__(self, service):
        self.service = service

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, client):
        profile = self.service.authorize(client[0])
        if profile and len(data) <= UDP_LIMIT and self.service.work < MAX_WORK:
            self.service.work += 1
            asyncio.create_task(self.respond(data, client, profile))

    async def respond(self, data, client, profile):
        try:
            response = await self.service.answer(data, profile, udp=True)
            if response and not self.transport.is_closing() and self.service.authorize(client[0], rate=False) == profile:
                self.transport.sendto(response, client)
        except OSError:
            pass
        finally:
            self.service.work -= 1


class GamingDNS:
    def __init__(self, directory, loop, demo=False, *, dns_port=DNS_PORT, tls_port=TLS_PORT):
        self.file = directory / "gaming-dns.json"
        self.loop, self.demo = loop, demo
        self.dns_port, self.tls_port = dns_port, tls_port
        self.lock = asyncio.Lock()
        self.ssl = ssl.create_default_context()
        self.state = {"settings": {"enabled": False, "bind": "", "address": "", "upstream": "cloudflare",
                                   "services": []}, "customers": {}}
        if not demo and self.file.exists():
            self.state = json.loads(self.file.read_text())
        self.listeners = ()
        self.clients = {}
        self.index = self.address_index(self.state)
        self.last_error = ""
        self.work = 0
        self.counts = Counter()
        self.tokens = {}
        self.cache = OrderedDict()
        self.upstream_retry = {}
        self.local_addresses = set()

    async def start(self):
        async with self.lock:
            if self.state["settings"]["enabled"] and not self.listeners:
                try:
                    self.local_addresses = set(await asyncio.to_thread(self.host_addresses))
                    self.listeners = await self.bind(self.state["settings"])
                except OSError:
                    self.last_error = "درگاه DNS یا HTTPS در دسترس نیست. آدرس و اشغال بودن پورت‌ها را بررسی کنید."
                    logging.warning("Gaming DNS listener could not start")

    def call(self, operation, *args):
        future = asyncio.run_coroutine_threadsafe(getattr(self, operation)(*args), self.loop)
        return future.result(12)

    def commit(self, state):
        if not self.demo:
            p.atomic(self.file, json.dumps(state, ensure_ascii=False), 0o600)
        self.state = state
        self.index = self.address_index(state)

    @staticmethod
    def address_index(state):
        return {address: key for key, row in state["customers"].items() for address in row["addresses"]}

    async def bind(self, settings):
        if self.demo or not settings["enabled"]:
            return ()
        host = settings["bind"]
        listeners = []
        try:
            udp, _ = await self.loop.create_datagram_endpoint(lambda: DatagramDNS(self), local_addr=(host, self.dns_port))
            listeners.append(udp)
            listeners.append(await asyncio.start_server(self.tcp_dns, host, self.dns_port, backlog=64))
            if settings["services"]:
                listeners.append(await asyncio.start_server(self.gateway, host, self.tls_port, backlog=64))
        except (OSError, asyncio.CancelledError):
            for listener in listeners:
                listener.close()
            raise
        return tuple(listeners)

    def close_listeners(self):
        for listener in self.listeners:
            listener.close()
        self.listeners = ()

    async def save_settings(self, data):
        enabled = data.get("enabled") is True
        upstream = data.get("upstream", "cloudflare")
        services = data.get("services", [])
        if (not isinstance(upstream, str) or upstream not in UPSTREAMS or not isinstance(services, list)
                or len(services) > len(SERVICES) or any(not isinstance(key, str) or key not in SERVICES for key in services)):
            raise p.Problem("بالادست یا بستهٔ سرویس معتبر نیست.")
        bind, address = data.get("bind", ""), data.get("address", "")
        try:
            if bind or enabled:
                bind = ipv4(bind)
                if bind == "0.0.0.0" or ipaddress.IPv4Address(bind).is_loopback and not self.demo:
                    raise ValueError("explicit IPv4 required")
            if address or enabled:
                address = ipv4(address, public=True)
        except (ValueError, TypeError) as error:
            raise p.Problem("آدرس IPv4 رابط و IPv4 عمومی سرویس را وارد کنید.") from error
        choice = {"enabled": enabled, "bind": bind, "address": address, "upstream": upstream,
                  "services": sorted(set(services))}
        async with self.lock:
            previous = self.state["settings"]
            addresses = await asyncio.to_thread(self.host_addresses) if enabled else []
            layout = lambda config: (config["enabled"], config["bind"], bool(config["services"]))
            rebind = layout(previous) != layout(choice) or (enabled and not self.listeners)
            if rebind:
                self.close_listeners()
                await asyncio.sleep(0)  # let the UDP transport finish closing before rebinding
            try:
                if rebind:
                    self.listeners = await self.bind(choice)
                self.commit({**self.state, "settings": choice})
            except OSError as error:
                if rebind:
                    self.close_listeners()
                    await asyncio.sleep(0)
                    try:
                        self.listeners = await self.bind(previous)
                    except OSError:
                        self.last_error = "بازگشایی شنوندهٔ قبلی ناموفق بود."
                raise p.Problem("اعمال نشد. آزاد بودن پورت TCP و UDP ۵۳ و در صورت نیاز TCP ۴۴۳ را بررسی کنید.") from error
            self.last_error = ""
            self.cache.clear()
            self.local_addresses = set(addresses)
            if not enabled or previous["services"] != choice["services"]:
                for writer in self.clients:
                    writer.close()
        return await self.view()

    async def customer(self, data):
        async with self.lock:
            customers = self.state["customers"].copy()
            action, key = data.get("action"), data.get("id")
            current = customers.get(key) if isinstance(key, str) else None
            if action == "save":
                label = data.get("label", "")
                if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80 or not label.strip().isprintable():
                    raise p.Problem("نام مشتری بین ۱ تا ۸۰ نویسه لازم است.")
                if key is not None and current is None:
                    raise p.Problem("مشتری پیدا نشد.")
                if len(customers) >= 250 and current is None:
                    raise p.Problem("حداکثر ۲۵۰ مشتری قابل ثبت است.")
                addresses = data.get("addresses")
                if not isinstance(addresses, list) or not 1 <= len(addresses) <= 3:
                    raise p.Problem("از یک تا سه IPv4 عمومی ثبت کنید.")
                try:
                    if any(not isinstance(value, str) for value in addresses):
                        raise ValueError("invalid IPv4")
                    addresses = sorted({ipv4(address.strip(), public=True) for address in addresses})
                except (ValueError, TypeError) as error:
                    raise p.Problem("IPv4 عمومی مشتری معتبر نیست.") from error
                if any(set(addresses) & set(row["addresses"]) for name, row in customers.items() if name != key):
                    raise p.Problem("یکی از IPها قبلاً برای مشتری دیگری ثبت شده است.")
                now = time.time()
                raw_days = data.get("days", "")
                expires = current["expires"] if current else now
                if raw_days != "" or current is None:
                    days = p.number(raw_days, 1, 366, "مدت تمدید به روز")
                    expires = max(expires, now) + days * 86400
                key = key or secrets.token_hex(8)
                customers[key] = {"label": label.strip(), "addresses": addresses, "expires": expires,
                                  "enabled": current["enabled"] if current else True}
            elif current is None:
                raise p.Problem("مشتری پیدا نشد.")
            elif action == "toggle":
                customers[key] = {**current, "enabled": not current["enabled"]}
            elif action == "delete":
                customers.pop(key)
            else:
                raise p.Problem("عملیات مشتری معتبر نیست.")
            self.commit({**self.state, "customers": customers})
            if current and (action != "save" or current["addresses"] != customers[key]["addresses"]):
                for writer, owner in self.clients.items():
                    if owner == key:
                        writer.close()
            if action == "delete":
                self.counts.pop(key, None)
                self.tokens.pop(key, None)
        return await self.view()

    async def view(self):
        now = time.time()
        rows = [{"id": key, **row, "queries": self.counts[key], "expired": row["expires"] <= now}
                for key, row in self.state["customers"].items()]
        return {"settings": self.state["settings"], "online": bool(self.listeners), "demo": self.demo,
                "services": [{"id": key, "label": item[0]} for key, item in SERVICES.items()],
                "error": self.last_error, "customers": rows}

    def authorize(self, address, *, rate=True):
        if not self.state["settings"]["enabled"]:
            return None
        key = self.index.get(address)
        customer = self.state["customers"].get(key)
        if not customer or not customer["enabled"] or customer["expires"] <= time.time():
            return None
        if rate:
            tick = time.monotonic()
            tokens, last = self.tokens.get(key, (48, tick))
            tokens = min(48, tokens + max(0, tick - last) * 24)
            self.tokens[key] = max(0, tokens - 1), tick
            if tokens < 1:
                return None
        return key

    async def resolver(self, query, primary, *, use_cache=True):
        question = query.question[0]
        cache_key = (primary, question.name, question.rdtype, query.flags, query.ednsflags, query.edns)
        if not use_cache or query.edns >= 0 and query.options:
            cache_key = None  # options such as ECS or cookies can vary by request
        now = self.loop.time()
        if cache_key is not None and cache_key in self.cache:
            stored, cached_at, expires = self.cache.pop(cache_key)
            if now < expires:
                self.cache[cache_key] = stored, cached_at, expires
                reply = dns.message.from_wire(stored)
                reply.id = query.id
                reply.question = query.question
                for item in (*reply.answer, *reply.authority, *reply.additional):
                    item.ttl = max(0, item.ttl - int(now - cached_at))
                return reply
        secondary = next(key for key in UPSTREAMS if key != primary)
        order = (secondary, primary) if use_cache and now < self.upstream_retry.get(primary, 0) else (primary, secondary)
        for upstream in order:
            try:
                reply = await asyncio.wait_for(self.query_tls(query, upstream), 2.5)
            except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, dns.exception.DNSException):
                self.upstream_retry[upstream] = self.loop.time() + 20
                continue
            if reply.rcode() in (dns.rcode.SERVFAIL, dns.rcode.REFUSED):
                continue
            self.upstream_retry.pop(upstream, None)
            ttl = min((item.ttl for item in (*reply.answer, *reply.authority, *reply.additional)), default=0)
            if cache_key is not None and 0 < ttl and reply.rcode() == dns.rcode.NOERROR and reply.answer and not reply.flags & dns.flags.TC:
                try:
                    self.cache[cache_key] = reply.to_wire(max_size=MAX_PACKET), now, now + min(ttl, 300)
                except dns.exception.DNSException:
                    pass
                if len(self.cache) > 512:
                    self.cache.popitem(last=False)
            return reply
        return None

    async def query_tls(self, query, upstream):
        host, server_name = UPSTREAMS[upstream]
        reader, writer = await asyncio.open_connection(host, 853, ssl=self.ssl, server_hostname=server_name)
        try:
            packet = query.to_wire()
            writer.write(len(packet).to_bytes(2, "big") + packet)
            await writer.drain()
            size = int.from_bytes(await reader.readexactly(2), "big")
            reply = dns.message.from_wire(await reader.readexactly(size))
            if not query.is_response(reply):
                raise ValueError("unexpected upstream DNS message")
            return reply
        finally:
            writer.close()

    async def answer(self, data, profile, *, udp=False):
        try:
            query = dns.message.from_wire(data)
            if (query.flags & dns.flags.QR or query.opcode() != dns.opcode.QUERY or len(query.question) != 1
                    or query.question[0].rdclass != dns.rdataclass.IN or query.question[0].rdtype in
                    (dns.rdatatype.ANY, dns.rdatatype.AXFR, dns.rdatatype.IXFR) or query.had_tsig):
                return None
            name = query.question[0].name.to_text(omit_final_dot=True).lower()
            record_type = query.question[0].rdtype
            settings = self.state["settings"]
            if record_type in REDIRECT_TYPES and approved_host(name, settings["services"]):
                reply = redirected(query, settings["address"])
            else:
                reply = await self.resolver(query, settings["upstream"])
            if reply is None:
                reply = dns.message.make_response(query)
                reply.set_rcode(dns.rcode.SERVFAIL)
            limit = max(512, min(UDP_LIMIT, query.payload)) if udp else 65535
            try:
                packet = reply.to_wire(max_size=limit)
            except dns.exception.TooBig:
                reply = dns.message.make_response(query)
                reply.flags |= dns.flags.RA | dns.flags.TC
                packet = reply.to_wire(max_size=limit)
            self.counts[profile] += 1
            return packet
        except (ValueError, dns.exception.DNSException, UnicodeError):
            return None

    async def tcp_dns(self, reader, writer):
        acquired = False
        try:
            if self.work >= MAX_WORK:
                return
            self.work += 1
            acquired = True
            address = writer.get_extra_info("peername")[0]
            for _ in range(64):
                profile = self.authorize(address)
                if not profile:
                    return
                size = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), 5), "big")
                if not 12 <= size <= MAX_PACKET:
                    return
                response = await self.answer(await asyncio.wait_for(reader.readexactly(size), 3), profile)
                if not response or self.authorize(address, rate=False) != profile:
                    return
                writer.write(len(response).to_bytes(2, "big") + response)
                await asyncio.wait_for(writer.drain(), 5)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            if acquired:
                self.work -= 1

    async def remote_ips(self, name, settings):
        result = await self.resolver(dns.message.make_query(name, "A"), settings["upstream"])
        own = self.local_addresses | {settings["address"], settings["bind"]}
        if result is None:
            return []
        current = dns.name.from_text(name)
        answer = None
        for _ in range(8):
            answer = next((record for record in result.answer if record.name == current and record.rdtype == dns.rdatatype.A), None)
            if answer is not None:
                break
            alias = next((record for record in result.answer if record.name == current and record.rdtype == dns.rdatatype.CNAME), None)
            if not alias:
                return []
            current = alias[0].target
        if not answer:
            return []
        addresses = []
        for record in answer:
            try:
                candidate = ipv4(record.address, public=True)
            except ValueError:
                continue
            if candidate not in own:
                addresses.append(candidate)
        return addresses[:3]

    async def gateway(self, reader, writer):
        remote = None
        try:
            client_ip = writer.get_extra_info("peername")[0]
            profile = self.authorize(client_ip)
            if len(self.clients) >= MAX_WORK or not profile:
                return
            self.clients[writer] = profile
            host, hello = await asyncio.wait_for(read_hello(reader), 4)
            settings = self.state["settings"]
            if not approved_host(host, settings["services"]):
                return
            for address in await self.remote_ips(host, settings):
                try:
                    upstream, remote = await asyncio.wait_for(asyncio.open_connection(address, 443), 3)
                    break
                except (OSError, asyncio.TimeoutError):
                    continue
            if remote is None or self.authorize(client_ip, rate=False) != profile or writer.is_closing():
                return
            remote.write(hello)
            await asyncio.wait_for(remote.drain(), 10)

            async def pump(source, destination):
                while self.authorize(client_ip, rate=False) == profile:
                    limit = min(120, self.state["customers"][profile]["expires"] - time.time())
                    chunk = await asyncio.wait_for(source.read(32768), limit)
                    if not chunk:
                        break
                    if self.authorize(client_ip, rate=False) != profile:
                        return
                    destination.write(chunk)
                    await asyncio.wait_for(destination.drain(), 30)
                if destination.can_write_eof():
                    destination.write_eof()

            tasks = (asyncio.create_task(pump(reader, remote)), asyncio.create_task(pump(upstream, writer)))
            try:
                await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        except (ValueError, dns.exception.DNSException, OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            self.clients.pop(writer, None)
            writer.close()
            if remote:
                remote.close()

    def host_addresses(self):
        if self.demo:
            return ["192.0.2.10"]
        reply = p.run("ip", "-j", "-4", "addr", "show", required=False)
        if reply.returncode:
            return []
        return list(dict.fromkeys(item["local"] for interface in json.loads(reply.stdout)
                                  for item in interface.get("addr_info", [])
                                  if item.get("scope") == "global" and "local" in item))

    async def suggest(self, panel_address):
        addresses = await asyncio.to_thread(self.host_addresses)
        public = ""
        for candidate in (*addresses, panel_address):
            try:
                public = ipv4(candidate, public=True)
                break
            except (TypeError, ValueError):
                continue
        bind = public if public in addresses else addresses[0] if len(addresses) == 1 else ""
        return {"addresses": addresses, "bind": bind, "public": public}

    async def check(self, upstream=None):
        settings = self.state["settings"]
        primary = upstream if isinstance(upstream, str) and upstream in UPSTREAMS else settings["upstream"]
        start = self.loop.time()
        if self.demo:
            upstream = True
        else:
            upstream = bool(await self.resolver(dns.message.make_query("example.org", "A"), primary, use_cache=False))
        return {"addresses": await asyncio.to_thread(self.host_addresses), "upstream": upstream,
                "ms": round((self.loop.time() - start) * 1000)}
