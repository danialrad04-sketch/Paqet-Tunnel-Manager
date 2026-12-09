"""Subscriber-scoped DNS and a fixed-policy TLS gateway for selected services."""
import asyncio
import errno
import http.client
import ipaddress
import json
import logging
import queue
import re
import secrets
import socket
import ssl
import time
from collections import Counter, deque
from concurrent.futures import TimeoutError as FutureTimeout
from statistics import median

import acme
import dns.exception
import dns.flags
import dns.message
import dns.name
import dns.rcode
import dns.rdatatype
import dns.rrset
import dns_activation
import dns_game
import dns_link
import dns_ops
import panel_common as p
from dns_cache import ResolverCache
from dns_catalog import GROUPS, HOSTNAME, SERVICES, catalog
from dns_catalog import approved_host as approved_host
from dns_protocol import (
    MAX_WORK,
    UDP_LIMIT,
    DatagramDNS,
    parse_query,
    pipe,
    read_hello,
    redirected,
)
from dns_subscribers import ACCESS, UsageLedger, subscriber_options
from stream_io import ProbeTLS, read_probe_header

DNS_PORT = 53
TLS_PORT = 443
ORIGIN_PORT = 24553
MAX_PACKET = 4096
PLANS = {"trial": ("آزمایشی", 7), "monthly": ("ماهانه", 30), "quarterly": ("سه‌ماهه", 90), "custom": ("سفارشی", None)}
UPSTREAMS = {
    "cloudflare": ("1.1.1.1", "cloudflare-dns.com"),
    "quad9": ("9.9.9.9", "dns.quad9.net"),
    "quad9_alt": ("149.112.112.112", "dns.quad9.net"),
}
RESOLVER_PROFILES = {
    "cloudflare": ("cloudflare", "quad9"),
    "quad9": ("quad9", "cloudflare"),
    "quad9_secure": ("quad9", "quad9_alt"),
}
REDIRECT_TYPES = {dns.rdatatype.A, dns.rdatatype.AAAA, dns.rdatatype.SVCB, dns.rdatatype.HTTPS}


