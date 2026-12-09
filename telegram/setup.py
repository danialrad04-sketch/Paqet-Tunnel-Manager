"""Interactive provisioning, always on the operator's terminal."""

import argparse
import base64
import getpass
import json
import os
import re
import secrets
import tempfile
from pathlib import Path


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
        os.fsync(f.fileno())
    os.replace(f.name, path)


def secret(prompt):
    key = getpass.getpass(prompt).strip()
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise SystemExit("Expected a 64-character hexadecimal node key.")
    return key


LEGACY = Path("/etc/telegram-paqet-bot/config.conf")
NODE = Path("/etc/paqet-panel/telegram-node.json")
CENTRAL = Path("/etc/paqet-telegram/config.json")
BOT_TOKEN = r"[0-9]+:[A-Za-z0-9_-]{20,}"


def legacy_credentials(path):
    if not path.is_file() or path.stat().st_mode & 0o077:
        return None, None
    content = path.read_text()
    token = re.findall(r'(?m)^BOT_TOKEN="(' + BOT_TOKEN + r')"\s*$', content)
    chat = re.findall(r'(?m)^CHAT_ID="([1-9][0-9]{0,18})"\s*$', content)
    return (token[0] if len(token) == 1 else None, chat[0] if len(chat) == 1 else None)


def select_token(old):
    if not old:
        return getpass.getpass("BotFather token: ").strip()
    print(
        "Existing Paqet monitor detected. Use a fresh BotFather token for the same bot if available."
    )
    token = getpass.getpass(
        "New token for the same bot (leave blank to choose reuse): "
    ).strip()
    if not token:
        if input("Reuse the saved token for this bot? [y/N]: ").lower() != "y":
            raise SystemExit("Bot migration cancelled.")
        token = old
    if token.partition(":")[0] != old.partition(":")[0]:
        raise SystemExit("The token belongs to a different bot.")
    return token


def pairing_data(code):
    try:
        if not code or len(code) > 1024:
            raise ValueError()
        data = json.loads(base64.b64decode(code, altchars=b"-_", validate=True))
        result = {"key": data["key"]}
        for field in ("key", "admin_key"):
            if field in data:
                if not re.fullmatch(r"[a-f0-9]{64}", data[field]):
                    raise ValueError()
                result[field] = data[field]
        return result
    except (ValueError, KeyError, TypeError):
        raise SystemExit("Invalid Iran node pairing code.") from None


def owner_id(default=None):
    value = (
        input(f"Owner numeric Telegram user ID [{default or 'required'}]: ").strip()
        or default
    )
    if not value or not re.fullmatch(r"[1-9][0-9]{0,18}", value) or int(value) >= 2**63:
        raise SystemExit("Use the numeric ID of a private Telegram account.")
    return int(value)


def set_owner():
    from worker import config_from

    settings = config_from(CENTRAL)
    settings["owner"] = owner_id(str(settings["owner"]))
    save(CENTRAL, settings)
    print("Owner saved. Restart the Telegram controller to apply this change.")


def setup_node(scope=None):
    path = NODE
    if path.exists():
        raise SystemExit(f"Already configured. Edit {path} to change the node.")
    mode = scope or (
        input(
            "Node scope (sales for primary DNS ingress, monitor elsewhere) [monitor]: "
        ).strip()
        or "monitor"
    )
    if mode not in ("sales", "monitor"):
        raise SystemExit("Invalid scope")
    data = {"scope": mode, "port": 8766, "key": secrets.token_hex(32)}
    if (
        input(
            "Allow full owner panel via authenticated Telegram Mini App? [y/N]: "
        ).lower()
        == "y"
    ):
        data["admin_key"] = secrets.token_hex(32)
    save(path, data)
    print(f"Saved {path}. Transfer its keys privately to the controller.")


def setup_central(migrate=False):
    from worker import Telegram, config_from

    path = CENTRAL
    if path.exists():
        raise SystemExit(f"Already configured. Edit {path} to change settings.")
    legacy_token, legacy_owner = legacy_credentials(LEGACY) if migrate else (None, None)
    token = select_token(legacy_token)
    Telegram(token)
    test = (
        not legacy_token
        and input("Use Telegram test environment? [y/N]: ").lower() == "y"
    )
    owner = owner_id(legacy_owner)
    nodes = {}
    mini_url = (
        input("Dedicated HTTPS Mini App origin (blank to skip): ").strip().rstrip("/")
    )
    if migrate:
        outside = json.loads(NODE.read_text())
        nodes["outside"] = {
            field: outside[field]
            for field in ("port", "key", "admin_key")
            if field in outside
        }
        nodes["iran"] = {
            **pairing_data(getpass.getpass("Iran node pairing code: ").strip()),
            "port": int(input("Iran forwarded loopback port [18766]: ") or 18766),
        }
    else:
        for name, port in (("outside", 8766), ("iran", 18766)):
            nodes[name] = {
                "port": int(
                    input(f"{name} forwarded loopback port [{port}]: ") or port
                ),
                "key": secret(f"{name} node key: "),
            }
            if (
                mini_url
                and input(f"Enable owner panel on {name}? [y/N]: ").lower() == "y"
            ):
                nodes[name]["admin_key"] = secret(f"{name} separate owner panel key: ")
    ingress = input("Primary DNS sales ingress [iran]: ").strip() or "iran"
    support = input("Support contact or payment support instructions: ").strip()
    terms = input("Service terms or HTTPS terms URL: ").strip()
    if not support or not terms or ingress not in nodes or owner <= 0:
        raise SystemExit("Owner, ingress, support and terms are required.")
    if mini_url and not any(v.get("admin_key") for v in nodes.values()):
        raise SystemExit("At least one owner panel key is required for the Mini App.")
    settings = {
        "owner": owner,
        "token": token,
        "telegram_test": test,
        "nodes": nodes,
        "ingress": ingress,
        "sales": False,
        "database": "dbname=paqet_telegram",
        "mini_url": mini_url,
        "support": support,
        "terms": terms,
    }
    api = Telegram(token, test)
    identity = api("getMe")
    if api("getWebhookInfo").get("url"):
        raise SystemExit(
            "This bot has an active webhook. Keep the existing instance until it is handed over."
        )
    print("Telegram bot verified: @" + identity["username"])
    save(path, settings)
    try:
        config_from(path)
    except (OSError, ValueError, KeyError, TypeError):
        path.unlink()
        raise
    print(f"Saved {path}. Sales start closed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "role",
        choices=("node", "controller", "migrate-controller", "owner", "pairing-code"),
    )
    parser.add_argument("--scope", choices=("sales", "monitor"))
    opts = parser.parse_args()
    if opts.role == "node":
        setup_node(opts.scope)
    elif opts.role == "owner":
        set_owner()
    elif opts.role == "pairing-code":
        settings = json.loads(NODE.read_text())
        keys = {k: settings[k] for k in ("key", "admin_key") if k in settings}
        print(base64.urlsafe_b64encode(json.dumps(keys).encode()).decode())
    else:
        setup_central(opts.role == "migrate-controller")
