"""Subscriber replication, encrypted recovery and versioned DNS policy."""
import asyncio
import base64
import hashlib
import http.client
import ipaddress
import json
import re
import secrets
import time

import panel_common as p
from cryptography.fernet import Fernet, InvalidToken
from dns_activation import PORT
from dns_catalog import SERVICES, approved_host
from dns_subscribers import validate_saved_options


def cipher(password, salt):
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        raise p.Problem("گذرواژهٔ پشتیبان باید ۱۲ تا ۲۵۶ نویسه باشد.")
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def pack(data, password):
    salt = secrets.token_bytes(16)
    return {"format": "paqet-dns-access-v1", "salt": salt.hex(), "data":
            cipher(password, salt).encrypt(json.dumps(data).encode()).decode()}


def unpack(box, password):
    try:
        if box["format"] != "paqet-dns-access-v1" or not re.fullmatch("[a-f0-9]{32}", box["salt"]):
            raise ValueError()
        return json.loads(cipher(password, bytes.fromhex(box["salt"])).decrypt(box["data"].encode()))
    except (AttributeError, TypeError, KeyError, ValueError, InvalidToken) as error:
        raise p.Problem("فایل یا گذرواژهٔ پشتیبان معتبر نیست.") from error


def event(state, action, detail):
    return [*state.get("audit", [])[-79:], {"time": int(time.time()), "action": action, "detail": detail}]


def policy_text(text, normalize):
    if not isinstance(text, str) or len(text) > 16000:
        raise p.Problem("فهرست قواعد بیش از حد بزرگ است.")
    rules = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.lower().split()
        if len(parts) != 4 or (parts[0] not in SERVICES and parts[0] != "custom") or parts[1] not in ("route", "direct") or parts[2] not in ("exact", "suffix"):
            raise p.Problem("هر سطر باید شامل شناسهٔ بسته، route/direct، exact/suffix و دامنه باشد.")
        package, action, match, domain = parts
        domain = normalize(domain)
        key = (domain, match)
        if key in rules:
            raise p.Problem("دامنه و نوع تطبیق تکراری است.")
        rules[key] = [package, action, match, domain]
    if len(rules) > 128:
        raise p.Problem("حداکثر ۱۲۸ قاعده پشتیبانی می‌شود.")
    return sorted(rules.values(), key=lambda row: (-len(row[3]), row[2] != "exact", row[3]))


