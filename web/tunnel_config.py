"""Creation and inspection of Paqet configuration files."""

import re
import secrets
from copy import deepcopy
from pathlib import Path

import yaml
from panel_common import NAME, Problem, endpoint, ipv4, mapping, number

MODES = ("normal", "fast", "fast2", "fast3")
DEFAULT_MTU = 1350
MIN_GUIDED_MTU = 256
MANUAL_DEFAULTS = dict(nodelay=0, interval=30, resend=2, nocongestion=0, wdelay=True, acknodelay=False)
KCP_PROFILES = {
    "balanced": {"mode": "fast", "mtu": DEFAULT_MTU},
    "resilient": {"mode": "fast2", "mtu": 1280, "smuxktimeout": 16},
    "low-latency": {"mode": "fast3", "mtu": DEFAULT_MTU},
    "low-overhead": {"mode": "normal", "mtu": DEFAULT_MTU},
}
KCP_NUMERIC = (
    "nodelay",
    "interval",
    "resend",
    "nocongestion",
    "rcvwnd",
    "sndwnd",
    "smuxbuf",
    "streambuf",
    "dshard",
    "pshard",
    "smuxkalive",
    "smuxktimeout",
)
KCP_BOOLEAN = ("wdelay", "acknodelay")
KCP_LIMITS = {
    "nodelay": 2, "interval": 5000, "resend": 255, "nocongestion": 1,
    "rcvwnd": 32768, "sndwnd": 32768, "dshard": 255, "pshard": 255,
    "smuxbuf": 2_147_483_647, "streambuf": 2_147_483_647,
    "smuxkalive": 86400, "smuxktimeout": 86400,
}
KCP_BLOCKS = ("aes", "aes-128", "aes-128-gcm", "aes-192", "salsa20", "blowfish", "twofish", "cast5",
              "3des", "tea", "xtea", "xor", "sm4", "none", "null", "")


def validate_kcp(transport):
    kcp = mapping(transport.get("kcp"))
    if kcp.get("mode", "fast") not in (*MODES, "manual", ""):
        raise Problem("حالت KCP معتبر نیست.")
    if kcp.get("block", "aes") not in KCP_BLOCKS:
        raise Problem("رمزنگاری KCP معتبر نیست.")
    for settings, field, low, high in ((kcp, "mtu", 50, 1500), (transport, "conn", 1, 256)):
        value = settings.get(field, 0)
        if type(value) is not int or (value and not low <= value <= high):
            raise Problem(f"مقدار {field} معتبر نیست.")
    for field, maximum in KCP_LIMITS.items():
        value = kcp.get(field, 0)
        if type(value) is not int or not 0 <= value <= maximum:
            raise Problem(f"مقدار {field} معتبر نیست.")
    if any(type(kcp.get(field, False)) is not bool for field in KCP_BOOLEAN):
        raise Problem("گزینه‌های تأخیر KCP باید مقدار روشن یا خاموش داشته باشند.")
    data, parity = kcp.get("dshard", 0), kcp.get("pshard", 0)
    if bool(data) != bool(parity) or data + parity > 256:
        raise Problem("FEC به هر دو مقدار dshard و pshard نیاز دارد و مجموع آن‌ها حداکثر ۲۵۶ است.")
    receive = kcp.get("smuxbuf") or 4 * 1024**2
    stream = kcp.get("streambuf") or 2 * 1024**2
    if not 1024 <= stream <= receive:
        raise Problem("بافر streambuf باید حداقل ۱۰۲۴ بایت و حداکثر به اندازهٔ smuxbuf باشد.")
    if (kcp.get("smuxktimeout") or 8) < (kcp.get("smuxkalive") or 2):
        raise Problem("مهلت SMUX باید برابر یا بزرگ‌تر از فاصلهٔ پیام زنده‌بودن باشد.")


def set_kcp_options(kcp, data, *, remove_empty=False):
    for field in (*KCP_NUMERIC, *KCP_BOOLEAN):
        if field not in data:
            continue
        value = data[field]
        if value == "":
            if remove_empty:
                kcp.pop(field, None)
            continue
        if field in KCP_LIMITS and re.fullmatch(r"[0-9]{1,10}", str(value)):
            kcp[field] = int(value)
        elif field in KCP_BOOLEAN and (type(value) is bool or value in ("true", "false")):
            kcp[field] = value is True or value == "true"
        else:
            raise Problem(f"مقدار {field} معتبر نیست.")


def parse_configuration(text, *, allow_aliases=False):
    if not isinstance(text, str):
        raise Problem("حجم فایل YAML معتبر نیست.")
    try:
        if len(text.encode("utf-8")) > 256 * 1024:
            raise Problem("حجم فایل YAML معتبر نیست.")
        if not allow_aliases and any(
            isinstance(token, yaml.tokens.AliasToken) for token in yaml.scan(text)
        ):
            raise Problem("ارجاع YAML مجاز نیست.")
        return mapping(yaml.safe_load(text))
    except (UnicodeError, yaml.YAMLError, RecursionError) as error:
        raise Problem("ساختار YAML معتبر نیست.") from error


