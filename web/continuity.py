"""Panel lifecycle for isolated Go Resume pairs. No secrets in inventory."""
import base64
import datetime
import hashlib
import json
import os
import re
import stat
import secrets
import threading
import time
from pathlib import Path

from panel_common import STATE as BINARY_STATE, Problem, atomic, number, systemctl

ROOT = Path("/etc/paqet-continuity")
BINARY = Path("/usr/local/bin/paqet-resume")
UNIT = Path("/etc/systemd/system/pqresume@.service")
NAME = r"[a-z][a-z0-9-]{0,30}"
LOCK = threading.RLock()
LIMITS = {"Sessions": (1, 512, 64), "Memory": (8, 1024, 128),
          "Grace": (10, 300, 60), "Rate": (0, 10000, 0), "TTL": (20, 2000, 200)}


def release_ready(directory):
    """Check the installed files against the receipt of the verified release."""
    try:
        if not os.access(BINARY, os.X_OK) or not ROOT.is_dir():
            return False
        receipt = (directory / "resume.sha256").read_text(encoding="ascii").splitlines()
        for index, (label, path) in enumerate((("engine", BINARY), ("unit", UNIT))):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 << 20:
                return False
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if receipt[index] != f"{digest}  {label}":
                return False
        return len(receipt) == 2
    except (OSError, UnicodeError, IndexError):
        return False


def older_worker(name):
    """Only trust the PID reported by systemd, not a writable status file."""
    result = systemctl("show", "-p", "MainPID", "--value", f"pqresume@{name}.service", required=False)
    pid = result.stdout.strip()
    if not pid.isdecimal() or int(pid) <= 1:
        return False
    exe = Path("/proc") / pid / "exe"
    try:
        return os.readlink(exe) == str(BINARY) + " (deleted)" and not exe.samefile(BINARY)
    except OSError:
        return False


def activate_entries():
    # A running exit owns the destination socket, and a UDP entry owns its
    # source-port mapping. Neither can safely be restarted by the installer.
    for path in sorted(ROOT.glob("*/config.json")):
        name = path.parent.name
        if not re.fullmatch(NAME, name):
            continue
        config = load(path)
        if config["Role"] == "entry" and config["Mode"] == "tcp" and older_worker(name):
            systemctl("kill", "--kill-who=main", "--signal=USR2", f"pqresume@{name}.service", required=False)


def policy(data):
    result = {key: number(data.get(key, default), low, high, key)
              for key, (low, high, default) in LIMITS.items()}
    for key in ("Drain", "Warm"):
        value = data.get(key, key == "Warm")
        if not isinstance(value, bool):
            raise Problem("مقدار سیاست نامعتبر است.")
        result[key] = value
    return result


def authority():
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ed25519

    key = ed25519.Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Paqet Resume")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(hours=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(key, None))
    return {"Root": cert.public_bytes(ser.Encoding.DER).hex(),
            "Seed": key.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption()).hex()}


def invite(c):
    obj = {k: c[k] for k in ("Root", "Token", "Expires", "Listen", "Mode")}
    return "PQR2." + base64.urlsafe_b64encode(json.dumps(obj).encode()).decode()


def decode(code):
    from cryptography import x509
    try:
        if not isinstance(code, str) or not code.startswith("PQR2.") or len(code) > 4000:
            raise ValueError
        obj = json.loads(base64.b64decode(code[5:], altchars=b"-_", validate=True))
        if (obj["Mode"] not in ("tcp", "udp") or not re.fullmatch("[0-9a-f]{64}", obj["Token"])
                or not time.time() < obj["Expires"] <= time.time()+960):
            raise ValueError
        cert = x509.load_der_x509_certificate(bytes.fromhex(obj["Root"]))
        if not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
            raise ValueError
        return obj
    except (ValueError, KeyError, TypeError, x509.ExtensionNotFound) as exc:
        raise Problem("کد اتصال معتبر نیست یا مهلت ۱۵ دقیقه‌ای آن گذشته است.") from exc


