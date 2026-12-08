"""WireGuard and OpenVPN gateways and matching Paqet UDP ingress rules."""
import base64
from datetime import datetime, timedelta, timezone
import http.client
import ipaddress
import json
from pathlib import Path
import re
import secrets
import subprocess
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, x25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
import yaml

from dns_catalog import GAME_TITLES
import panel_common as p


PORTS = {"wireguard": 51820, "openvpn": 1194}
NETWORKS = {kind: ipaddress.IPv4Network(f"10.77.{number}.0/24")
            for kind, number in (("wireguard", 42), ("openvpn", 43))}
MTU = 1280
ALLOWED_CLIENTS = 64
FORMAT = "paqet-game-vpn-v1"
DEFAULT_DNS = "1.1.1.1"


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


def wireguard_keys():
    key = x25519.X25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return tuple(base64.b64encode(value).decode() for value in (private, public))


def pem_key(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


def certificate(key, name, *, issuer=None, signing_key=None, usage=None):
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(timezone.utc)
    ca = issuer is None
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject if ca else issuer.subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=3650 if ca else 365))
               .add_extension(x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True)
               .add_extension(x509.KeyUsage(digital_signature=not ca, content_commitment=False, key_encipherment=False,
                                            data_encipherment=False, key_agreement=False, key_cert_sign=ca, crl_sign=ca,
                                            encipher_only=False, decipher_only=False), critical=True))
    if usage:
        builder = builder.add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
    return builder.sign(signing_key or key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode()


class GameVPN:
    def __init__(self, directory, manager):
        self.manager = manager
        self.demo = manager.demo
        self.directory = directory / "game-vpn"
        self.path = self.directory / "state.json"
        self.state = {"gateway": {}, "clients": {}, "ingress": {}}
        self.sdr_cache = None
        if not self.demo and self.path.is_file():
            self.state = json.loads(self.path.read_text())

    def write(self, name, value):
        if not self.demo:
            path = self.directory / name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            p.atomic(path, value, 0o600)

    def commit(self, state):
        self.write("state.json", json.dumps(state, ensure_ascii=False))
        self.state = state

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

    def gateway_config(self, kind, gateway, clients):
        if kind == "wireguard":
            peers = ["[Peer]\nPublicKey = " + row["public"] + f"\nAllowedIPs = {NETWORKS[kind][row['slot']]}/32"
                     for row in clients.values() if row["protocol"] == kind]
            header = f"[Interface]\nPrivateKey = {gateway['wg_private']}\nAddress = {NETWORKS[kind][1]}/24\nListenPort = {PORTS[kind]}\nMTU = {MTU}"
            return "paqetwg.conf", "\n\n".join([header, *peers]) + "\n"
        directory = self.directory
        return "openvpn.conf", f"""local 127.0.0.1
port {PORTS[kind]}
proto udp4
dev paovpn0
dev-type tun
topology subnet
server {NETWORKS[kind].network_address} {NETWORKS[kind].netmask}
ca {directory}/ca.crt
cert {directory}/server.crt
key {directory}/server.key
tls-crypt {directory}/tls-crypt.key
dh none
tls-version-min 1.2
remote-cert-tls client
data-ciphers AES-128-GCM:AES-256-GCM:CHACHA20-POLY1305
allow-compression no
client-config-dir {directory}/ccd
ccd-exclusive
tun-mtu {MTU}
mssfix 1250
keepalive 10 60
persist-key
persist-tun
explicit-exit-notify 1
status {directory}/openvpn-status.csv 10
status-version 3
verb 3
"""

    def openvpn_keys(self, gateway):
        if gateway.get("ca_key"):
            return
        ca_key, server_key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
        ca = certificate(ca_key, "Paqet Gaming CA")
        server_cert = certificate(server_key, "paqet-gaming", issuer=x509.load_pem_x509_certificate(ca.encode()),
                                  signing_key=ca_key, usage=ExtendedKeyUsageOID.SERVER_AUTH)
        gateway.update(ca_key=pem_key(ca_key), ca=ca, server_key=pem_key(server_key), server_cert=server_cert,
                       tls_crypt="-----BEGIN OpenVPN Static key V1-----\n" +
                       "\n".join(secrets.token_hex(16) for _ in range(16)) + "\n-----END OpenVPN Static key V1-----\n")

    def prepare_openvpn(self, gateway, clients):
        for name, field in (("ca.crt", "ca"), ("server.crt", "server_cert"), ("server.key", "server_key"), ("tls-crypt.key", "tls_crypt")):
            self.write(name, gateway[field])
        if not self.demo:
            (self.directory / "ccd").mkdir(exist_ok=True, mode=0o700)
            for path in (self.directory / "ccd").iterdir():
                if path.name not in clients:
                    path.unlink()
        for key, row in clients.items():
            if row["protocol"] == "openvpn":
                self.write("ccd/" + key, f"ifconfig-push {NETWORKS['openvpn'][row['slot']]} 255.255.255.0\n")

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
        previous = self.state["gateway"]
        clients = self.state["clients"]
        prior = previous.get("protocols", [])
        self.check_resources(protocols)
        changed = []
        try:
            for kind in protocols:
                if kind == "wireguard" and "wg_private" not in gateway:
                    gateway["wg_private"], gateway["wg_public"] = wireguard_keys()
                if kind == "openvpn":
                    self.openvpn_keys(gateway)
                    self.prepare_openvpn(gateway, clients)
                self.write(*self.gateway_config(kind, gateway, clients))
                if kind not in prior:
                    changed.append(kind)
                    self.service(kind, "enable")
                self.service(kind, "start")
            for kind in set(prior) - set(protocols):
                changed.append(kind)
                self.service(kind, "disable")
                self.service(kind, "stop")
            self.commit({**self.state, "gateway": gateway})
        except (p.Problem, OSError, subprocess.SubprocessError):
            for kind in reversed(changed):
                if kind in prior:
                    self.service(kind, "enable")
                    self.service(kind, "start")
                else:
                    self.service(kind, "disable")
                    self.service(kind, "stop")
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
        updated = yaml.safe_dump(config, sort_keys=False)
        if changed:
            self.manager.replace_config(name, {"yaml": updated, "revision": current["revision"]})
        try:
            self.commit({**self.state, "ingress": state})
        except OSError:
            if changed:
                latest = self.manager.full_config(name)
                self.manager.replace_config(name, {"yaml": current["yaml"], "revision": latest["revision"]})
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
        ip = NETWORKS[kind][slot]
        test = str(NETWORKS[kind][1])
        if kind == "wireguard":
            secret, public = wireguard_keys()
            allowed = routes if routes == ["0.0.0.0/0"] else [*routes, test + "/32", dns + "/32"]
            text = (f"[Interface]\nPrivateKey = {secret}\nAddress = {ip}/32\nDNS = {dns}\nMTU = {MTU}\n\n"
                    f"[Peer]\nPublicKey = {gateway['wg_public']}\nEndpoint = {endpoint}:{port}\n"
                    f"AllowedIPs = {', '.join(allowed)}\nPersistentKeepalive = 25\n")
            return public, text, "conf"
        private = ec.generate_private_key(ec.SECP256R1())
        ca_key = serialization.load_pem_private_key(gateway["ca_key"].encode(), password=None)
        cert = certificate(private, key, issuer=x509.load_pem_x509_certificate(gateway["ca"].encode()),
                           signing_key=ca_key, usage=ExtendedKeyUsageOID.CLIENT_AUTH)
        lines = ["client", "dev tun", "proto udp4", f"remote {endpoint} {port}", "nobind",
                 "persist-key", "persist-tun", "remote-cert-tls server", "verify-x509-name paqet-gaming name",
                 "tls-version-min 1.2", "data-ciphers AES-128-GCM:AES-256-GCM:CHACHA20-POLY1305",
                 "allow-compression no", f"tun-mtu {MTU}", "mssfix 1250", f"dhcp-option DNS {dns}"]
        if routes == ["0.0.0.0/0"]:
            lines.append("redirect-gateway def1")
        else:
            for route in [*routes, dns + "/32"]:
                network = ipaddress.IPv4Network(route)
                lines.append(f"route {network.network_address} {network.netmask}")
        for tag, value in (("ca", gateway["ca"]), ("cert", cert), ("key", pem_key(private)), ("tls-crypt", gateway["tls_crypt"])):
            lines.append(f"<{tag}>\n{value}</{tag}>")
        return "", "\n".join(lines) + "\n", "ovpn"

    def update_wireguard_peer(self, public, *, slot=None):
        if self.demo or not self.services().get("wireguard"):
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

    def apply_clients(self, clients, key, row, *, revoke):
        kind = row["protocol"]
        gateway = self.state["gateway"]
        previous = self.state["clients"]

        def update_files(table):
            if kind == "wireguard":
                self.write(*self.gateway_config(kind, gateway, table))
            else:
                self.prepare_openvpn(gateway, table)

        running = self.services().get(kind)
        try:
            update_files(clients)
            if kind == "wireguard":
                self.update_wireguard_peer(row["public"], slot=None if revoke else row["slot"])
            elif revoke and running:
                self.service(kind, "restart")
            self.commit({**self.state, "clients": clients})
        except (p.Problem, OSError, subprocess.SubprocessError):
            update_files(previous)
            if kind == "wireguard":
                self.update_wireguard_peer(row["public"], slot=row["slot"] if revoke else None)
            elif revoke and running:
                self.service(kind, "restart")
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
        rows = self.manager.inventory()
        gateway = self.state["gateway"]
        ingress = self.state["ingress"]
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
