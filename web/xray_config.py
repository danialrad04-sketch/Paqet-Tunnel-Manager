"""Private Xray VLESS profiles for multiple operator-owned nodes."""

import base64
import ipaddress
import re
import uuid
from urllib.parse import quote, urlencode, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

DNS_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")
HTTP_PATH = re.compile(r"/[A-Za-z0-9._~!$&'()*+,;=:@/%-]{0,199}")


def host(value):
    if not isinstance(value, str) or not value.isascii() or len(value) > 254 or "%" in value:
        raise ValueError("نام دامنه یا IP معتبر نیست.")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        name = value.lower().removesuffix(".")
        if len(name) <= 253 and DNS_NAME.fullmatch(name):
            return name
        raise ValueError("نام دامنه یا IP را بدون پورت وارد کنید.") from None


def bind_ip(value):
    if isinstance(value, str) and len(value) <= 45:
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    raise ValueError("نشانی شنود گیرنده باید یک IP معتبر باشد.")


def port(value):
    if (type(value) not in (int, str) or not re.fullmatch(r"[0-9]{1,5}", str(value))
            or not 1 <= int(value) <= 65535):
        raise ValueError("پورت باید بین ۱ تا ۶۵۵۳۵ باشد.")
    return int(value)


def http_probe(value):
    if value in (None, ""):
        return None
    try:
        if not isinstance(value, str) or len(value) > 1024 or any(not 33 <= ord(char) <= 126 for char in value):
            raise ValueError()
        url = urlsplit(value)
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None or url.fragment:
            raise ValueError()
        host(url.hostname)
        if url.port is not None:
            port(url.port)
        return value
    except ValueError:
        raise ValueError("یک URL معتبر HTTP یا HTTPS برای پایش وارد کنید.") from None


def encryption_pair(mode):
    key = X25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    prefix = f"mlkem768x25519plus.{mode}"
    private_text = base64.urlsafe_b64encode(private).decode().rstrip("=")
    public_text = base64.urlsafe_b64encode(public).decode().rstrip("=")
    return {"decryption": f"{prefix}.600s.{private_text}", "encryption": f"{prefix}.0rtt.{public_text}"}


def authority(address):
    return f"[{address}]" if ":" in address else address


def stream(hostname, path):
    return {"network": "raw", "security": "none", "rawSettings": {"header": {
        "type": "http", "request": {"version": "1.1", "method": "GET", "path": [path],
                                    "headers": {"Host": [authority(hostname)], "Connection": ["keep-alive"]}},
    }}}


def http_path(path):
    if not isinstance(path, str) or not HTTP_PATH.fullmatch(path):
        raise ValueError("مسیر HTTP باید با / شروع شود و فقط نویسه‌های ASCII مجاز داشته باشد.")
    return path


def make_profiles(data):
    addresses = data.get("nodes")
    if not isinstance(addresses, list) or not 1 <= len(addresses) <= 16:
        raise ValueError("از یک تا ۱۶ دامنه یا IP برای گره‌ها وارد کنید.")
    nodes = [host(address) for address in addresses]
    if len(nodes) != len(set(nodes)):
        raise ValueError("آدرس گره‌ها باید متفاوت باشند.")
    http_host = host(data.get("http_host"))
    path = http_path(data.get("path", "/"))
    listen = bind_ip(data.get("listen", "127.0.0.1"))
    native_port = port(data.get("native_port", 25565))
    xor_port = port(data.get("xor_port", 24443))
    socks_port = port(data.get("socks_port", 10808))
    if native_port == xor_port:
        raise ValueError("دو پورت گیرنده باید متفاوت باشند.")
    probe_url = http_probe(data.get("probe_url"))
    subscriber = str(uuid.uuid4())
    transport = stream(http_host, path)
    receiver = {"log": {"loglevel": "warning"}, "inbounds": [],
                "outbounds": [{"protocol": "freedom"}]}
    routes = []
    for mode, bind_port in (("native", native_port), ("xorpub", xor_port)):
        keys = encryption_pair(mode)
        receiver["inbounds"].append({"tag": mode, "listen": listen, "port": bind_port, "protocol": "vless",
                                     "settings": {"decryption": keys["decryption"], "clients": [{"id": subscriber}]},
                                     "streamSettings": transport})
        routes.append((mode, bind_port, keys["encryption"]))
    return {"receiver": receiver, **make_clients(nodes, http_host, path, routes, subscriber, socks_port, probe_url)}


def make_clients(nodes, http_host, path, routes, subscriber, socks_port=10808, probe_url=None):
    transport = stream(http_host, path)
    client = {"log": {"loglevel": "warning"}, "inbounds": [
        {"tag": "local-socks", "listen": "127.0.0.1", "port": socks_port,
         "protocol": "socks", "settings": {"udp": True}},
    ], "outbounds": []}
    links = []
    for index, address in enumerate(nodes, 1):
        for mode, bind_port, encryption in routes:
            tag = f"node-{index:02}-{mode}"
            query = urlencode({"type": "tcp", "headerType": "http", "host": authority(http_host),
                               "path": path, "security": "none", "encryption": encryption})
            links.append(f"vless://{subscriber}@{authority(address)}:{bind_port}?{query}#{quote(tag)}")
            client["outbounds"].append({"tag": tag, "protocol": "vless", "streamSettings": transport,
                                        "settings": {"address": address, "port": bind_port, "id": subscriber,
                                                     "encryption": encryption}})
    if probe_url:
        client["observatory"] = {"subjectSelector": ["node-"], "probeURL": probe_url,
                                 "probeInterval": "30s", "enableConcurrency": True}
        client["routing"] = {
            "rules": [{"type": "field", "inboundTag": ["local-socks"], "balancerTag": "measured"}],
            "balancers": [{"tag": "measured", "selector": ["node-"], "strategy": {"type": "leastPing"},
                           "fallbackTag": client["outbounds"][0]["tag"]}],
        }
    return {"client": client, "links": links}