def validate_configuration(config, panel_port):
    role = config.get("role")
    if role not in ("client", "server"):
        raise Problem("نقش باید client یا server باشد.")
    transport = mapping(config.get("transport"))
    key = mapping(transport.get("kcp")).get("key")
    if transport.get("protocol") != "kcp" or not isinstance(key, str) or not key:
        raise Problem("پروتکل KCP و کلید مشترک لازم است.")
    validate_kcp(transport)
    if role == "server":
        _, port = endpoint(mapping(config.get("listen")).get("addr"), True)
        if port == panel_port:
            raise Problem("پورت پنل رزرو شده است.")
        return port

    server = mapping(config.get("server")).get("addr")
    if not server or not (config.get("forward") or config.get("socks5")):
        raise Problem("آدرس سرور و دست‌کم یک forward یا socks5 لازم است.")
    endpoint(server, False)
    validate_client_listeners(config, panel_port)
    return None


def validate_client_listeners(config, panel_port):
    listeners: dict[tuple[int, str], set[str]] = {}
    wildcards = {"", "::", "0.0.0.0"}
    for group in ("forward", "socks5"):
        rules = config.get(group, [])
        if not isinstance(rules, list):
            raise Problem(f"{group} باید فهرست باشد.")
        for rule in rules:
            if not isinstance(rule, dict):
                raise Problem("قالب قانون انتقال یا SOCKS5 معتبر نیست.")
            protocol = rule.get("protocol") if group == "forward" else "tcp"
            if protocol not in ("tcp", "udp"):
                raise Problem("پروتکل باید tcp یا udp باشد.")
            bind, port = endpoint(rule.get("listen"), True)
            if group == "forward":
                endpoint(rule.get("target"), False)
            if port == panel_port and protocol == "tcp":
                raise Problem("پورت ورودی با پورت پنل تداخل دارد.")
            addresses = listeners.setdefault((port, protocol), set())
            if (
                bind in addresses
                or wildcards & addresses
                or (bind in wildcards and addresses)
            ):
                raise Problem("آدرس ورودی و پروتکل تکراری است.")
            addresses.add(bind)


def validate(data):
    name = data.get("name", "")
    role = data.get("role")
    inherited = mapping(mapping(data.get("transport")).get("kcp"))
    mode = data.get("mode") or inherited.get("mode") or "fast"
    if not isinstance(name, str) or not re.fullmatch(NAME, name):
        raise Problem(
            "نام تونل باید ۱ تا ۴۸ نویسهٔ لاتین، عدد، خط تیره یا زیرخط داشته باشد."
        )
    if role not in ("server", "client") or mode not in (*MODES, "manual"):
        raise Problem("نقش یا حالت KCP معتبر نیست.")

    port = number(data.get("port"), 1, 65535, "پورت تانل")
    transport = build_transport(data, role, mode)
    config = {
        "role": role,
        "log": {"level": data.get("level") or "info"},
        "transport": transport,
    }
    if role == "server":
        config["listen"] = {"addr": f":{port}"}
    else:
        config["server"] = {"addr": f"{ipv4(data.get('remote'))}:{port}"}
        config["forward"] = build_forwards(data.get("forwards", []))
        socks = build_socks(data)
        if socks:
            config["socks5"] = [socks]
        elif not config["forward"]:
            raise Problem("برای کلاینت یک قانون انتقال پورت یا پورت SOCKS5 وارد کنید.")
    return name, port, config


def build_transport(data, role, mode):
    key = data.get("key", "")
    if key == "" and role == "server":
        key = secrets.token_urlsafe(32)
    if (
        not isinstance(key, str)
        or not 8 <= len(key) <= 128
        or not key.isprintable()
        or key != key.strip()
    ):
        raise Problem("کلید مشترک باید ۸ تا ۱۲۸ نویسهٔ قابل چاپ داشته باشد.")

    transport = {"protocol": "kcp", "kcp": {"block": "aes"}}
    if data.get("transport") is not None:
        imported = mapping(data["transport"])
        if imported.get("protocol") != "kcp" or not isinstance(
            imported.get("kcp"), dict
        ):
            raise Problem("تنظیمات انتقال فایل جفت‌سازی معتبر نیست.")
        transport = deepcopy(imported)

    transport["conn"] = number(data.get("conn", transport.get("conn") or 1), 1, 256, "اتصال KCP")
    kcp = transport["kcp"]
    kcp.update(key=key, mode=mode, mtu=number(data.get("mtu", kcp.get("mtu") or DEFAULT_MTU), 50, 1500, "MTU"))
    if mode == "manual" and data.get("transport") is None:
        kcp.update(MANUAL_DEFAULTS)
    set_kcp_options(kcp, data)
    if data.get("block"):
        transport["kcp"]["block"] = data["block"]
    for field in ("tcpbuf", "udpbuf"):
        if value := data.get(field):
            raw = str(value)
            if not re.fullmatch(r"[0-9]{1,10}", raw) or int(raw) > 2_147_483_647:
                raise Problem("اندازه بافر معتبر نیست.")
            transport[field] = int(raw)
    validate_kcp(transport)
    return transport