def load(path):
    return json.loads(path.read_text())


def store(path, obj, mode=0o600):
    atomic(path, json.dumps(obj), mode)


def snapshot(c, limits):
    view = {key: c[key] for key in ("Name", "Role", "Mode", "Listen", "Target", "Paths")}
    view["policy"] = limits
    return view


def live_status(state):
    # A worker can write this directory. Read only a regular, bounded file.
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(state / "status.json", flags), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            return None
        obj = json.loads(source.read(16384))
    if not isinstance(obj, dict) or not 0 <= time.time() - obj["time"] < 5:
        return None
    if not isinstance(obj.get("paths"), list) or not all(isinstance(p, dict) for p in obj["paths"]):
        return None
    return {k: obj.get(k) for k in ("live", "memory", "recovered", "expired", "bytes", "error", "paths", "paired", "pid")}


def inventory(manager):
    clients = [r["name"] for r in manager.inventory()
               if r["role"] == "client" and r["state"] == "active"]
    if manager.demo:
        return {"available": True, "demo": True, "clients": clients,
                "items": list(manager.resume_demo.values())}
    items = []
    for path in sorted(ROOT.glob("*/config.json")):
        name = path.parent.name
        if not re.fullmatch(NAME, name):
            continue
        item = snapshot(load(path), load(path.parent / "policy.json"))
        state = Path("/var/lib") / ("pqresume-" + name)
        try:
            status = live_status(state)
            if status:
                item["status"] = status
                item["pending_upgrade"] = older_worker(name)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        items.append(item)
    return {"available": release_ready(BINARY_STATE), "clients": clients, "items": items}


def paths(manager, data, port, rollback):
    result = []
    for label in ("primary", "backup"):
        tunnel = data.get(label)
        if not tunnel:
            continue
        if not isinstance(tunnel, str) or any(row["Tunnel"] == tunnel for row in result):
            raise Problem("مسیرهای مجزا انتخاب کنید.")
        if data.get("confirm") is not True:
            raise Problem("تغییر فوروارد نیاز به تأیید دارد.")
        local, restored = manager.continuity_forward(tunnel, port)
        if restored:
            rollback.append((tunnel, restored))
        net = manager.config(tunnel).get("network") or {}
        interface = net.get("interface", "")
        router = (net.get("ipv4") or {}).get("router_mac", "")
        domain = hashlib.sha256(f"{interface}/{router}".encode()).hexdigest()[:12] if interface or router else ""
        result.append({"Port": local, "Domain": domain, "Tunnel": tunnel})
    if not result:
        for field in ("port", "alternate"):
            if data.get(field):
                result.append({"Port": number(data[field], 1024, 65535, "فوروارد"), "Domain": "", "Tunnel": ""})
    if not result or len({p["Port"] for p in result}) != len(result):
        raise Problem("یک یا دو مسیر مجزا به همان خروجی لازم است.")
    return result


