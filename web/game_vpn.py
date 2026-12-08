"""WireGuard and OpenVPN gateways and matching Paqet UDP ingress rules."""
import http.client
import ipaddress
import json
import logging
import re
import secrets
import subprocess
import time
from pathlib import Path

import panel_common as p
import yaml
from dns_catalog import GAME_TITLES
from tunnel_state import read_text, revision
from vpn_profiles import (
    NETWORKS,
    PORTS,
    client_profile,
    ensure_openvpn_keys,
    gateway_config,
    wireguard_keys,
)

ALLOWED_CLIENTS = 64
FORMAT = "paqet-game-vpn-v1"
DEFAULT_DNS = "1.1.1.1"
CLIENT_ID = re.compile(r"pg-[0-9a-f]{16}")
MUTATION_FAILURES = (p.Problem, OSError, subprocess.SubprocessError)
LOGGER = logging.getLogger(__name__)


def public_endpoint(value, *, hostname=False):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", value):
        raise p.Problem("نشانی IPv4 عمومی یا نام میزبان معتبر لازم است.")
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        if hostname and "." in value and any(c.isalpha() for c in value) and all(
                re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                for label in value.rstrip(".").split(".")):
            return value.rstrip(".").lower()
        raise p.Problem("نشانی IPv4 عمومی لازم است.") from None
    if not addr.is_global or addr.is_multicast or addr.is_reserved:
        raise p.Problem("IPv4 باید عمومی باشد.")
    return str(addr)


def client_routes(value):
    if not isinstance(value, str) or len(value) > 4000:
        raise p.Problem("فهرست مقصدهای IPv4 معتبر نیست.")
    values = value.replace(",", " ").split()
    if not values:
        return ["0.0.0.0/0"]
    if len(values) > 64:
        raise p.Problem("حداکثر ۶۴ مقصد IPv4 مجاز است.")
    routes = []
    for item in values:
        try:
            network = ipaddress.IPv4Network(item, strict=False)
        except ValueError as exc:
            raise p.Problem("مقصد باید IPv4 یا شبکهٔ IPv4 باشد.") from exc
        routes.append(network)
    return [str(route) for route in ipaddress.collapse_addresses(routes)]


def profile_routes(data, *, relays=None):
    mode = data.get("routing")
    raw = data.get("routes", "")
    if mode is None:
        # Keep the original API behavior for clients that omit the route mode.
        return client_routes(raw)
    if mode == "auto":
        if raw:
            raise p.Problem("برای ثبت مقصد، حالت مسیر انتخابی را انتخاب کنید.")
        return ["0.0.0.0/0"]
    if mode == "sdr" and not raw and relays:
        return relays
    if mode == "split" and isinstance(raw, str) and raw.replace(",", " ").split():
        routes = client_routes(raw)
        if routes == ["0.0.0.0/0"]:
            raise p.Problem("برای عبور همهٔ مقصدها، حالت خودکار را انتخاب کنید.")
        return routes
    raise p.Problem("برای مسیر انتخابی، دست‌کم یک IPv4 یا CIDR مقصد لازم است.")


def valve_relay_routes(config):
    if not isinstance(config, dict) or config.get("success") is not True or not isinstance(config.get("pops"), dict):
        raise p.Problem("فهرست رله‌های Valve معتبر نیست.")
    addresses = set()
    for pop in config["pops"].values():
        if not isinstance(pop, dict) or not isinstance(pop.get("relays", []), list):
            raise p.Problem("قالب رله‌های Valve تغییر کرده است.")
        for relay in pop.get("relays", []):
            if not isinstance(relay, dict) or "ipv4" not in relay:
                continue
            addresses.add(ipaddress.IPv4Network(public_endpoint(relay["ipv4"]) + "/32"))
    if not 1 <= len(addresses) <= 1024:
        raise p.Problem("تعداد رله‌های Valve خارج از محدودهٔ مورد انتظار است.")
    return [str(route) for route in ipaddress.collapse_addresses(addresses)]