def build_forwards(rules):
    if not isinstance(rules, list) or len(rules) > 24:
        raise Problem("حداکثر ۲۴ قانون انتقال پورت مجاز است.")
    forwards = []
    listeners: dict[tuple[int, str], set[str]] = {}
    wildcard = "0.0.0.0"
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("protocol") not in (
            "tcp",
            "udp",
            "both",
        ):
            raise Problem("پروتکل انتقال پورت معتبر نیست.")
        listen = number(rule.get("listen"), 1, 65535, "پورت ورودی")
        target = number(rule.get("target"), 1, 65535, "پورت مقصد")
        bind = ipv4(rule.get("listen_ip", wildcard))
        destination = ipv4(rule.get("target_ip", "127.0.0.1"))
        protocols = (
            ("tcp", "udp") if rule["protocol"] == "both" else (rule["protocol"],)
        )
        for protocol in protocols:
            addresses = listeners.setdefault((listen, protocol), set())
            if (
                bind in addresses
                or wildcard in addresses
                or (bind == wildcard and addresses)
            ):
                raise Problem("قانون انتقال پورت تکراری است.")
            addresses.add(bind)
            forwards.append(
                {
                    "listen": f"{bind}:{listen}",
                    "target": f"{destination}:{target}",
                    "protocol": protocol,
                }
            )
    return forwards


def build_socks(data):
    socks = data.get("socks", "")
    if socks == "":
        return None
    address = ipv4(data.get("socks_ip", "127.0.0.1"))
    port = number(socks, 1, 65535, "SOCKS5")
    settings = {"listen": f"{address}:{port}"}
    credentials = (data.get("socks_user"), data.get("socks_password"))
    if any(credentials):
        if not all(isinstance(value, str) and value for value in credentials):
            raise Problem("نام کاربری و رمز SOCKS5 را با هم وارد کنید.")
        settings.update(zip(("username", "password"), credentials, strict=True))
    return settings


def service_config_path(command):
    match = re.search(r"(?:^|\s)(?:-c|--config)(?:\s+|=)([^\s;]+)", command)
    return Path(match.group(1).strip("\"'")) if match else None


def config_role(config):
    role = config.get("role")
    if role in ("server", "client"):
        return role, "explicit"
    if role is None:
        server = bool(mapping(config.get("listen")).get("addr"))
        client = bool(mapping(config.get("server")).get("addr"))
        if client != server:
            return ("client" if client else "server"), "inferred"
    return "unknown", "unknown"


def coordinates(rows):
    roles = {row["role"] for row in rows if row["role"] in ("client", "server")}
    return next(iter(roles)) if len(roles) == 1 else "mixed" if roles else "unknown"


def summary(name, config, state, enabled, properties=None, source="default"):
    values = properties or {}
    transport = mapping(config.get("transport"))
    kcp = mapping(transport.get("kcp"))
    role, evidence = config_role(config)
    endpoint = mapping(config.get("listen" if role == "server" else "server"))
    network = mapping(config.get("network"))
    forwards = config.get("forward")
    forwards = (
        [
            {
                "listen": str(rule.get("listen", "")),
                "target": str(rule.get("target", "")),
                "protocol": str(rule.get("protocol", "")),
            }
            for rule in forwards[:256]
            if isinstance(rule, dict)
        ]
        if isinstance(forwards, list)
        else []
    )
    return {
        "name": name,
        "role": role,
        "evidence": evidence,
        "state": state,
        "enabled": enabled,
        "endpoint": str(endpoint.get("addr", "")),
        "source": source,
        "forwards": forwards,
        "interface": str(network.get("interface", "")),
        "local": str(mapping(network.get("ipv4")).get("addr", "")),
        "buffers": {
            "sockbuf": mapping(network.get("pcap")).get("sockbuf"),
            "tcpbuf": transport.get("tcpbuf"),
            "udpbuf": transport.get("udpbuf"),
        },
        "level": str(mapping(config.get("log")).get("level", "")),
        "block": str(kcp.get("block") or "aes"),
        "advanced": {
            field: kcp[field] for field in (*KCP_NUMERIC, *KCP_BOOLEAN) if field in kcp
        },
        "mode": str(kcp.get("mode", "")),
        "mtu": str(kcp.get("mtu", "")),
        "conn": str(transport.get("conn", "")),
        "restarts": values.get("NRestarts", ""),
        "pid": values.get("MainPID", ""),
        "result": values.get("Result", ""),
        "since": values.get("ActiveEnterTimestamp", ""),
        "tunable": bool(kcp)
        and evidence == "explicit"
        and source in ("default", "alternate")
        and state != "unregistered",
    }