def percentile(samples, percent):
    ordered = sorted(samples)
    return ordered[(percent * len(ordered) - 1) // 100] if ordered else None


def ipv4(value, *, public=False):
    address = ipaddress.IPv4Address(value)
    if address.is_multicast or address.is_reserved or (public and not address.is_global):
        raise ValueError("invalid IPv4")
    return str(address)


def pairing_profile(value):
    if not isinstance(value, dict) or value.get("format") != "paqet-gaming-dns-v1":
        raise p.Problem("فایل اتصال DNS خارج معتبر نیست.")
    key = value.get("key")
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
        raise p.Problem("کلید فایل اتصال DNS معتبر نیست.")
    port = p.number(value.get("port"), 1024, 65535, "پورت گیرندهٔ خارج")
    return port, key


class ResolverHTTPS(http.client.HTTPSConnection):
    def __init__(self, address, name, context):
        super().__init__(name, timeout=1.6, context=context)
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except OSError:
            raw.close()
            raise


class GamingDNS(dns_ops.DNSOperations):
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
        self.origin_clients = set()
        self.activation_clients = 0
        self.activation_context = None
        self.certificate_job = None
        self.index = self.address_index(self.state)
        self.usage = UsageLedger(directory / "gaming-dns-usage.json", loop, demo=demo)
        self.usage.reconcile(self.state["customers"])
        self.last_error = ""
        self.work = 0
        self.response_codes = Counter()
        self.response_times = deque(maxlen=256)
        self.last_check = None
        self.tokens = {}
        self.cache = ResolverCache(loop.time)
        self.game_stats = Counter()
        self.sync_time, self.sync_error, self.replica_task = 0, "", None
        self.https_idle = {key: queue.LifoQueue(maxsize=4) for key in UPSTREAMS}
        self.dns_preference = {}
        self.route_health = {}
        self.last_route = {}
        self.local_addresses = set()
        self.recent = deque(maxlen=240)
        self.site_checks = {}
        self.site_tasks = {}

    async def start(self):
        if self.replica_task is None:
            self.replica_task = asyncio.create_task(self.replica_loop())
        async with self.lock:
            if self.state["settings"]["enabled"] and not self.listeners:
                try:
                    self.local_addresses = set(await asyncio.to_thread(self.host_addresses))
                    self.listeners = await self.bind(self.state["settings"])
                except p.Problem as error:
                    self.last_error = str(error)
                    logging.warning("Gaming DNS listener could not start")

    async def stop(self):
        self.close_listeners()
        if self.replica_task is not None:
            self.replica_task.cancel()
        self.usage.flush()

    def call(self, operation, *args):
        future = asyncio.run_coroutine_threadsafe(getattr(self, operation)(*args), self.loop)
        try:
            return future.result(12)
        except FutureTimeout as error:
            future.cancel()
            raise p.Problem("پاسخ سرویس DNS بیش از حد طول کشید.") from error

    def commit(self, state):
        if not self.demo:
            p.atomic(self.file, json.dumps(state, ensure_ascii=False), 0o600)
        self.state = state
        self.index = self.address_index(state)
        self.usage.reconcile(state["customers"])

    @staticmethod
    def address_index(state):
        return {address: key for key, row in state["customers"].items()
                for address in (*row["addresses"], row.get("activation_ip")) if address}

    async def bind(self, settings):
        if self.demo or not settings["enabled"]:
            return ()
        host = settings["bind"]
        listeners = []
        try:
            if settings.get("mode") == "origin":
                port = settings["origin_port"]
                detail = f"127.0.0.1:{port} · TCP"
                return (await asyncio.start_server(self.origin, "127.0.0.1", port, backlog=64),)
            detail = f"{host}:{self.dns_port} · UDP"
            udp, _ = await self.loop.create_datagram_endpoint(lambda: DatagramDNS(self), local_addr=(host, self.dns_port))
            listeners.append(udp)
            detail = f"{host}:{self.dns_port} · TCP"
            listeners.append(await asyncio.start_server(self.tcp_dns, host, self.dns_port, backlog=64))
            for rule in settings.get("game_rules", []):
                detail = f"{host}:{rule['port']} · UDP"
                udp, _ = await self.loop.create_datagram_endpoint(
                    lambda r=rule: dns_game.GameIngress(self, settings, r), local_addr=(host, rule["port"]))
                listeners.append(udp)
            if settings["services"] or settings.get("custom_https"):
                detail = f"{host}:{self.tls_port} · TCP"
                listeners.append(await asyncio.start_server(self.gateway, host, self.tls_port, backlog=64))
            if settings.get("activation_domain"):
                detail = f"{host}:{dns_activation.PORT} · TCP"
                context = dns_activation.context(settings["activation_domain"])
                listeners.append(await asyncio.start_server(self.activation, host, dns_activation.PORT, ssl=context,
                                                            limit=4096, ssl_handshake_timeout=5, backlog=32))
                self.activation_context = context
        except (OSError, asyncio.CancelledError, p.Problem) as error:
            for listener in listeners:
                listener.close()
            if isinstance(error, OSError):
                cause = {errno.EADDRINUSE: "سوکت در حال استفاده است", errno.EADDRNOTAVAIL: "این IP روی میزبان وجود ندارد",
                         errno.EACCES: "مجوز شنود وجود ندارد"}.get(error.errno, "باز کردن سوکت ناموفق بود")
                raise p.Problem(f"{detail} — {cause}") from error
            raise
        return tuple(listeners)

    def close_listeners(self):
        for listener in self.listeners:
            listener.close()
        self.listeners = ()
        self.activation_context = None

    async def save_settings(self, data):
        enabled = data.get("enabled") is True
        mode = data.get("mode", "direct")
        if mode not in ("direct", "entry", "origin"):
            raise p.Problem("نوع راه‌اندازی معتبر نیست.")
        upstream = data.get("upstream", "cloudflare")
        services = data.get("services", [])
        if (not isinstance(upstream, str) or upstream not in RESOLVER_PROFILES or not isinstance(services, list)
                or len(services) > len(SERVICES) or any(not isinstance(key, str) or key not in SERVICES for key in services)):
            raise p.Problem("بالادست یا بستهٔ سرویس معتبر نیست.")
        bind, address = ("", "") if mode == "origin" else (data.get("bind", ""), data.get("address", ""))
        try:
            if bind or enabled and mode != "origin":
                bind = ipv4(bind)
                if bind == "0.0.0.0" or ipaddress.IPv4Address(bind).is_loopback and not self.demo:
                    raise ValueError("explicit IPv4 required")
            if address or enabled and mode != "origin":
                address = ipv4(address, public=True)
        except (ValueError, TypeError) as error:
            raise p.Problem("آدرس IPv4 رابط و IPv4 عمومی سرویس را وارد کنید.") from error
        choice = {"enabled": enabled, "bind": bind, "address": address, "upstream": upstream, "mode": mode,
                  "services": sorted(set(services)), "log_sites": mode != "origin" and data.get("log_sites") is True}
        if mode == "entry":
            previous = self.state["settings"]
            path = data.get("dns_path", previous.get("dns_path", "tunnel"))
            domains = data.get("tunnel_domains", previous.get("tunnel_domains", []))
            if path not in ("tunnel", "split") or not isinstance(domains, list) or len(domains) > 128:
                raise p.Problem("مسیر DNS یا فهرست دامنه‌های خارج معتبر نیست. تا ۱۲۸ دامنه وارد کنید.")
            choice.update(dns_path=path, tunnel_domains=sorted({self.activation_domain(host) for host in domains}))
        choice["custom_https"] = data.get("custom_https", self.state["settings"].get("custom_https")) is True
        watched = data.get("watch_sites", self.state["settings"].get("watch_sites", [])) if mode == "entry" else []
        if not isinstance(watched, list) or len(watched) > 24:
            raise p.Problem("حداکثر ۲۴ دامنهٔ پایش خودکار قابل ثبت است.")
        choice["watch_sites"] = sorted({self.activation_domain(host) for host in watched})
        secondary = data.get("secondary", self.state["settings"].get("secondary", ""))
        try:
            if secondary and mode != "origin":
                choice["secondary"] = ipv4(secondary, public=True)
                if choice["secondary"] == address:
                    raise ValueError()
        except (TypeError, ValueError) as error:
            raise p.Problem("IP ورودی دوم باید عمومی و مستقل باشد.") from error
        raw = data.get("game_rules", self.state["settings"].get("game_rules", []))
        if not isinstance(raw, list) or len(raw) > 8:
            raise p.Problem("حداکثر هشت مسیر بازی قابل ثبت است.")
        rules = []
        for item in raw:
            if not isinstance(item, dict) or mode == "direct":
                raise p.Problem("مسیر UDP به ورودی و گیرندهٔ تونلی نیاز دارد.")
            host = self.activation_domain(item.get("host"))
            port = p.number(item.get("port"), 1024, 65535, "پورت UDP بازی")
            if any(r["port"] == port or r["host"] == host for r in rules):
                raise p.Problem("پورت و دامنهٔ هر مسیر باید مستقل باشند.")
            rule = {"host": host, "port": port}
            if mode == "origin":
                try:
                    rule["target"] = "echo" if item.get("target") == "echo" else ipv4(item.get("target"), public=True)
                except (TypeError, ValueError) as error:
                    raise p.Problem("گیرنده به IPv4 عمومی مقصد بازی نیاز دارد.") from error
            rules.append(rule)
        choice["game_rules"] = rules
        domain = data.get("activation_domain", "") if mode != "origin" else ""
        if domain:
            choice["activation_domain"] = self.activation_domain(domain)
            if enabled and not self.demo and acme.inspect(choice["activation_domain"])["status"] != "ready":
                raise p.Problem("برای ثبت خودکار IP ابتدا گواهی دامنه را دریافت کنید.")
        async with self.lock:
            previous = self.state["settings"]
            if self.state.get("replica") and (mode == "origin" or choice["services"] != previous["services"]):
                raise p.Problem("نود دوم بسته‌ها را از ورودی اصلی دریافت می‌کند. ابتدا همگام‌سازی را قطع کنید.")
            if mode == "origin":
                port = p.number(data.get("origin_port") or ORIGIN_PORT, 1024, 65535, "پورت گیرنده")
                choice.update(origin_port=port, key=previous.get("key") if previous.get("mode") == "origin" else None)
                choice["key"] = choice["key"] or secrets.token_hex(32)
            if mode == "entry":
                choice.update(self.parse_entry(data, previous if previous.get("mode") == "entry" else {}))
                backup = data.get("backup", previous.get("backup"))
                if backup is not None:
                    if not isinstance(backup, dict):
                        raise p.Problem("مسیر پشتیبان معتبر نیست.")
                    choice["backup"] = self.parse_entry(backup, previous.get("backup") or {})
                    standby = choice["backup"]
                    if choice["link_port"] == standby["link_port"] or choice["key"] == standby["key"] or (
                            choice["tunnel"] and choice["tunnel"] == standby["tunnel"]):
                        raise p.Problem("مسیر پشتیبان به گیرنده و پورت محلی جداگانه نیاز دارد.")
                if enabled:
                    await self.check_entry_settings(choice, previous)
            addresses = await asyncio.to_thread(self.host_addresses) if enabled else []
            layout = lambda config: (config["enabled"], config.get("mode", "direct"), config["bind"],
                                     bool(config["services"] or config.get("custom_https")), config.get("origin_port"), config.get("activation_domain"),
                                     config.get("game_rules", []), config.get("link_port"), config.get("key"), config.get("backup"))
            rebind = layout(previous) != layout(choice) or (enabled and not self.listeners)
            if rebind:
                self.close_listeners()
                await asyncio.sleep(0)  # let the UDP transport finish closing before rebinding
            try:
                if rebind:
                    self.listeners = await self.bind(choice)
                next_state = {**self.state, "settings": choice}
                if previous["services"] != choice["services"]:
                    next_state.update(previous_policy=self.state.get("policy", []), previous_services=previous["services"],
                                      revision=self.state.get("revision", 0) + 1,
                                      audit=dns_ops.event(self.state, "packages", str(len(choice["services"]))))
                self.commit(next_state)
            except (OSError, p.Problem) as error:
                if rebind:
                    self.close_listeners()
                    await asyncio.sleep(0)
                    try:
                        self.listeners = await self.bind(previous)
                    except p.Problem:
                        self.last_error = "بازگشایی شنوندهٔ قبلی ناموفق بود."
                if isinstance(error, p.Problem):
                    raise
                raise p.Problem("ذخیرهٔ تنظیمات DNS ناموفق بود.") from error
            self.last_error = ""
            if not choice["log_sites"]:
                self.recent.clear()
            self.local_addresses = set(addresses)
            if previous != choice:
                self.site_checks.clear()
                self.last_check = None
                self.cache.clear()
                self.dns_preference.clear()
                self.route_health.clear()
                self.last_route.clear()
                for writer in (*self.clients, *self.origin_clients):
                    writer.close()
        return await self.view()

    @staticmethod
    def parse_entry(data, previous):
        if data.get("profile") is not None:
            target, key = pairing_profile(data["profile"])
        elif previous.get("key"):
            target, key = previous["target_port"], previous["key"]
        else:
            raise p.Problem("فایل اتصال گیرندهٔ خارج را وارد کنید.")
        port = p.number(data.get("link_port") or previous.get("link_port"), 1024, 65535, "پورت ورودی تونل در ایران")
        tunnel = data.get("tunnel", previous.get("tunnel", ""))
        if not isinstance(tunnel, str):
            raise p.Problem("نام تونل فعال معتبر نیست.")
        return {"target_port": target, "key": key, "link_port": port, "tunnel": tunnel}

    @staticmethod
    def entry_routes(settings):
        return [("primary", settings), ("backup", settings["backup"])] if settings.get("backup") else [("primary", settings)]

    async def check_entry_settings(self, choice, previous):
        routes = self.entry_routes(choice)
        results = await asyncio.gather(*(self.link_catalog(route) for _, route in routes))
        old = dict(self.entry_routes(previous))
        for (name, route), available in zip(routes, results):
            if available is None:
                # Previously authenticated settings may be saved during a temporary outage.
                known = old.get(name, {})
                if (previous.get("enabled") and previous.get("mode") == "entry"
                        and all(route.get(key) == known.get(key) for key in ("key", "link_port", "target_port"))
                        and (not choice.get("custom_https") or previous.get("custom_https"))
                        and set(choice["services"]) <= set(previous["services"])
                        and all(rule in previous.get("game_rules", []) for rule in choice.get("game_rules", []))):
                    continue
                label = "پشتیبان" if name == "backup" else "اصلی"
                raise p.Problem(f"گیرندهٔ {label} از طریق تونل پاسخ نداد. وضعیت Paqet و فایل اتصال را بررسی کنید.")
            if choice.get("game_rules") and not self.demo:
                try:
                    raw = await asyncio.wait_for(dns_link.request(route["link_port"], route["key"], dns_link.GAME_ROUTES), 3)
                    registered = json.loads(raw)
                except dns_link.ERRORS:
                    registered = []
                for item in choice["game_rules"]:
                    if [item["host"], item["port"]] not in registered:
                        raise p.Problem(f"مسیر UDP {item['host']}:{item['port']} روی گیرنده آماده نیست. ابتدا خارج را تنظیم کنید.")
            if choice.get("custom_https") and not self.demo:
                try:
                    supported = await asyncio.wait_for(dns_link.request(route["link_port"], route["key"], dns_link.MANAGED_CAPS), 2)
                except dns_link.ERRORS:
                    supported = None
                if supported != dns_link.OK:
                    label = "پشتیبان" if name == "backup" else "اصلی"
                    raise p.Problem(f"مسیر HTTPS سفارشی روی گیرندهٔ {label} فعال نیست. ابتدا گیرنده را به‌روز و گزینه را فعال کنید.")
            if missing := set(choice["services"]) - set(available):
                labels = "، ".join(SERVICES[name][0] for name in sorted(missing))
                label = "پشتیبان" if name == "backup" else "اصلی"
                raise p.Problem(f"این بسته‌ها روی گیرندهٔ {label} فعال نیستند: {labels}")

    async def customer(self, data, *, store_order=None):
        async with self.lock:
            if self.state.get("replica"):
                raise p.Problem("مدیریت مشترکان روی ورودی اصلی انجام می‌شود.")
            customers = self.state["customers"].copy()
            action, key = data.get("action"), data.get("id")
            current = customers.get(key) if isinstance(key, str) else None
            if store_order is not None:
                if not isinstance(store_order, str) or not re.fullmatch(r"[a-f0-9]{32}", store_order):
                    raise p.Problem("شناسهٔ سفارش معتبر نیست.")
                key = store_order[:16]
                current = customers.get(key)
                if current is not None and current.get("store_order") != store_order:
                    raise p.Problem("شناسهٔ مشترک قبلاً تخصیص یافته است.")
                if action == "save":
                    if current is not None:
                        return {"id": key}
                    if not self.store_capacity():
                        raise p.Problem("صدور اشتراک روی این ورودی فعلاً ممکن نیست.")
                elif action == "suspend":
                    if current and current["enabled"]:
                        action = "toggle"
                    else:
                        return {"id": key}
            if action == "save":
                label = data.get("label", "")
                if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80 or not label.strip().isprintable():
                    raise p.Problem("نام مشتری بین ۱ تا ۸۰ نویسه لازم است.")
                if key is not None and current is None and store_order is None:
                    raise p.Problem("مشتری پیدا نشد.")
                if len(customers) >= 250 and current is None:
                    raise p.Problem("حداکثر ۲۵۰ مشتری قابل ثبت است.")
                addresses = data.get("addresses")
                if not isinstance(addresses, list) or len(addresses) > 3 or not addresses and not self.activation_base():
                    raise p.Problem("از یک تا سه IPv4 عمومی ثبت کنید یا ثبت IP با لینک را فعال کنید.")
                try:
                    if any(not isinstance(value, str) for value in addresses):
                        raise ValueError("invalid IPv4")
                    addresses = sorted({ipv4(address.strip(), public=True) for address in addresses})
                except (ValueError, TypeError) as error:
                    raise p.Problem("IPv4 عمومی مشتری معتبر نیست.") from error
                if any(self.index.get(address) not in (None, key) for address in addresses):
                    raise p.Problem("یکی از IPها قبلاً برای مشتری دیگری ثبت شده است.")
                now = time.time()
                raw_days = data.get("days", "")
                plan = data.get("plan", current.get("plan", "custom") if current else "custom")
                if not isinstance(plan, str) or plan not in PLANS:
                    raise p.Problem("نوع پلن معتبر نیست.")
                expires = current["expires"] if current else now
                if raw_days != "" or current is None:
                    days = p.number(raw_days, 1, 366, "مدت تمدید به روز")
                    expires = max(expires, now) + days * 86400
                options = subscriber_options(data, current or {}, SERVICES)
                key = key or secrets.token_hex(8)
                customers[key] = {**(current or {}), "label": label.strip(), "addresses": addresses, "expires": expires,
                                  "plan": plan, "enabled": current["enabled"] if current else True, **options}
                if store_order:
                    customers[key]["store_order"] = store_order
                if len(addresses) == 3:
                    customers[key].pop("activation_ip", None)
            elif current is None:
                raise p.Problem("مشتری پیدا نشد.")
            elif action == "toggle":
                customers[key] = {**current, "enabled": not current["enabled"]}
            elif action == "revoke":
                customers[key] = {k: v for k, v in current.items() if k not in ("activation_key", "doh_key")}
            elif action == "delete":
                customers.pop(key)
            else:
                raise p.Problem("عملیات مشتری معتبر نیست.")
            self.commit({**self.state, "customers": customers, "audit": dns_ops.event(self.state, action, key)})
            if current and (action != "save" or any(
                current.get(field) != customers[key].get(field)
                for field in ("addresses", "activation_ip", "quota_bytes", "access", "packages", "usage_epoch")
            )):
                for writer, owner in self.clients.items():
                    if owner == key:
                        writer.close()
            if action == "delete":
                self.tokens.pop(key, None)
        return {"id": key} if store_order else await self.view()

    async def store_change(self, order, action, data):
        return await self.customer({
            "action": action, "days": data.get("days"), "quota_bytes": data.get("quota_bytes"),
            "label": f"DNS · {order[:12]}", "addresses": [],
        }, store_order=order)

    def store_capacity(self):
        settings = self.state["settings"]
        if (self.state.get("replica") or settings.get("mode") == "origin"
                or not self.activation_base() or not self.usage.ready or self.usage.error
                or not all(item["ready"] for item in self.listener_status(settings))):
            return 0
        return max(0, 250 - len(self.state["customers"]))

    async def store_status(self, order=None):
        if order is None:
            return {"slots": self.store_capacity()}
        if not isinstance(order, str) or not re.fullmatch(r"[a-f0-9]{32}", order):
            raise p.Problem("شناسه سفارش معتبر نیست.")
        key = order[:16]
        row = self.state["customers"].get(key)
        if not row or row.get("store_order") != order:
            raise p.Problem("اشتراک این سفارش پیدا نشد.")
        view = self.customer_view(key, row, time.time())
        result = {k: view[k] for k in ("status", "remaining_seconds", "quota_bytes", "usage")}
        if view["status"] == "active":
            result.update(await self.activation_link(key))
        return result

    def listener_status(self, settings):
        if not settings["enabled"]:
            return []
        if settings.get("mode") == "origin":
            expected = [("origin", "tcp", "127.0.0.1", settings["origin_port"])]
        else:
            host = settings["bind"]
            expected = [("dns", protocol, host, self.dns_port) for protocol in ("udp", "tcp")]
            expected.extend(("game", "udp", host, rule["port"]) for rule in settings.get("game_rules", []))
            if settings["services"] or settings.get("custom_https"):
                expected.append(("gateway", "tcp", host, self.tls_port))
            if settings.get("activation_domain"):
                expected.append(("portal", "tcp", host, dns_activation.PORT))
        actual = set()
        for listener in self.listeners:
            if isinstance(listener, asyncio.Server):
                if listener.is_serving():
                    actual.update(("tcp", *sock.getsockname()[:2]) for sock in listener.sockets)
            elif not listener.is_closing():
                actual.add(("udp", *listener.get_extra_info("sockname")[:2]))
        return [{"kind": kind, "protocol": protocol, "host": host, "port": port,
                 "ready": self.demo or (protocol, host, port) in actual}
                for kind, protocol, host, port in expected]

    def record_response(self, code, started):
        self.response_codes[code] += 1
        self.response_times.append(round((self.loop.time() - started) * 1000, 1))

    def response_status(self):
        return {"total": sum(self.response_codes.values()),
                "errors": sum(count for code, count in self.response_codes.items()
                              if code not in (dns.rcode.NOERROR, dns.rcode.NXDOMAIN)),
                "p95_ms": percentile(self.response_times, 95)}

    def customer_view(self, key, row, now):
        usage = self.usage.view(key, row)
        remaining = max(0, int(row["expires"] - now))
        status = self.customer_status(key, row, now)
        return {
            "id": key,
            **{name: value for name, value in row.items() if name not in ("activation_key", "doh_key", "usage_epoch")},
            "access": row.get("access", list(ACCESS)),
            "packages": row.get("packages"),
            "quota_bytes": row.get("quota_bytes"),
            "usage": usage,
            "queries": usage["queries"],
            "remaining_seconds": remaining,
            "expired": row["expires"] <= now,
            "status": status,
            "expiring": status == "active" and row["expires"] <= now + 3 * 86400,
        }

    def customer_status(self, key, row, now):
        if not row["enabled"]:
            return "paused"
        if row["expires"] <= now:
            return "expired"
        limit = row.get("quota_bytes")
        if limit is not None:
            if not self.usage.ready or self.usage.error:
                return "meter-unavailable"
            if self.usage.spent(key, row) >= limit:
                return "exhausted"
        return "active"

    def consume_usage(self, key, channel, size, *, query=False):
        row = self.state["customers"].get(key)
        if (row is None or channel not in row.get("access", ACCESS)
                or self.customer_status(key, row, time.time()) != "active"):
            return False
        return self.usage.consume(key, row, channel, size, query=query)

    async def view(self):
        now = time.time()
        rows = [self.customer_view(key, row, now) for key, row in self.state["customers"].items()]
        settings = {name: value for name, value in self.state["settings"].items() if name != "key"}
        if settings.get("backup"):
            settings["backup"] = {key: value for key, value in settings["backup"].items() if key != "key"}
        alerts = [error for error in (self.sync_error, self.usage.error) if error]
        listeners = self.listener_status(settings)
        online = bool(self.listeners) and all(listener["ready"] for listener in listeners)
        if settings["enabled"] and not online and not self.demo:
            alerts.append("شنوندهٔ DNS متوقف است.")
        expiring = sum(row["expiring"] for row in rows)
        if expiring:
            alerts.append(f"{expiring} اشتراک در سه روز آینده منقضی می‌شود.")
        if settings.get("activation_domain") and not self.demo and acme.inspect(settings["activation_domain"])["status"] != "ready":
            alerts.append("گواهی دامنهٔ ثبت مشترک آماده نیست.")
        return {"settings": settings, "online": online, "demo": self.demo,
                "services": catalog(), "groups": {key: title for key, (title, _) in GROUPS.items()},
                "error": self.last_error, "customers": rows, "plans": PLANS,
                "accounting": {"error": self.usage.error, "node_local": True,
                               "total_bytes": sum(row["usage"]["bytes"] for row in rows)},
                "activation": self.activation_base(), "certificate_job": self.certificate_job,
                "ops": {"policy": self.state.get("policy", []), "revision": self.state.get("revision", 0),
                        "rollback": "previous_policy" in self.state, "audit": self.state.get("audit", []),
                        "acceptance": self.state.get("acceptance", []), "udp": dict(self.game_stats),
                        "replica": (self.state.get("replica") or {}).get("domain"), "sync": self.sync_time,
                        "alert": " · ".join(alerts)},
                "cache": self.cache.view(), "routing": self.routing_view(),
                "health": {"listeners": listeners, "dns": self.response_status(),
                           "expiring": expiring, "last_check": self.last_check},
                "site_checks": [{key: value for key, value in item.items() if key != "retry"}
                                for item in reversed(self.site_checks.values())],
                "activity": [item for item in reversed(self.recent) if item["time"] >= now - 3600][:50]}

    async def clear_cache(self):
        self.cache.clear()
        return await self.view()

    @staticmethod
    def activation_domain(value):
        if not isinstance(value, str) or len(value) > 253 or not HOSTNAME.fullmatch(value.lower()):
            raise p.Problem("دامنهٔ ثبت IP معتبر نیست.")
        return value.lower()

    def activation_base(self):
        settings = self.state["settings"]
        if settings["enabled"] and settings.get("activation_domain") and (self.demo or self.activation_context):
            return f"https://{settings['activation_domain']}:{dns_activation.PORT}"
        return ""

    async def activation_check(self, value, advertised):
        domain = self.activation_domain(value)
        settings = self.state["settings"]
        try:
            expected = ipv4(advertised or settings["address"], public=True)
        except (ValueError, TypeError):
            expected = ""
        report = {"domain": domain, "expected": expected, "ipv4": [], "ipv6": [], "dns_ok": False,
                  "certificate": acme.inspect(domain)["status"], "listener": "inactive"}
        if self.demo:
            return {**report, "ipv4": [expected] if expected else [], "dns_ok": True, "certificate": "ready",
                    "listener": "ready" if self.activation_base() else "inactive"}
        entry = self.dns_entry(domain, settings)

        async def records(kind):
            query = dns.message.make_query(domain, kind)
            reply = await self.resolver(query, settings["upstream"], use_cache=False, entry=entry)
            return None if reply is None else sorted({item.address for group in reply.answer if group.rdtype == kind for item in group})

        async def local_https():
            if settings.get("activation_domain") != domain or not self.activation_base():
                return "inactive"
            writer = None
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(settings["bind"], dns_activation.PORT,
                                                                              ssl=self.ssl, server_hostname=domain), 3)
                writer.write(f"GET /healthz HTTP/1.1\r\nHost: {domain}:{dns_activation.PORT}\r\nConnection: close\r\n\r\n".encode())
                await asyncio.wait_for(writer.drain(), 1)
                header = await asyncio.wait_for(reader.readline(), 2)
                return "ready" if header.startswith(b"HTTP/1.1 200 ") else "http"
            except ssl.SSLCertVerificationError:
                return "verify"
            except (OSError, ValueError, asyncio.TimeoutError):
                return "connect"
            finally:
                if writer:
                    writer.close()

        a, aaaa, listener = await asyncio.gather(records(dns.rdatatype.A), records(dns.rdatatype.AAAA), local_https())
        return {**report, "dns_ok": a is not None, "ipv4": a or [], "ipv6": aaaa or [], "listener": listener}

    async def certificate(self, value):
        domain = self.activation_domain(value)
        if self.certificate_job and self.certificate_job["status"] == "running":
            raise p.Problem("صدور گواهی دیگری در جریان است.")
        job = self.certificate_job = {"domain": domain, "status": "running"}

        async def issue():
            try:
                if not self.demo:
                    await acme.issue(domain)
            except (OSError, p.Problem) as error:
                job.update(status="error", error=str(error))
            else:
                job["status"] = "ready"

        asyncio.create_task(issue())
        return job

    async def refresh_certificate(self):
        while True:
            await asyncio.sleep(120)
            domain = self.state["settings"].get("activation_domain")
            if self.activation_context and domain:
                try:
                    self.activation_context.load_cert_chain(*acme.paths(domain))
                except (OSError, ValueError):
                    logging.warning("Gaming DNS activation certificate reload failed")

    async def activation(self, reader, writer):
        if self.activation_clients >= 48:
            writer.close()
            return
        self.activation_clients += 1
        try:
            await dns_activation.handle(self, reader, writer)
        finally:
            self.activation_clients -= 1

    async def activation_link(self, key):
        async with self.lock:
            row = self.state["customers"].get(key) if isinstance(key, str) else None
            base = self.activation_base()
            if not row or not base:
                raise p.Problem("مشتری یا سرویس ثبت IP در دسترس نیست.")
            token = row.get("activation_key") or secrets.token_hex(32)
            if self.state.get("replica"):
                raise p.Problem("لینک مشترک را از ورودی اصلی بگیرید.")
            if not row.get("activation_key") or not row.get("doh_key"):
                customers = {**self.state["customers"], key: {**row, "activation_key": token, "doh_key": row.get("doh_key") or secrets.token_hex(32)}}
                self.commit({**self.state, "customers": customers})
        return {"url": f"{base}/activate/{token}", "doh": f"{base}/dns-query/{self.state['customers'][key]['doh_key']}"}

    async def enroll(self, token, address, apply):
        async with self.lock:
            customers = self.state["customers"]
            key = next((name for name, row in customers.items() if secrets.compare_digest(row.get("activation_key", ""), token)), None)
            row = customers.get(key)
            now = time.time()
            if not self.activation_base() or not row or not row["enabled"] or row["expires"] <= now:
                raise p.Problem("اشتراک فعال نیست یا لینک ثبت IP معتبر نیست.")
            status = self.customer_status(key, row, now)
            if apply and status != "active":
                raise p.Problem("برای ادامهٔ استفاده از اشتراک با مدیر سرویس تماس بگیرید.")
            if apply and self.state.get("replica"):
                raise p.Problem("ثبت IP از لینک ورودی اصلی انجام می‌شود.")
            if apply:
                try:
                    address = ipv4(address, public=True)
                except ValueError as error:
                    raise p.Problem("مرورگر با یک IPv4 عمومی مستقیم به این سرویس وصل نشده است.") from error
                if self.index.get(address) not in (None, key):
                    raise p.Problem("این IP برای مشتری دیگری ثبت شده است.")
                if self.index.get(address) is None:
                    if len(row["addresses"]) >= 3:
                        raise p.Problem("هر سه جایگاه IP پر است.")
                    day = int(now // 86400)
                    count = row.get("activation_changes", 0) if row.get("activation_day") == day else 0
                    if count >= 3:
                        raise p.Problem("سقف سه تغییر IP در یک روز تکمیل شده است.")
                    update = {**row, "activation_ip": address, "activation_day": day, "activation_changes": count + 1}
                    self.commit({**self.state, "customers": {**customers, key: update}, "audit": dns_ops.event(self.state, "enroll", key)})
            access = row.get("access", ACCESS)
            doh_key = row.get("doh_key") if "doh" in access else None
            return {"address": self.state["settings"]["address"],
                    "plain_dns": "dns" in access, "doh_allowed": "doh" in access,
                    "doh": f"{self.activation_base()}/dns-query/{doh_key}" if doh_key else "",
                    "can_register": status == "active" and not self.state.get("replica"),
                    "secondary": self.state["settings"].get("secondary", ""),
                    "registered": self.index.get(address) == key, "expires": row["expires"], "plan": PLANS[row.get("plan", "custom")][0],
                    "days": int((row["expires"] - now + 86399) // 86400),
                    "status": status, "usage": self.usage.view(key, row)}

    def record(self, key, host, route, ok, start, *, rcode=None):
        if self.state["settings"].get("log_sites") and HOSTNAME.fullmatch(host):
            self.recent.append({"time": time.time(), "customer": key, "host": host, "route": route,
                                "ok": ok, "rcode": rcode, "ms": round((self.loop.time() - start) * 1000)})

    async def profile(self):
        settings = self.state["settings"]
        if settings.get("mode") != "origin" or not settings["enabled"] or (not self.demo and not self.listeners):
            raise p.Problem("ابتدا گیرندهٔ خارج را فعال کنید.")
        return {"format": "paqet-gaming-dns-v1", "port": settings["origin_port"], "key": settings["key"],
                "services": settings["services"]}

    def authorize(self, address, *, rate=True, credential=None, channel=None):
        settings = self.state["settings"]
        if not settings["enabled"] or settings.get("mode") == "origin":
            return None
        key = self.index.get(address) if credential is None else next((k for k, row in self.state["customers"].items()
                   if secrets.compare_digest(row.get("doh_key", ""), credential)), None)
        customer = self.state["customers"].get(key)
        if (not customer or self.customer_status(key, customer, time.time()) != "active"
                or (channel is not None and channel not in customer.get("access", ACCESS))):
            return None
        if rate:
            tick = time.monotonic()
            tokens, last = self.tokens.get(key, (48, tick))
            tokens = min(48, tokens + max(0, tick - last) * 24)
            self.tokens[key] = max(0, tokens - 1), tick
            if tokens < 1:
                return None
        return key

    def ordered_entry_routes(self, settings, channel):
        now = self.loop.time()
        return sorted(self.entry_routes(settings), key=lambda row: self.route_health.get((channel, row[0]), {}).get("retry", 0) > now)

    def record_route(self, channel, name, started, ok, *, cooldown=False):
        info = self.route_health.setdefault((channel, name), {"samples": deque(maxlen=32), "ok": 0, "fail": 0, "retry": 0})
        if ok:
            info["ok"] += 1
            info["samples"].append(round((self.loop.time() - started) * 1000))
            info["retry"] = 0
            self.last_route[channel] = name
        else:
            info["fail"] += 1
            if cooldown:
                info["retry"] = self.loop.time() + 20

    def routing_view(self):
        settings = self.state["settings"]
        if settings.get("mode") == "entry":
            routes = [(name, entry["link_port"], entry.get("tunnel", "")) for name, entry in self.entry_routes(settings)]
        else:
            routes = []
        if settings.get("mode") != "entry" or settings.get("dns_path") == "split":
            routes.extend((provider, None, "") for provider in RESOLVER_PROFILES[settings["upstream"]])
        items = []
        for name, port, tunnel in routes:
            protocols = {}
            for protocol in ("dns", "https", "game"):
                info = self.route_health.get((protocol, name), {})
                values = info.get("samples", ())
                protocols[protocol] = {"ok": info.get("ok", 0), "fail": info.get("fail", 0),
                                       "median_ms": round(median(values)) if values else None,
                                       "p95_ms": percentile(values, 95),
                                       "cooldown": info.get("retry", 0) > self.loop.time()}
            items.append({"name": name, "port": port, "tunnel": tunnel, **protocols})
        return {"routes": items, "last": self.last_route.copy()}

    async def resolver(self, query, primary, *, use_cache=True, entry=None):
        scope = tuple((route["link_port"], route["key"]) for _, route in self.entry_routes(entry)) if entry else primary
        return await self.cache.resolve(scope, query, lambda: self.fetch_dns(query, primary, entry),
                                        use_cache=use_cache, allow_stale=primary != "quad9_secure")

    async def fetch_dns(self, query, primary, entry):
        if entry:
            return await self.fetch_entry_dns(query, entry)

        providers = RESOLVER_PROFILES[primary]
        order = sorted(providers, key=lambda name: self.route_health.get(("dns", name), {}).get("retry", 0) > self.loop.time())

        async def lookup(provider, _route=None):
            started = self.loop.time()
            try:
                reply = await asyncio.wait_for(self.query_tls(query, provider), 2.5)
            except (*dns_link.ERRORS, dns.exception.DNSException):
                self.record_route("dns", provider, started, False, cooldown=True)
                return None
            if reply.rcode() in (dns.rcode.SERVFAIL, dns.rcode.REFUSED):
                self.record_route("dns", provider, started, False)
                return None
            self.record_route("dns", provider, started, True)
            return reply
        if primary == "quad9_secure":
            return await self.hedged_dns([(name, None) for name in order], lookup)
        for provider in order:
            reply = await lookup(provider)
            if reply is not None:
                return reply
        return None

    async def fetch_entry_dns(self, query, entry):
        routes = self.ordered_entry_routes(entry, "dns")

        async def lookup(name, route):
            started = self.loop.time()
            try:
                payload = await asyncio.wait_for(dns_link.request(route["link_port"], route["key"],
                                                                 dns_link.LOOKUP, query.to_wire()),
                                                 3.2 if len(routes) > 1 else 7)
                if payload:
                    reply = dns.message.from_wire(payload)
                    if not query.is_response(reply):
                        raise ValueError("unexpected DNS answer from origin")
                    if reply.rcode() not in (dns.rcode.SERVFAIL, dns.rcode.REFUSED):
                        self.record_route("dns", name, started, True)
                        return reply
                self.record_route("dns", name, started, False)
            except (*dns_link.ERRORS, dns.exception.DNSException):
                self.record_route("dns", name, started, False, cooldown=True)
            return None

        return await self.hedged_dns(routes, lookup)

    async def hedged_dns(self, routes, lookup):
        if len(routes) == 1:
            return await lookup(*routes[0])
        now = self.loop.time()
        group = tuple(sorted(name for name, _ in routes))
        preferred, until = self.dns_preference.get(group, (None, 0))
        alternate = routes[1][0]
        if alternate == preferred and until > now and self.route_health.get(("dns", alternate), {}).get("retry", 0) <= now:
            routes = routes[::-1]
        name = routes[0][0]
        samples = self.route_health.get(("dns", name), {}).get("samples", ())
        delay = .25
        if len(samples) >= 5:
            delay = min(.45, max(.12, percentile(samples, 90) * 1.25 / 1000))
        primary = asyncio.create_task(lookup(*routes[0]))
        tasks = [primary]
        try:
            done, _ = await asyncio.wait(tasks, timeout=delay)
            if done and (reply := primary.result()) is not None:
                return reply
            backup = asyncio.create_task(lookup(*routes[1]))
            tasks.append(backup)
            pending = {backup} if done else set(tasks)
            negative = None
            while pending:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in sorted(done, key=lambda task: task is not primary):
                    reply = task.result()
                    if reply is None:
                        continue
                    if task is primary or reply.rcode() == dns.rcode.NOERROR:
                        winner = name if task is primary else routes[1][0]
                        self.last_route["dns"] = winner
                        if task is backup:
                            self.dns_preference[group] = winner, self.loop.time() + 20
                        return reply
                    # An alternate NXDOMAIN should not override an in-flight preferred answer.
                    negative = reply
            return negative
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def link_catalog(self, entry):
        if self.demo:
            return list(SERVICES)
        try:
            response = await asyncio.wait_for(dns_link.request(entry["link_port"], entry["key"], dns_link.PING), 3)
            if len(response) <= 4096:
                result = json.loads(response)
                if isinstance(result, list) and all(isinstance(item, str) for item in result):
                    return result
        except dns_link.ERRORS:
            pass
        return None

    async def query_tls(self, query, upstream):
        try:
            return await asyncio.wait_for(asyncio.to_thread(self.query_https, query, upstream), 1.8)
        except (OSError, ValueError, asyncio.TimeoutError, http.client.HTTPException, dns.exception.DNSException):
            pass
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

    def query_https(self, query, upstream):
        pool = self.https_idle[upstream]
        while True:
            try:
                saved, client = pool.get_nowait()
            except queue.Empty:
                break
            if time.monotonic() - saved >= 20:
                client.close()
                continue
            try:
                return self.exchange_https(query, client, pool)
            except ConnectionError:
                # The peer can close an idle HTTP/1.1 connection before our next POST.
                break
        address, name = UPSTREAMS[upstream]
        return self.exchange_https(query, ResolverHTTPS(address, name, self.ssl), pool)

    @staticmethod
    def exchange_https(query, client, pool):
        try:
            client.request("POST", "/dns-query", body=query.to_wire(), headers={
                "Accept": "application/dns-message", "Content-Type": "application/dns-message"})
            response = client.getresponse()
            if response.status != 200 or response.headers.get_content_type() != "application/dns-message":
                raise ValueError("unexpected DNS HTTP response")
            packet = response.read(65536)
            if len(packet) >= 65536:
                raise ValueError("DNS HTTP response exceeds limit")
            reply = dns.message.from_wire(packet)
            if not query.is_response(reply):
                raise ValueError("unexpected DNS message")
            if client.sock is not None and not response.will_close:
                try:
                    pool.put_nowait((time.monotonic(), client))
                    client = None
                except queue.Full:
                    pass
            return reply
        finally:
            if client is not None:
                client.close()

    def customer_https(self, host, settings, profile):
        if profile is None:
            return self.allow(host, settings)
        row = self.state["customers"].get(profile, {})
        if "https" not in row.get("access", ACCESS):
            return False
        scopes = row.get("packages")
        if scopes is None:
            return self.allow(host, settings)
        if rule := self.matching_policy(host, settings):
            return rule[1] == "route" and rule[0] in scopes
        return approved_host(host, [item for item in settings["services"] if item in scopes])

    def customer_game(self, host, settings, profile):
        row = self.state["customers"].get(profile, {})
        if "game" not in row.get("access", ACCESS):
            return False
        rule = self.matching_policy(host, settings)
        if rule and rule[1] == "direct":
            return False
        scopes = row.get("packages")
        if scopes is None:
            return True
        if rule:
            return rule[0] in scopes
        packages = settings["services"]
        return (approved_host(host, [item for item in packages if item in scopes])
                or "custom" in scopes and not approved_host(host, packages))

    def dns_entry(self, host, settings, profile=None):
        if settings.get("mode") != "entry":
            return None
        if settings.get("dns_path") != "split" or self.customer_https(host, settings, profile):
            return settings
        if any(host == domain or host.endswith("." + domain) for domain in settings.get("tunnel_domains", ())):
            return settings
        return None

    def dns_path(self, name, rdtype, settings, profile=None):
        game_route = (any(rule["host"] == name for rule in settings.get("game_rules", []))
                      and self.customer_game(name, settings, profile))
        if rdtype in REDIRECT_TYPES and (game_route or self.customer_https(name, settings, profile)):
            return "rewrite"
        return "dns-tunnel" if self.dns_entry(name, settings, profile) else "dns-direct"

    async def lookup_path(self, query, route, settings, *, use_cache=True):
        if route == "rewrite":
            return redirected(query, settings["address"])
        return await self.resolver(query, settings["upstream"], use_cache=use_cache,
                                   entry=settings if route == "dns-tunnel" else None)

    async def inspect_dns(self, host, kind, profile=None):
        if kind not in ("A", "AAAA"):
            raise p.Problem("نوع رکورد را انتخاب کنید.")
        host = self.activation_domain(host.strip().removesuffix(".") if isinstance(host, str) else host)
        settings = self.state["settings"]
        if not settings["enabled"] or settings.get("mode") == "origin":
            raise p.Problem("آزمون دامنه را روی ورودی فعال اجرا کنید.")
        if profile is not None:
            row = self.state["customers"].get(profile) if isinstance(profile, str) else None
            if row is None:
                raise p.Problem("اشتراک انتخاب‌شده پیدا نشد.")
            if self.customer_status(profile, row, time.time()) != "active":
                raise p.Problem("اشتراک انتخاب‌شده در حال حاضر دسترسی ندارد.")
            if not any(channel in row.get("access", ACCESS) for channel in ("dns", "doh")):
                raise p.Problem("DNS و DoH برای این اشتراک بسته‌اند.")
        query = dns.message.make_query(host, kind)
        route = self.dns_path(host, query.question[0].rdtype, settings, profile)
        start = self.loop.time()
        if self.demo and route != "rewrite":
            return {"host": host, "route": route, "rcode": "DEMO", "ms": None, "addresses": []}
        reply = await self.lookup_path(query, route, settings, use_cache=False)
        addresses = [item.address for group in reply.answer if group.rdtype == query.question[0].rdtype
                     for item in group] if reply is not None else []
        return {"host": host, "route": route, "rcode": dns.rcode.to_text(reply.rcode()) if reply is not None else "SERVFAIL",
                "ms": round((self.loop.time() - start) * 1000), "addresses": addresses}

    async def answer(self, data, profile, *, udp=False):
        start = self.loop.time()
        try:
            query = parse_query(data)
            name = query.question[0].name.to_text(omit_final_dot=True).lower()
            record_type = query.question[0].rdtype
            settings = self.state["settings"]
            if record_type == dns.rdatatype.A:
                self.watch_site(name, settings)
            route = self.dns_path(name, record_type, settings, profile)
            reply = await self.lookup_path(query, route, settings)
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
            code = reply.rcode()
            self.record_response(code, start)
            self.record(profile, name, route, code == dns.rcode.NOERROR, start, rcode=dns.rcode.to_text(code))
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
                profile = self.authorize(address, channel="dns")
                if not profile:
                    return
                size = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), 5), "big")
                if not 12 <= size <= MAX_PACKET:
                    return
                packet = await asyncio.wait_for(reader.readexactly(size), 3)
                response = await self.answer(packet, profile)
                if (not response or self.authorize(address, rate=False, channel="dns") != profile
                        or not self.consume_usage(profile, "dns", len(packet) + len(response), query=True)):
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
        own = self.local_addresses | {settings["address"], settings["bind"]}
        current = dns.name.from_text(name)
        visited = set()
        answer = []
        for _ in range(3):
            requested = current
            result = await self.resolver(dns.message.make_query(requested, "A"), settings["upstream"])
            if result is None:
                break
            names = {(record.name, record.rdtype): record for record in result.answer}
            while current not in visited and len(visited) < 8:
                answer = names.get((current, dns.rdatatype.A), [])
                if answer:
                    break
                alias = names.get((current, dns.rdatatype.CNAME))
                if not alias:
                    break
                visited.add(current)
                current = alias[0].target
            if answer or current == requested or current in visited or len(visited) >= 8:
                break
        addresses = []
        for record in answer:
            try:
                candidate = ipv4(record.address, public=True)
            except ValueError:
                continue
            if candidate not in own:
                addresses.append(candidate)
        return addresses[:3]

    async def dial_destination(self, host, settings):
        addresses = await self.remote_ips(host, settings)

        async def open_address(address, delay):
            if delay:
                await asyncio.sleep(delay)
            try:
                return await asyncio.wait_for(asyncio.open_connection(address, 443), 3)
            except (OSError, asyncio.TimeoutError):
                return None

        if len(addresses) < 2:
            return await open_address(addresses[0], 0) if addresses else None
        tasks = [asyncio.create_task(open_address(address, index * .25))
                 for index, address in enumerate(addresses)]
        winner = None

        def discard(task):
            if not task.cancelled() and task.exception() is None:
                stream = task.result()
                if stream is not None and stream is not winner:
                    stream[1].close()

        try:
            for attempt in asyncio.as_completed(tasks):
                if winner := await attempt:
                    return winner
            return None
        finally:
            for task in tasks:
                if task.done():
                    discard(task)
                else:
                    task.cancel()
                    task.add_done_callback(discard)

    async def open_web_stream(self, host, hello, settings, *, managed=False):
        if settings.get("mode") == "entry":
            routes = self.ordered_entry_routes(settings, "https")
            timeout = 5 if len(routes) > 1 else 11
            for name, route in routes:
                started = self.loop.time()
                try:
                    reader, writer = await asyncio.wait_for(dns_link.open_tls(route["link_port"], route["key"], hello, managed=managed), timeout)
                except dns_link.DestinationUnavailable:
                    self.record_route("https", name, started, False)
                    continue
                except dns_link.ERRORS:
                    self.record_route("https", name, started, False, cooldown=True)
                    continue
                self.record_route("https", name, started, True)
                return reader, writer, name
            raise ConnectionError("no egress route")
        stream = await self.dial_destination(host, settings)
        if not stream:
            raise ConnectionError("no destination")
        try:
            stream[1].write(hello)
            await asyncio.wait_for(stream[1].drain(), 3)
        except (OSError, asyncio.TimeoutError, asyncio.CancelledError):
            stream[1].close()
            raise
        return (*stream, "direct")

    def require_custom_sites(self):
        settings = self.state["settings"]
        if not settings.get("custom_https") or settings.get("mode") == "origin" or self.state.get("replica"):
            raise p.Problem("تنظیم سایت‌ها روی ورودی اصلی با گزینهٔ مسیر HTTPS سفارشی انجام می‌شود.")

    def watch_site(self, host, settings):
        if (settings.get("mode") != "entry" or not settings.get("custom_https") or self.state.get("replica")
                or host not in settings.get("watch_sites", ()) or self.allow(host, settings)
                or any(rule["host"] == host for rule in settings.get("game_rules", ()))
                or self.matching_policy(host, settings) or host in self.site_tasks or len(self.site_tasks) >= 2):
            return
        if self.loop.time() < self.site_checks.get(host, {}).get("retry", 0):
            return

        async def watch():
            try:
                if self.state["settings"] is settings:
                    await self.diagnose_site(host, repair=True)
            except (OSError, p.Problem):
                logging.info("Gaming DNS skipped an automatic site rule for %s", host)
            finally:
                self.site_tasks.pop(host, None)

        self.site_tasks[host] = asyncio.create_task(watch())

    async def diagnose_site(self, value, *, repair=False):
        host = self.activation_domain(value)
        settings = self.state["settings"]
        if not settings["enabled"]:
            raise p.Problem("ابتدا سرویس DNS گیمینگ را فعال کنید.")
        if settings.get("mode") == "origin":
            raise p.Problem("آزمون مقایسهٔ مسیر از پنل ورودی انجام می‌شود.")
        # Reuse the TLS verification and bounded HEAD probe from the existing diagnostics.
        direct_settings = {**settings, "mode": "direct"}
        routed = self.allow(host, settings)
        managed = self.matching_policy(host, settings) == ("custom", "route") or not routed
        direct = self.probe_site(host, direct_settings, timeout=9)
        tunnel = (self.probe_site(host, settings, managed=managed, timeout=9)
                  if settings.get("mode") == "entry" and (routed or settings.get("custom_https")) else
                  asyncio.sleep(0, result=None))
        direct, tunnel = await asyncio.gather(direct, tunnel)
        direct_status = direct["status"]
        candidate = (not self.demo and tunnel is not None and 200 <= (tunnel["status"] or 0) < 400
                     and (direct_status is None or direct_status in (403, 451)))
        applied = False
        if repair and candidate:
            async with self.lock:
                if (self.state["settings"] is settings and not self.state.get("replica")
                        and host in settings.get("watch_sites", ()) and settings.get("custom_https")
                        and not self.allow(host, settings) and not self.matching_policy(host, settings)):
                    rules = self.state.get("policy", []) + [["custom", "route", "exact", host]]
                    if len(rules) <= 128:
                        rules.sort(key=lambda row: (-len(row[3]), row[2] != "exact", row[3]))
                        await self.write_policy(rules, "policy-auto-website", detail=host)
                        applied = True
        report = {"host": host, "direct": direct, "tunnel": tunnel, "suggested": candidate,
                  "applied": applied, "routed": routed or applied,
                  "udp_ports": [rule["port"] for rule in settings.get("game_rules", []) if rule["host"] == host]}
        if self.state["settings"] is settings or applied:
            self.site_checks.pop(host, None)
            self.site_checks[host] = {**report, "retry": self.loop.time() + 300}
            if len(self.site_checks) > 24:
                self.site_checks.pop(next(iter(self.site_checks)))
        return report

    async def test_site(self, value):
        host = self.activation_domain(value)
        settings = self.state["settings"]
        if not settings["enabled"] or not self.allow(host, settings):
            raise p.Problem("این دامنه در بسته‌های فعال نیست. دامنه را بدون https یا مسیر وارد کنید.")
        managed = self.matching_policy(host, settings) == ("custom", "route")
        return await self.probe_site(host, settings, managed=managed)

    async def probe_site(self, host, settings, *, managed=False, timeout=11):
        route = "tunnel" if settings.get("mode") == "entry" else "direct"
        if self.demo:
            return {"host": host, "route": route, "stage": "http", "status": 200, "ms": 0, "demo": True}
        started = self.loop.time()
        stage, status, egress = "upstream", None, None

        async def request():
            nonlocal stage, status, egress
            tls = ProbeTLS(self.ssl, host, None, None)
            try:
                tls.session.do_handshake()
            except ssl.SSLWantReadError:
                pass
            hello = tls.outgoing.read()
            if managed:
                tls.reader, tls.writer, egress = await self.open_web_stream(host, hello, settings, managed=True)
            else:
                tls.reader, tls.writer, egress = await self.open_web_stream(host, hello, settings)
            try:
                stage = "tls"
                await tls.perform(tls.session.do_handshake)
                stage = "http"
                await tls.write(f"HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                header, _ = await read_probe_header(tls.read)
                if match := re.match(rb"HTTP/1\.[01] ([1-5][0-9]{2})(?: |\r|$)", header):
                    status = int(match[1])
            finally:
                tls.writer.close()

        try:
            await asyncio.wait_for(request(), timeout)
        except ssl.SSLCertVerificationError:
            stage = "certificate"
        except (*dns_link.ERRORS, dns.exception.DNSException):
            pass
        return {"host": host, "route": route, "egress": egress, "stage": stage, "status": status,
                "ms": round((self.loop.time() - started) * 1000), "demo": False}

    async def origin(self, reader, writer):
        settings = self.state["settings"]
        remote = None
        try:
            if settings.get("mode") != "origin" or not settings["enabled"] or len(self.origin_clients) >= MAX_WORK:
                return
            self.origin_clients.add(writer)
            key = settings["key"]
            context, operation = await asyncio.wait_for(dns_link.accept(reader, writer, key), 3)
            response_context = b"reply" + context
            if operation == dns_link.PING:
                await dns_link.send_frame(writer, key, response_context, json.dumps(settings["services"]).encode())
            elif operation == dns_link.MANAGED_CAPS:
                await dns_link.send_frame(writer, key, response_context, dns_link.OK if settings.get("custom_https") else dns_link.FAIL)
            elif operation == dns_link.GAME_ROUTES:
                routes = [[item["host"], item["port"]] for item in settings.get("game_rules", [])]
                await dns_link.send_frame(writer, key, response_context, json.dumps(routes).encode())
            elif operation == dns_link.GAME:
                await dns_game.origin(reader, writer, key, context, settings.get("game_rules", []))
            elif operation == dns_link.LOOKUP:
                packet = await asyncio.wait_for(dns_link.read_frame(reader, key, b"query" + context, MAX_PACKET), 3)
                query = parse_query(packet)
                started = self.loop.time()
                reply = await self.resolver(query, settings["upstream"])
                await dns_link.send_frame(writer, key, response_context, reply.to_wire() if reply else b"")
                self.record_response(reply.rcode() if reply else dns.rcode.SERVFAIL, started)
            else:
                packet = await asyncio.wait_for(dns_link.read_frame(reader, key, b"hello" + context, 65535), 4)
                buffered = asyncio.StreamReader()
                buffered.feed_data(packet)
                buffered.feed_eof()
                name, hello = await read_hello(buffered)
                allowed = settings.get("custom_https") if operation == dns_link.MANAGED_TLS else self.allow(name, settings)
                if len(hello) != len(packet) or not allowed:
                    await dns_link.send_frame(writer, key, response_context, dns_link.FAIL)
                    return
                stream = await self.dial_destination(name, settings)
                if not stream:
                    await dns_link.send_frame(writer, key, response_context, dns_link.FAIL)
                    return
                upstream, remote = stream
                if settings is not self.state["settings"]:
                    return
                remote.write(hello)
                await remote.drain()
                await dns_link.send_frame(writer, key, response_context, dns_link.OK)
                await pipe((reader, writer), (upstream, remote), lambda: 120 if settings is self.state["settings"] else 0)
        except (ValueError, dns.exception.DNSException, OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            self.origin_clients.discard(writer)
            writer.close()
            if remote:
                remote.close()

    async def gateway(self, reader, writer):
        remote = None
        host, route, profile = "", "", None
        connected = False
        start = self.loop.time()
        try:
            client_ip = writer.get_extra_info("peername")[0]
            profile = self.authorize(client_ip, channel="https")
            if len(self.clients) >= MAX_WORK or not profile:
                return
            self.clients[writer] = profile
            host, hello = await asyncio.wait_for(read_hello(reader), 4)
            settings = self.state["settings"]
            if (self.authorize(client_ip, rate=False, channel="https") != profile
                    or not self.customer_https(host, settings, profile)
                    or not self.consume_usage(profile, "https", len(hello))):
                return
            route = "tls-tunnel" if settings.get("mode") == "entry" else "tls-direct"
            if self.matching_policy(host, settings) == ("custom", "route"):
                upstream, remote, _ = await self.open_web_stream(host, hello, settings, managed=True)
            else:
                upstream, remote, _ = await self.open_web_stream(host, hello, settings)
            if self.authorize(client_ip, rate=False, channel="https") != profile or writer.is_closing():
                return
            connected = True
            self.record(profile, host, route, True, start)

            def remaining():
                if settings is not self.state["settings"] or self.authorize(client_ip, rate=False, channel="https") != profile:
                    return 0
                return self.state["customers"][profile]["expires"] - time.time()

            await pipe((reader, writer), (upstream, remote), remaining,
                       consume=lambda size: self.consume_usage(profile, "https", size))
        except (ValueError, dns.exception.DNSException, OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            if route and not connected:
                self.record(profile, host, route, False, start)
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

    async def support_report(self):
        settings = self.state["settings"]

        async def probe(name, peer):
            result = {"receiver": name, "link_port": peer["link_port"], "tunnel": peer.get("tunnel", "")}
            if self.demo:
                return dict(result, status="demo")
            query = dns.message.make_query("example.org", "A")
            start = self.loop.time()
            try:
                packet = await asyncio.wait_for(dns_link.request(peer["link_port"], peer["key"],
                                                dns_link.LOOKUP, query.to_wire()), 7)
                if not packet:
                    status = "receiver_returned_no_dns_answer"
                else:
                    reply = dns.message.from_wire(packet)
                    status = "unexpected_reply"
                    if query.is_response(reply):
                        result["rcode"] = dns.rcode.to_text(reply.rcode())
                        status = "ok" if reply.resolve_chaining().answer else "no_address"
            except ConnectionRefusedError:
                status = "local_forward_refused"
            except asyncio.TimeoutError:
                status = "timeout"
            except ValueError:
                status = "peer_or_authentication_error"
            except (OSError, asyncio.IncompleteReadError, dns.exception.DNSException) as error:
                status = type(error).__name__
            return dict(result, status=status, ms=round((self.loop.time() - start) * 1000))

        peers = self.entry_routes(settings) if settings.get("mode") == "entry" else []
        check, probes = await asyncio.gather(self.check(), asyncio.gather(*(probe(n, r) for n, r in peers)))
        view = await self.view()
        return {"format": "paqet-support-v1", "demo": self.demo, "settings": view["settings"],
                "check": check, "receiver_dns": probes, "health": view["health"], "cache": view["cache"],
                "routing": view["routing"], "udp": view["ops"]["udp"], "domain_policy": view["ops"]["policy"],
                "subscriptions": len(view["customers"])}

    async def check(self, upstream=None):
        settings = self.state["settings"]
        primary = upstream if isinstance(upstream, str) and upstream in RESOLVER_PROFILES else settings["upstream"]
        entry = settings if settings.get("mode") == "entry" else None

        async def resolution(route):
            start = self.loop.time()
            ok = self.demo
            if not ok:
                reply = await self.resolver(dns.message.make_query("example.org", "A"), primary,
                                            use_cache=False, entry=route)
                if reply and reply.rcode() == dns.rcode.NOERROR:
                    try:
                        ok = reply.resolve_chaining().answer is not None
                    except dns.exception.DNSException:
                        ok = False
            return ok, round((self.loop.time() - start) * 1000)

        async def link(name, peer):
            start = self.loop.time()
            services = await self.link_catalog(peer)
            missing = sorted(set(settings["services"]) - set(services)) if services is not None else []
            return {"name": name, "ok": services is not None, "ms": round((self.loop.time() - start) * 1000)
                    if services is not None else None, "missing": [SERVICES[key][0] for key in missing]}

        peers = self.entry_routes(entry) if entry else []
        split = entry is not None and settings.get("dns_path") == "split"
        paths = [("local", None), ("tunnel", entry)] if split else [("tunnel" if entry else "local", entry)]
        addresses, resolutions, *tests = await asyncio.gather(
            asyncio.to_thread(self.host_addresses), asyncio.gather(*(resolution(route) for _, route in paths)),
            *(link(name, peer) for name, peer in peers))
        dns_ok = all(ok for ok, _ in resolutions)
        dns_ms = max(ms for _, ms in resolutions)
        path_checks = [dict(path=name, ok=ok, ms=ms) for (name, _), (ok, ms) in zip(paths, resolutions)]
        first = next((item for item in tests if item["ok"]), None)
        link_ok = bool(first) if entry else None
        listeners = self.listener_status(settings)
        report = {"addresses": addresses, "upstream": dns_ok, "ms": dns_ms, "link": link_ok, "checked_at": time.time(),
                  "listeners": listeners,
                "online": bool(self.listeners) and all(listener["ready"] for listener in listeners), "error": self.last_error,
                "link_ms": first["ms"] if first else None, "link_tests": tests, "dns_tests": path_checks,
                "missing": first["missing"] if first else []}
        if settings is self.state["settings"]:
            self.last_check = report
        return report