class GameVPN:
    def __init__(self, directory, manager):
        self.manager = manager
        self.demo = manager.demo
        self.directory = directory / "game-vpn"
        self.path = self.directory / "state.json"
        self._state = {"gateway": {}, "clients": {}, "ingress": {}}
        self.sdr_cache = None
        if not self.demo:
            try:
                self._state = self.read_state()
            except FileNotFoundError:
                pass
            except (OSError, p.Problem, ValueError, RecursionError):
                self._state = None
                LOGGER.warning("Could not load the saved game VPN state")

    @property
    def state(self):
        if self._state is None:
            raise p.Problem("وضعیت ذخیره‌شدهٔ VPN بازی خوانده نشد. فایل را بررسی و پنل را دوباره راه‌اندازی کنید.")
        return self._state

    def read_state(self):
        state = json.loads(read_text(self.path))
        if not isinstance(state, dict) or not all(
            isinstance(state.get(section), dict) for section in ("gateway", "clients", "ingress")
        ):
            raise ValueError("invalid VPN state")
        return state

    def write(self, name, value):
        if not self.demo:
            path = self.directory / name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            p.atomic(path, value, 0o600)

    def commit(self, state):
        if self._state is None:
            raise p.Problem("فایل وضعیت VPN قابل بازنویسی نیست.")
        self.write("state.json", json.dumps(state, ensure_ascii=False))
        self._state = state

    def service(self, kind, action):
        if not self.demo:
            p.systemctl(action, f"paqet-game-{kind}.service")

    def services(self):
        gateway = self.state["gateway"]
        known = [kind for kind, field in (("wireguard", "wg_public"), ("openvpn", "ca")) if field in gateway]
        if self.demo:
            return {kind: kind in gateway.get("protocols", []) for kind in known}
        return {kind: p.systemctl("is-active", f"paqet-game-{kind}.service", required=False).returncode == 0
                for kind in known}

    def protocol_files(self, kind, gateway, clients, *, include_service_config=True):
        files = {}
        if kind == "wireguard" or include_service_config:
            filename, config = gateway_config(kind, self.directory, gateway, clients)
            files[filename] = config
        if kind == "wireguard":
            return files

        files.update({
            "ca.crt": gateway["ca"],
            "server.crt": gateway["server_cert"],
            "server.key": gateway["server_key"],
            "tls-crypt.key": gateway["tls_crypt"],
        })
        ccd = self.directory / "ccd"
        if not self.demo:
            ccd.mkdir(parents=True, exist_ok=True, mode=0o700)
            for path in ccd.iterdir():
                if CLIENT_ID.fullmatch(path.name) and clients.get(path.name, {}).get("protocol") != "openvpn":
                    files[f"ccd/{path.name}"] = None
        for key, row in clients.items():
            if row["protocol"] == "openvpn":
                files[f"ccd/{key}"] = f"ifconfig-push {NETWORKS['openvpn'][row['slot']]} 255.255.255.0\n"
        return files

    def read_managed_file(self, name):
        try:
            return read_text(self.directory / name)
        except FileNotFoundError:
            return None

    def write_managed_file(self, name, value):
        if value is None:
            (self.directory / name).unlink(missing_ok=True)
        else:
            self.write(name, value)

    def publish_files(self, files, written):
        if self.demo:
            return
        for name, value in files.items():
            previous = self.read_managed_file(name)
            if value != previous:
                self.write_managed_file(name, value)
                written.append((name, previous, value))

    def restore_files(self, written):
        failed = []
        for name, previous, value in reversed(written):
            try:
                if self.read_managed_file(name) != value:
                    raise p.Problem("VPN file changed after it was written")
                self.write_managed_file(name, previous)
            except MUTATION_FAILURES:
                LOGGER.exception("Could not restore a managed VPN file: %s", name)
                failed.append(name)
        return failed

    def service_state(self, kind):
        if self.demo:
            configured = kind in self.state["gateway"].get("protocols", [])
            return configured, "enabled" if configured else "disabled"
        unit = f"paqet-game-{kind}.service"
        active = p.systemctl("is-active", unit, required=False).returncode == 0
        enabled = p.systemctl("is-enabled", unit, required=False).stdout.strip()
        return active, enabled

    def restore_gateway_services(self, touched, previous_states, written):
        failed = []
        for kind in reversed(touched):
            active, _ = previous_states[kind]
            if not active:
                try:
                    self.service(kind, "stop")
                except MUTATION_FAILURES:
                    LOGGER.exception("Could not stop the newly started %s gateway", kind)
                    failed.append(kind)
        # WireGuard needs its current configuration to shut down cleanly.
        # Keep the new files available if stopping a gateway failed.
        if failed:
            return failed

        failed = self.restore_files(written)
        if failed:
            return failed
        for kind in reversed(touched):
            active, enabled = previous_states[kind]
            try:
                _, current_enablement = self.service_state(kind)
                if enabled != current_enablement:
                    if enabled == "enabled-runtime":
                        self.service(kind, "disable")
                        if not self.demo:
                            p.systemctl("enable", "--runtime", f"paqet-game-{kind}.service")
                    else:
                        self.service(kind, "enable" if enabled == "enabled" else "disable")
                if active:
                    self.service(kind, "start")
            except MUTATION_FAILURES:
                LOGGER.exception("Could not restore the systemd state of the %s gateway", kind)
                failed.append(kind)
        return failed

    def check_resources(self, protocols):
        if self.demo:
            return
        routes = json.loads(p.run("ip", "-j", "-4", "route", "show").stdout)
        sockets = self.manager.operations.listeners()["udp"]
        for kind in protocols:
            if kind in self.state["gateway"].get("protocols", []):
                continue
            if PORTS[kind] in sockets:
                raise p.Problem(f"پورت UDP {PORTS[kind]} روی گیرنده در حال استفاده است.")
            if any(NETWORKS[kind].overlaps(ipaddress.IPv4Network(route["dst"], strict=False))
                   for route in routes if route.get("dst") not in (None, "default")):
                raise p.Problem(f"شبکهٔ {NETWORKS[kind]} با مسیر موجود میزبان تداخل دارد.")
            command = "/usr/bin/wg-quick" if kind == "wireguard" else "/usr/sbin/openvpn"
            if not Path(command).is_file():
                raise p.Problem("ابزار VPN روی سرور نصب نشده است. ابتدا پنل را به‌روز کنید.")
            if kind == "openvpn" and not Path("/dev/net/tun").exists():
                raise p.Problem("این میزبان دسترسی TUN ندارد.")

    def gateway(self, data):
        requested = data.get("protocols")
        if not isinstance(requested, list) or not requested or any(not isinstance(kind, str) or kind not in PORTS for kind in requested):
            raise p.Problem("حداقل یک پروتکل را انتخاب کنید.")
        protocols = list(dict.fromkeys(requested))
        tunnel = self.active_tunnel(data.get("tunnel"), "server")
        address = public_endpoint(data.get("address"))
        _, port = p.endpoint(tunnel["endpoint"], True)
        previous = self.state["gateway"]
        gateway = {**previous, "address": address, "port": port, "tunnel": tunnel["name"], "protocols": protocols}
        return self.apply_gateway(gateway)

    def stop_gateway(self):
        if not self.state["gateway"]:
            raise p.Problem("گیرنده هنوز تنظیم نشده است.")
        return self.apply_gateway({**self.state["gateway"], "protocols": []})

    def apply_gateway(self, gateway):
        protocols = gateway["protocols"]
        prior = self.state["gateway"].get("protocols", [])
        self.check_resources(protocols)
        clients = self.state["clients"]
        files = {}
        for kind in protocols:
            if kind == "wireguard" and "wg_private" not in gateway:
                gateway["wg_private"], gateway["wg_public"] = wireguard_keys()
            if kind == "openvpn":
                ensure_openvpn_keys(gateway)
            files.update(self.protocol_files(kind, gateway, clients))

        removed = [kind for kind in prior if kind not in protocols]
        previous_states = {kind: self.service_state(kind) for kind in [*protocols, *removed]}
        touched, written = [], []
        try:
            self.publish_files(files, written)
            for kind in protocols:
                touched.append(kind)
                if kind not in prior:
                    self.service(kind, "enable")
                self.service(kind, "start")
                if not self.demo and not self.service_state(kind)[0]:
                    raise p.Problem("سرویس VPN پس از راه‌اندازی فعال نشد.")
            for kind in removed:
                touched.append(kind)
                self.service(kind, "disable")
                self.service(kind, "stop")
            self.commit({**self.state, "gateway": gateway})
        except MUTATION_FAILURES as error:
            failed = self.restore_gateway_services(touched, previous_states, written)
            if failed:
                raise p.Problem("بازگرداندن وضعیت قبلی گیرندهٔ VPN کامل نشد. گزارش سرویس را بررسی کنید.") from error
            raise
        return self.view()

    def active_tunnel(self, name, role):
        if not isinstance(name, str) or len(name) > 64:
            raise p.Problem("تونل فعال را انتخاب کنید.")
        row = next((row for row in self.manager.inventory() if row["name"] == name and row["role"] == role
                    and row["state"] == "active"), None)
        if not row:
            raise p.Problem("تونل انتخاب‌شده فعال نیست یا نقش آن با این مرحله هماهنگ نیست.")
        return row

    def gateway_file(self):
        gateway = self.state["gateway"]
        if not gateway.get("protocols"):
            raise p.Problem("ابتدا گیرندهٔ VPN را روی سرور خارج آماده کنید.")
        return {"format": FORMAT, **{key: gateway[key] for key in ("address", "port", "protocols")}}

    def ingress(self, data):
        profile = data.get("profile")
        if not isinstance(profile, dict) or profile.get("format") != FORMAT:
            raise p.Problem("فایل اتصال گیرنده معتبر نیست.")
        address = public_endpoint(profile.get("address"))
        port = p.number(profile.get("port"), 1, 65535, "پورت Paqet")
        protocols = profile.get("protocols")
        if (not isinstance(protocols, list) or not protocols or len(protocols) > len(PORTS) or
                any(not isinstance(kind, str) or kind not in PORTS for kind in protocols) or len(set(protocols)) != len(protocols)):
            raise p.Problem("پروتکل‌های فایل معتبر نیستند.")
        row = self.active_tunnel(data.get("tunnel"), "client")
        remote, remote_port = p.endpoint(row["endpoint"], False)
        if (remote != address or remote_port != port) and not self.demo:
            raise p.Problem("آدرس یا پورت سرور Paqet با فایل گیرنده مطابقت ندارد. تونل کلاینت درست را انتخاب کنید.")
        public = public_endpoint(data.get("address"), hostname=True)
        name = row["name"]
        current = self.manager.full_config(name)
        config = self.manager.parse_configuration(current["yaml"])
        existing = config.get("forward") or []
        rules = []
        for kind in protocols:
            listen = p.number(data.get(kind) or PORTS[kind], 1024, 65535, "پورت UDP ورودی")
            rule = {"listen": f"0.0.0.0:{listen}", "target": f"127.0.0.1:{PORTS[kind]}", "protocol": "udp"}
            if any(item["listen"] == rule["listen"] for item in rules):
                raise p.Problem("پورت ورودی هر پروتکل باید جدا باشد.")
            same_port = [item for item in existing if item.get("protocol") == "udp" and p.endpoint(item.get("listen"), True)[1] == listen]
            if rule not in same_port and (same_port or listen in self.manager.operations.listeners()["udp"]):
                raise p.Problem(f"پورت UDP {listen} روی ورودی در حال استفاده است.")
            rules.append(rule)

        previous = self.state["ingress"]
        if previous and (previous["tunnel"] != name or previous["rules"] != rules):
            raise p.Problem("پیش از تغییر تونل یا پورت‌ها، ورودی قبلی را از همین بخش جدا کنید.")
        added = [rule for rule in rules if rule not in existing]
        config["forward"] = [*existing, *added]
        state = {"tunnel": name, "address": public, "rules": rules,
                 "managed": [*previous.get("managed", []), *added],
                 "ports": {kind: int(rule["listen"].rsplit(":", 1)[1]) for kind, rule in zip(protocols, rules)}}
        self.apply_ingress(current, config, name, state, bool(added))
        return self.view()

    def apply_ingress(self, current, config, name, state, changed):
        proposed = {**self.state, "ingress": state}
        updated = yaml.safe_dump(config, sort_keys=False)
        if changed:
            self.manager.replace_config(name, {"yaml": updated, "revision": current["revision"]})
        try:
            self.commit(proposed)
        except MUTATION_FAILURES as error:
            if changed:
                try:
                    self.manager.replace_config(name, {"yaml": current["yaml"], "revision": revision(updated)})
                except MUTATION_FAILURES:
                    LOGGER.exception("Could not restore Paqet forwards after VPN ingress state write failed")
                    raise p.Problem("ثبت ورودی انجام نشد و بازگشت فورواردهای تونل نیاز به بررسی دارد.") from error
            raise

    def disconnect(self):
        ingress = self.state["ingress"]
        if ingress:
            name = ingress["tunnel"]
            current = self.manager.full_config(name)
            config = self.manager.parse_configuration(current["yaml"])
            existing = config.get("forward") or []
            config["forward"] = [rule for rule in existing if rule not in ingress["managed"]]
            self.apply_ingress(current, config, name, {}, config["forward"] != existing)
        return self.view()

    def current_sdr_routes(self, game):
        if game != "cs2":
            raise p.Problem("فهرست رلهٔ Valve در حال حاضر برای Counter-Strike 2 در دسترس است.")
        if self.demo:
            return ["155.133.248.36/32"]
        now = time.monotonic()
        if self.sdr_cache and now < self.sdr_cache[0]:
            return self.sdr_cache[1]
        connection = http.client.HTTPSConnection("api.steampowered.com", timeout=4)
        try:
            connection.request("GET", "/ISteamApps/GetSDRConfig/v1/?appid=730")
            response = connection.getresponse()
            body = response.read(262145)
            if response.status != 200 or len(body) > 262144:
                raise ValueError("invalid Valve relay response")
            routes = valve_relay_routes(json.loads(body))
        except (OSError, ValueError, http.client.HTTPException, p.Problem) as error:
            raise p.Problem("فهرست زندهٔ Valve در دسترس نیست. دوباره تلاش کنید یا مسیریابی خودکار IPv4 را انتخاب کنید.") from error
        finally:
            connection.close()
        self.sdr_cache = (now + 1800, routes)
        return routes

    def client_config(self, data, kind, slot, key):
        gateway = self.state["gateway"]
        endpoint = public_endpoint(data.get("address"), hostname=True)
        port = p.number(data.get("port") or PORTS[kind], 1024, 65535, "پورت UDP ورودی")
        dns = public_endpoint(data.get("dns") or DEFAULT_DNS)
        routes = profile_routes(data, relays=self.current_sdr_routes(data.get("game")) if data.get("routing") == "sdr" else None)
        return client_profile(kind, gateway, endpoint, port, dns, routes, slot, key)

    def update_wireguard_peer(self, public, *, slot=None):
        if self.demo:
            return
        command = ("remove",) if slot is None else ("allowed-ips", str(NETWORKS["wireguard"][slot]) + "/32")
        p.run("wg", "set", "paqetwg", "peer", public, *command)

    def issue_client(self, data):
        kind = data.get("protocol")
        if kind not in self.state["gateway"].get("protocols", []):
            raise p.Problem("این پروتکل روی گیرنده فعال نشده است.")
        game = data.get("game", "")
        if not isinstance(game, str) or game and game not in GAME_TITLES:
            raise p.Problem("عنوان بازی در کاتالوگ پیدا نشد.")
        label = data.get("label") or (GAME_TITLES[game][1] if game else "")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 60 or not label.strip().isprintable():
            raise p.Problem("نام پروفایل باید بین ۱ تا ۶۰ نویسه باشد.")
        clients = self.state["clients"]
        if len(clients) >= ALLOWED_CLIENTS:
            raise p.Problem("سقف تعداد پروفایل‌های این میزبان پر شده است.")
        used = {row["slot"] for row in clients.values() if row["protocol"] == kind}
        slot = next(slot for slot in range(10, 250) if slot not in used)
        key = "pg-" + secrets.token_hex(8)
        public, config, extension = self.client_config(data, kind, slot, key)
        row = {"label": label.strip(), "protocol": kind, "slot": slot, "public": public, "created": int(time.time()), "game": game}
        self.apply_clients({**clients, key: row}, key, row, revoke=False)
        return {"name": key + "." + extension, "config": config}

    def revoke_client(self, key):
        row = self.state["clients"].get(key) if isinstance(key, str) else None
        if not row:
            raise p.Problem("پروفایل پیدا نشد.")
        clients = {name: item for name, item in self.state["clients"].items() if name != key}
        self.apply_clients(clients, key, row, revoke=True)
        return self.view()

    def restart_gateway(self, kind):
        self.service(kind, "restart")
        if not self.demo and not self.service_state(kind)[0]:
            raise p.Problem("سرویس VPN پس از راه‌اندازی مجدد فعال نشد.")

    def apply_clients(self, clients, key, row, *, revoke):
        kind = row["protocol"]
        gateway = self.state["gateway"]
        files = self.protocol_files(kind, gateway, clients, include_service_config=False)
        running = self.services().get(kind)
        written = []
        runtime_attempted = False
        try:
            self.publish_files(files, written)
            if kind == "wireguard" and running:
                runtime_attempted = True
                self.update_wireguard_peer(row["public"], slot=None if revoke else row["slot"])
            elif revoke and running:
                runtime_attempted = True
                self.restart_gateway(kind)
            self.commit({**self.state, "clients": clients})
        except MUTATION_FAILURES as error:
            failed = bool(self.restore_files(written))
            if runtime_attempted:
                try:
                    if kind == "wireguard":
                        self.update_wireguard_peer(row["public"], slot=row["slot"] if revoke else None)
                    else:
                        self.restart_gateway(kind)
                except MUTATION_FAILURES:
                    LOGGER.exception("Could not restore the running %s VPN configuration", kind)
                    failed = True
            if failed:
                raise p.Problem("بازگرداندن وضعیت قبلی پروفایل VPN کامل نشد. گزارش سرویس را بررسی کنید.") from error
            raise

    def handshakes(self, services):
        if self.demo:
            return {}, set()
        wireguard, openvpn = {}, set()
        if "wireguard" in self.state["gateway"].get("protocols", []):
            result = p.run("wg", "show", "paqetwg", "latest-handshakes", required=False)
            for line in result.stdout.splitlines():
                fields = line.split()
                if len(fields) == 2 and fields[1].isdigit():
                    wireguard[fields[0]] = int(fields[1])
        path = self.directory / "openvpn-status.csv"
        if path.is_file() and services.get("openvpn"):
            for line in path.read_text().splitlines():
                fields = line.split("\t")
                if len(fields) > 2 and fields[0] == "CLIENT_LIST":
                    openvpn.add(fields[1])
        return wireguard, openvpn

    def view(self):
        gateway = self.state["gateway"]
        ingress = self.state["ingress"]
        rows = self.manager.inventory()
        tunnel = next((row for row in rows if row["name"] == ingress.get("tunnel")), {})
        running = self.services()
        wireguard, openvpn = self.handshakes(running)
        return {
            "demo": self.demo,
            "gateway": {**{key: gateway[key] for key in ("address", "tunnel", "protocols") if key in gateway},
                        "services": running},
            "ingress": {**{key: ingress[key] for key in ("address", "tunnel", "ports") if key in ingress},
                        "active": bool(ingress and tunnel.get("state") == "active" and
                                       all(rule in tunnel["forwards"] for rule in ingress["rules"]))},
            "tunnels": {role: [{"name": row["name"], "endpoint": row["endpoint"]} for row in rows
                              if row["role"] == role and row["state"] == "active"]
                        for role in ("client", "server")},
            "clients": [{"id": key, "label": row["label"], "protocol": row["protocol"],
                         "ip": str(NETWORKS[row["protocol"]][row["slot"]]), "created": row["created"],
                         "handshake": wireguard.get(row["public"], 0), "online": key in openvpn,
                         "game": GAME_TITLES.get(row.get("game"), ("", ""))[1]}
                        for key, row in self.state["clients"].items()],
            "defaults": PORTS, "test": {kind: str(net[1]) for kind, net in NETWORKS.items()},
        }