class DNSOperations:
    def snapshot(self):
        return {"services": self.state["settings"]["services"], **{key: self.state.get(key, default) for key, default in
                (("customers", {}), ("policy", []), ("revision", 0), ("acceptance", []))}}

    def matching_policy(self, host, settings):
        for package, action, match, domain in self.state.get("policy", []):
            active = settings.get("custom_https") if package == "custom" else package in settings["services"]
            if active and (host == domain or match == "suffix" and host.endswith("." + domain)):
                return package, action
        return None

    def allow(self, host, settings):
        if rule := self.matching_policy(host, settings):
            return rule[1] == "route"
        return approved_host(host, settings["services"])

    async def write_policy(self, rules, kind, *, services=None, detail=None):
        state = self.state
        active = state["settings"]["services"]
        revision = state.get("revision", 0) + 1
        previous = {"previous_policy": state.get("policy", []), "previous_services": active}
        if kind == "policy-auto-website":
            self.commit({**state, **previous, "policy": rules, "revision": revision, "audit": event(state, kind, detail)})
            return
        await self.apply_snapshot({**self.snapshot(), "policy": rules,
                                   "services": active if services is None else services,
                                   "revision": revision}, kind, previous, detail=detail)

    async def change_site(self, data):
        async with self.lock:
            self.require_custom_sites()
            host = self.activation_domain(data.get("host"))
            match = data.get("match", "exact")
            action = data.get("route", "route")
            if match not in ("exact", "suffix") or action not in ("route", "direct"):
                raise p.Problem("نوع دامنه یا مسیر معتبر نیست.")
            current = self.state.get("policy", [])
            existing = next((row for row in current if row[2:] == [match, host]), None)
            remove = data.get("action") == "site-remove"
            if existing and existing[0] != "custom":
                raise p.Problem("این دامنه در قواعد یک بسته ثبت شده است. آن قاعده را در بخش قواعد دامنه ویرایش کنید.")
            rules = [row for row in current if row != existing]
            if not remove:
                rules.append(["custom", action, match, host])
            rules = policy_text("\n".join(" ".join(row) for row in rules), self.activation_domain)
            if rules != current:
                await self.write_policy(rules, "policy-website", detail=host)
            return await self.view()

    def import_snapshot(self, snapshot):
        if not isinstance(snapshot, dict) or set(snapshot) != {"customers", "policy", "revision", "acceptance", "services"}:
            raise p.Problem("ساختار نسخه معتبر نیست.")
        customers = snapshot["customers"]
        if not isinstance(customers, dict) or len(customers) > 250:
            raise p.Problem("فهرست مشتریان معتبر نیست.")
        try:
            packages = snapshot["services"]
            if not isinstance(packages, list) or len(packages) > len(SERVICES) or any(k not in SERVICES for k in packages):
                raise ValueError()
            seen = set()
            for key, row in customers.items():
                valid = (re.fullmatch("[a-f0-9]{16}", key) and isinstance(row["enabled"], bool)
                                and type(row["expires"]) in (int, float) and 0 <= row["expires"] < 253402300800
                                and isinstance(row["label"], str)
                                and isinstance(row["addresses"], list) and len(row["addresses"]) <= 3)
                if not valid:
                    raise ValueError()
                validate_saved_options(row, SERVICES)
                for addr in set(row["addresses"] + ([row["activation_ip"]] if row.get("activation_ip") else [])):
                    if not ipaddress.IPv4Address(addr).is_global or addr in seen:
                        raise ValueError()
                    seen.add(addr)
            rules = policy_text("\n".join(" ".join(row) for row in snapshot["policy"]), self.activation_domain)
            if not isinstance(snapshot["revision"], int) or not isinstance(snapshot["acceptance"], list) or len(snapshot["acceptance"]) > 80:
                raise ValueError()
        except (KeyError, TypeError, ValueError, p.Problem) as error:
            raise p.Problem("محتوای نسخه قابل بازیابی نیست.") from error
        return {**snapshot, "policy": rules}

    async def apply_snapshot(self, snapshot, kind, extra=None, *, detail=None):
        fields = snapshot.copy()
        services = fields.pop("services")
        previous = self.state["settings"]
        settings = {**previous, "services": services}
        if settings["enabled"] and settings.get("mode") == "entry" and services != previous["services"]:
            await self.check_entry_settings(settings, previous)
        rebind = settings["enabled"] and settings.get("mode") != "origin" and not previous.get("custom_https") and bool(services) != bool(previous["services"])
        if rebind:
            self.close_listeners()
            await asyncio.sleep(0)
        try:
            if rebind:
                self.listeners = await self.bind(settings)
            self.commit({**self.state, **fields, **(extra or {}), "settings": settings,
                         "audit": event(self.state, kind, detail if detail is not None else
                                        (str(fields["revision"]) if kind.startswith("policy-") else str(len(fields["customers"]))))})
        except (OSError, p.Problem):
            if rebind:
                self.close_listeners()
                await asyncio.sleep(0)
                self.listeners = await self.bind(previous)
            raise
        self.cache.clear()
        for writer in (*self.clients, *self.origin_clients):
            writer.close()

    def replica_fetch(self, domain, token):
        conn = http.client.HTTPSConnection(domain, PORT, timeout=4, context=self.ssl)
        try:
            conn.request("GET", "/node/snapshot", headers={"Authorization": "Bearer " + token})
            resp = conn.getresponse()
            raw = resp.read(400001)
            if resp.status != 200 or len(raw) > 400000:
                raise ValueError()
            return json.loads(raw)
        finally:
            conn.close()

    async def sync_once(self, peer):
        snapshot = self.import_snapshot(await asyncio.to_thread(self.replica_fetch, peer["domain"], peer["token"]))
        async with self.lock:
            if self.state.get("replica") != peer:
                return
            if snapshot != self.snapshot():
                await self.apply_snapshot(snapshot, "sync")
            self.sync_time = int(time.time())
            self.sync_error = ""

    async def replica_loop(self):
        while True:
            peer = self.state.get("replica")
            if peer:
                try:
                    await self.sync_once(peer)
                except (OSError, ValueError, p.Problem, http.client.HTTPException):
                    self.sync_error = "همگام‌سازی ناموفق بود. آخرین نسخهٔ محلی در حال استفاده است."
            await asyncio.sleep(30)

    async def operation(self, data):
        op = data["action"]
        async with self.lock:
            state = self.state
            if state.get("replica") and op in ("policy-save", "policy-rollback", "restore", "evidence", "node-key"):
                raise p.Problem("این تغییر روی ورودی اصلی انجام می‌شود.")
            if op.startswith("policy-"):
                current = state.get("policy", [])
                revision = state.get("revision", 0)
                if data.get("revision") != revision:
                    raise p.Problem("نسخه تغییر کرده است. صفحه را تازه‌سازی کنید.")
                if op == "policy-rollback" and "previous_policy" not in state:
                    raise p.Problem("نسخهٔ قبلی در دسترس نیست.")
                rules = state.get("previous_policy", []) if op == "policy-rollback" else policy_text(data.get("rules"), self.activation_domain)
                if op == "policy-preview":
                    return {"added": [r for r in rules if r not in current], "removed": [r for r in current if r not in rules]}
                packages = state.get("previous_services", state["settings"]["services"]) if op == "policy-rollback" else state["settings"]["services"]
                await self.write_policy(rules, op, services=packages)
            elif op == "evidence":
                service, stage, device, network = (data.get(key) for key in ("service", "stage", "device", "network"))
                if service not in SERVICES or stage not in ("login", "shop", "download", "match", "voice") or not all(
                        isinstance(x, str) and 1 <= len(x.strip()) <= 60 for x in (device, network)):
                    raise p.Problem("بازی، مرحله، دستگاه و شبکهٔ آزمون لازم است.")
                item = dict(service=service, stage=stage, device=device.strip(), network=network.strip(),
                            ok=data.get("ok") is True, time=int(time.time()))
                self.commit({**state, "acceptance": [*state.get("acceptance", [])[-79:], item]})
            elif op == "backup":
                return await asyncio.to_thread(pack, self.snapshot(), data.get("password"))
            elif op in ("restore", "verify"):
                snapshot = self.import_snapshot(await asyncio.to_thread(unpack, data.get("box"), data.get("password")))
                if op == "verify":
                    return {"customers": len(snapshot["customers"]), "rules": len(snapshot["policy"])}
                await self.apply_snapshot(snapshot, "restore")
            elif op == "node-key":
                if not self.activation_base():
                    raise p.Problem("ابتدا دامنهٔ HTTPS ثبت مشترک را فعال کنید.")
                token = secrets.token_hex(32)
                self.commit({**state, "node_key": token, "audit": event(state, op, "")})
                return {"domain": state["settings"]["activation_domain"], "token": token}
            elif op == "node-stop":
                self.commit({**state, "replica": None, "audit": event(state, op, "")})
                self.sync_error = ""
            elif op == "node-pair":
                if state["settings"].get("mode") == "origin":
                    raise p.Problem("نود دوم باید در حالت ورودی DNS باشد.")
                domain = self.activation_domain(data.get("domain"))
                token = data.get("token")
                if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token) or domain == state["settings"].get("activation_domain"):
                    raise p.Problem("فایل اتصال ورودی اصلی معتبر نیست.")
                try:
                    snapshot = self.import_snapshot(await asyncio.to_thread(self.replica_fetch, domain, token))
                except (ValueError, OSError, http.client.HTTPException) as error:
                    raise p.Problem("گواهی، کلید یا اتصال HTTPS ورودی اصلی را بررسی کنید.") from error
                await self.apply_snapshot(snapshot, op, {"replica": {"domain": domain, "token": token}, "node_key": None})
                self.sync_time, self.sync_error = int(time.time()), ""
            else:
                raise p.Problem("عملیات ناشناخته است.")
        return await self.view()