def create(manager, data, name, limits):
    directory = ROOT / name
    role, mode = data.get("role"), data.get("mode")
    if role not in ("entry", "exit") or mode not in ("tcp", "udp"):
        raise Problem("نقش یا نوع انتقال معتبر نیست.")
    listen = number(data.get("listen"), 1024, 65535, "ورودی")
    c = dict(Name=name, Role=role, Mode=mode, Listen=listen, Paths=[], Target=0,
             Policy=str(directory / "policy.json"), State="/var/lib/pqresume-" + name)
    unit = f"pqresume@{name}.service"
    rollback = []
    made = False
    if role == "exit":
        target = number(data.get("target"), 1, 65535, "مقصد")
        if target in (listen, manager.panel_port):
            raise Problem("مقصد نباید پورت پنل یا خود تونل باشد.")
        c.update(authority(), Token=secrets.token_hex(32), Expires=int(time.time())+900, Target=target)
    else:
        pair = decode(data.get("code", "").strip() if isinstance(data.get("code"), str) else "")
        if mode != pair["Mode"]:
            raise Problem("نوع انتقال با خروجی یکسان نیست.")
        c.update({k: pair[k] for k in ("Token", "Expires", "Root")}, Key=secrets.token_hex(32))
        c["Target"] = number(pair["Listen"], 1024, 65535, "خروجی")
    try:
        if role == "entry":
            c["Paths"] = paths(manager, data, c["Target"], rollback)
            if any(p["Port"] == listen for p in c["Paths"]):
                raise Problem("پورت برنامه و فوروارد باید متفاوت باشند.")
        if manager.demo:
            manager.resume_demo[name] = snapshot(c, limits)
        else:
            directory.mkdir()
            made = True
            directory.chmod(0o711)
            store(directory / "config.json", c)
            store(directory / "policy.json", limits, 0o644)
            systemctl("enable", "--now", unit)
    except Exception:
        if made:
            systemctl("disable", "--now", unit, required=False)
            for path in ("config.json", "policy.json"):
                (directory / path).unlink(missing_ok=True)
            directory.rmdir()
        failed = []
        for tunnel, earlier in reversed(rollback):
            try:
                manager.replace_config(tunnel, earlier)
            except Exception:
                failed.append(tunnel)
        if failed:
            raise Problem("بازگردانی فوروارد نیاز به بررسی دارد " + "، ".join(failed))
        raise
    return {"code": invite(c) if role == "exit" else ""}


def operate(manager, data=None):
    with LOCK:
        if manager.demo and not hasattr(manager, "resume_demo"):
            manager.resume_demo = {}
        if data is None:
            return inventory(manager)
        name = data.get("name")
        if not isinstance(name, str) or not re.fullmatch(NAME, name):
            raise Problem("نام با حرف کوچک انگلیسی آغاز شود و فقط حروف کوچک، عدد یا خط تیره داشته باشد.")
        if not manager.demo and not release_ready(BINARY_STATE):
            raise Problem("ابتدا موتور Resume را نصب کنید.")
        directory = ROOT / name
        action = data.get("action")
        unit = f"pqresume@{name}.service"
        exists = name in manager.resume_demo if manager.demo else directory.exists()
        if action == "create":
            if exists:
                raise Problem("این نام قبلاً ثبت شده است.")
            return create(manager, data, name, policy(data))
        if not exists:
            raise Problem("نمونه پیدا نشد.")
        if action == "policy":
            limits = policy(data)
            if manager.demo:
                manager.resume_demo[name]["policy"] = limits
            else:
                store(directory / "policy.json", limits, 0o644)
        elif action in ("start", "stop"):
            if not manager.demo:
                systemctl("enable" if action == "start" else "disable", "--now", unit)
        elif action == "invite" and not manager.demo:
            config = load(directory / "config.json")
            state = Path("/var/lib") / ("pqresume-" + name)
            if config["Role"] != "exit" or (state / "bound").exists():
                raise Problem("این خروجی قبلاً جفت شده است.")
            if config["Expires"] <= time.time():
                # Stop the unpaired listener first. Check again after the last handshake.
                systemctl("stop", unit)
                try:
                    if (state / "bound").exists():
                        raise Problem("این خروجی اکنون جفت شده است.")
                    config.update(Token=secrets.token_hex(32), Expires=int(time.time()) + 900)
                    store(directory / "config.json", config)
                finally:
                    systemctl("start", unit)
            return {"code": invite(config)}
        elif action == "upgrade":
            c = manager.resume_demo[name] if manager.demo else load(directory / "config.json")
            if c["Role"] != "entry" or c["Mode"] != "tcp":
                raise Problem("تحویل زنده فقط برای ورودی TCP است.")
            if not manager.demo:
                systemctl("kill", "--kill-who=main", "--signal=USR2", unit)
        else:
            raise Problem("عملیات نامعتبر است.")
        return {}


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--activate-entries"]:
        activate_entries()
