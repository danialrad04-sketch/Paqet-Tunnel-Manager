"""One private peer per panel. Only bounded KCP trials cross the trust boundary."""

import http.client
import json
import logging
import re
import secrets
import threading
import time

import yaml
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from panel_common import Problem, atomic, number
from tunnel_config import MODES, validate_kcp
from tunnel_state import revision

ROUTE = "/private/paired-v1"
LIMIT = 16384
LEASE = 600


def seal(secret, data, direction):
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(bytes.fromhex(secret))
    return {
        "packet": (
            nonce + cipher.encrypt(nonce, json.dumps(data).encode(), direction)
        ).hex()
    }


def unseal(secret, body, direction):
    try:
        raw = bytes.fromhex(body["packet"])
        if not 28 <= len(raw) <= LIMIT:
            raise ValueError
        data = json.loads(
            AESGCM(bytes.fromhex(secret)).decrypt(raw[:12], raw[12:], direction)
        )
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (ValueError, TypeError, KeyError, InvalidTag, RecursionError):
        raise Problem("پیام همتا قابل تأیید نیست.") from None


def transport(port, envelope):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=6)
    try:
        conn.request(
            "POST",
            ROUTE,
            json.dumps(envelope),
            {"Host": "127.0.0.1", "Content-Type": "application/json"},
        )
        # Only service mutations can take as long as a systemd restart.
        if conn.sock is not None and envelope.get("restart"):
            conn.sock.settimeout(140)
        response = conn.getresponse()
        if response.status != 200:
            raise Problem("پنل مقابل پیام را نپذیرفت. مجوز و مسیر خصوصی را بررسی کنید.")
        body = response.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError
        return json.loads(body)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        raise Problem("پاسخ همتا دریافت نشد. وضعیت هر دو پنل را تازه کنید.") from None
    finally:
        conn.close()


def profile(data):
    mode = data.get("mode")
    if mode not in MODES:
        raise Problem("فقط حالت‌های آمادهٔ KCP پشتیبانی می‌شوند.")
    return {"mode": mode, "mtu": number(data.get("mtu"), 576, 1450, "MTU")}


class Paired:
    def __init__(self, path, manager, writes, send=transport):
        self.path, self.manager, self.writes, self.send = path, manager, writes, send
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=self.monitor, name="pair-rollback", daemon=True
        )
        self.invite = None
        self.state = {}
        self.error = False
        if path and path.exists():
            try:
                state = json.loads(path.read_text())
                if (
                    not isinstance(state, dict)
                    or state
                    and (
                        state.get("side") not in ("server", "client")
                        or not re.fullmatch("[a-f0-9]{64}", state["secret"])
                        or type(state["seq"]) is not int
                    )
                ):
                    raise ValueError
                self.state = state
            except (OSError, KeyError, TypeError, ValueError):
                self.error = True
                logging.error("Unreadable paired panel state")

    def save(self, state):
        if self.error:
            raise Problem(
                "فایل وضعیت همتا قابل خواندن نیست. نسخهٔ پشتیبان را بررسی کنید."
            )
        if self.path:
            atomic(self.path, json.dumps(state), 0o600)
        self.state = state

    def update(self, **values):
        self.save({**self.state, **values})

    def snapshot(self, name, role):
        row = next(
            (
                r
                for r in self.manager.inventory()
                if r["name"] == name and r["tunable"] and r["role"] == role
            ),
            None,
        )
        if not row:
            raise Problem("تونل مستقل با نقش انتخاب‌شده یافت نشد.")
        view = self.manager.tuning(name)
        if view["role"] != role:
            raise Problem("نقش تونل تغییر کرده است.")
        return dict(
            name=name,
            role=role,
            status=row["state"],
            rev=view["revision"],
            mode=view["mode"],
            mtu=view["mtu"],
            block=view["block"],
            port=view["endpoint"].split(":")[-1],
            data=view["advanced"].get("dshard", 0),
            parity=view["advanced"].get("pshard", 0),
        )

    def local(self):
        return self.snapshot(self.state["name"], self.state["side"])

    def view(self):
        s = self.state
        trial = s.get("trial") or {}
        return dict(
            side=s.get("side"),
            name=s.get("name"),
            write=s.get("write", False),
            pending=bool(trial),
            tx=trial.get("tx"),
            until=trial.get("until"),
            problem=s.get("problem"),
            decision=s.get("decision"),
            last=s.get("last"),
            history=s.get("history", [])[-8:],
            invite_until=self.invite and self.invite["until"],
            error=self.error,
        )

    def call(self, op, **params):
        self.update(seq=self.state["seq"] + 1)
        return self.exchange(self.state, op, params)

    def exchange(self, channel, op, params):
        request = dict(
            op=op,
            params=params,
            seq=channel["seq"],
            id=secrets.token_hex(16),
            demo=self.manager.demo,
            at=int(time.time()),
        )
        key = channel["secret"]
        packet = seal(key, request, b"pair-request-v1")
        if op in ("trial", "undo"):
            packet["restart"] = True
        packet = self.send(channel["port"], packet)
        reply = unseal(key, packet, b"pair-reply-v1")
        if reply.get("id") != request["id"]:
            raise Problem("پاسخ همتا متعلق به این درخواست نیست.")
        if "error" in reply:
            raise Problem(reply["error"])
        return reply["result"]

    def receive(self, packet):
        # Called with the panel mutation lock held. Invitations vanish on restart.
        s = self.state
        pending = not s and self.invite and self.invite["until"] > time.time()
        if not pending and s.get("side") != "server":
            raise Problem("مجوز اتصال وجود ندارد.")
        key = self.invite["secret"] if pending else s["secret"]
        req = unseal(key, packet, b"pair-request-v1")
        if (
            req.get("demo") is not self.manager.demo
            or type(req.get("at")) is not int
            or abs(time.time() - req["at"]) > 90
            or type(req.get("seq")) is not int
            or req["seq"] <= s.get("seq", 0)
            or not isinstance(req.get("params"), dict)
            or not isinstance(req.get("id"), str)
            or not re.fullmatch("[a-f0-9]{32}", req["id"])
        ):
            raise Problem("درخواست تکراری یا منقضی است.")
        reply = {"id": req["id"]}
        if pending:
            if req.get("op") != "join":
                raise Problem("دعوت معتبر نیست.")
            secret = secrets.token_hex(32)
            grant = self.invite
            self.snapshot(grant["name"], "server")
            self.save(
                dict(
                    side="server",
                    name=grant["name"],
                    write=grant["write"],
                    secret=secret,
                    seq=0,
                )
            )
            self.invite = None
            reply["result"] = dict(secret=secret, write=grant["write"])
        else:
            self.update(seq=req["seq"])
            try:
                reply["result"] = self.remote(req.get("op"), req["params"])
            except Problem:
                # systemd errors can contain private journal text.
                reply["error"] = (
                    "پنل سرور عملیات را رد کرد. نسخهٔ فایل، دسترسی و وضعیت آزمایش را بررسی کنید."
                )
        return seal(key, reply, b"pair-reply-v1")

    def remote(self, op, data):
        if op == "read":
            return dict(row=self.local(), view=self.view())
        if not self.state["write"]:
            raise Problem("دسترسی فقط خواندنی است.")
        tx = data.get("tx")
        if not isinstance(tx, str) or not re.fullmatch("[a-f0-9]{32}", tx):
            raise Problem("شناسهٔ نامعتبر")
        if op == "trial":
            if self.state.get("trial"):
                raise Problem("آزمایش در جریان است.")
            try:
                self.stage(tx, data.get("rev"), profile(data))
            except Exception:
                if self.state.get("trial"):
                    self.undo(tx)
                raise
        elif op == "commit":
            self.finish(tx)
        elif op == "undo":
            self.undo(tx)
        else:
            raise Problem("فرمان نامعتبر")
        return self.view()

    def check(self, rev):
        row = self.local()
        if row["status"] != "active" or row["rev"] != rev:
            raise Problem(
                "تونل فعال نیست یا فایل عوض شده است. وضعیت را دوباره بخوانید."
            )
        return row

    def stage(self, tx, rev, values):
        if self.state.get("trial") or not self.state["write"]:
            raise Problem("آزمایش دیگری باز است یا اجازهٔ تغییر ندارید.")
        self.check(rev)
        name = self.state["name"]
        current = self.manager.full_config(name)
        if current["revision"] != rev:
            raise Problem("نسخهٔ فایل تغییر کرده است.")
        config = self.manager.parse_configuration(current["yaml"])
        kcp = config["transport"]["kcp"]
        changed = any(kcp.get(k) != v for k, v in values.items())
        kcp.update(values)
        validate_kcp(config["transport"])
        text = yaml.safe_dump(config, sort_keys=False) if changed else current["yaml"]
        # Write-ahead snapshot, independent of the ordinary one-step undo button.
        trial = dict(
            tx=tx,
            until=int(time.time()) + LEASE,
            start=int(time.time()),
            mode=values["mode"],
            mtu=values["mtu"],
            before=current["yaml"],
            after=revision(text),
        )
        self.update(trial=trial, decision=None, problem=None)
        if changed:
            self.manager.replace_config(name, {"revision": rev, "yaml": text})
        self.check(trial["after"])

    def require_trial(self, tx):
        trial = self.state.get("trial")
        if not trial or trial["tx"] != tx:
            raise Problem("آزمایش یکسان روی دو سمت پیدا نشد.")
        return trial

    def close(self, tx, outcome):
        trial = self.require_trial(tx)
        event = dict(
            start=trial.get("start", trial["until"] - LEASE),
            at=int(time.time()),
            outcome=outcome,
            mode=trial.get("mode"),
            mtu=trial.get("mtu"),
        )
        self.update(
            history=(self.state.get("history", []) + [event])[-32:],
            trial=None,
            decision=None,
            problem=None,
            last={"tx": tx, "outcome": outcome, "at": int(time.time())},
        )

    def finish(self, tx):
        if self.completed(tx, "saved"):
            return
        trial = self.require_trial(tx)
        if time.time() >= trial["until"] and not self.state.get("decision"):
            raise Problem("زمان آزمایش تمام شده است.")
        self.check(trial["after"])
        self.close(tx, "saved")

    def completed(self, tx, outcome):
        last = self.state.get("last", {})
        return (
            not self.state.get("trial")
            and last.get("tx") == tx
            and last.get("outcome") == outcome
        )

    def undo(self, tx):
        if self.completed(tx, "restored"):
            return
        trial = self.require_trial(tx)
        current = self.manager.full_config(self.state["name"])
        if current["revision"] != revision(trial["before"]):
            if current["revision"] != trial["after"]:
                self.update(problem="conflict")
                raise Problem(
                    "فایل بیرون از آزمایش تغییر کرده است. بازگشت خودکار متوقف شد."
                )
            self.manager.replace_config(
                self.state["name"], dict(revision=trial["after"], yaml=trial["before"])
            )
        self.close(tx, "restored")

    def reconcile(self):
        trial = self.state.get("trial")
        if not trial or self.state.get("problem"):
            return
        tx = trial["tx"]
        if self.state.get("decision") == "confirm":
            peer = self.call("read")["view"]
            last = peer.get("last") or {}
            if last.get("tx") == tx and last["outcome"] == "saved":
                self.finish(tx)
                return
            if peer["pending"] and peer["tx"] == tx:
                self.check(trial["after"])
                self.call("commit", tx=tx)
                self.finish(tx)
                return
            if last.get("tx") != tx:
                raise Problem("نتیجهٔ ثبت در سمت مقابل نامشخص است.")
            self.undo(tx)
        elif time.time() >= trial["until"]:
            self.undo(tx)

    def monitor(self):
        while not self.stop.wait(10):
            if not self.state.get("trial") or not self.writes.acquire(blocking=False):
                continue
            try:
                self.reconcile()
            except Exception:
                logging.warning("Paired change needs reconciliation")
            finally:
                self.writes.release()

    def command(self, data):
        op = data.get("action")
        if op in ("commit", "undo", "release"):
            self.require_trial(data.get("tx"))
        if (
            op == "release"
            and self.state.get("trial")
            and (self.state.get("problem") or self.state.get("decision"))
        ):
            self.close(self.state["trial"]["tx"], "manual")
            return self.view()
        if op == "revoke":
            if self.state.get("trial"):
                raise Problem("ابتدا تکلیف آزمایش باز را مشخص کنید.")
            self.save({})
            self.invite = None
            return self.view()
        if op in ("invite", "join"):
            if self.state:
                raise Problem("ابتدا مجوز قبلی را لغو کنید.")
            name = data.get("name")
            if op == "invite":
                self.snapshot(name, "server")
                code = secrets.token_hex(32)
                self.invite = dict(
                    secret=code,
                    name=name,
                    write=data.get("write") is True,
                    until=int(time.time()) + 300,
                )
                return {**self.view(), "code": code}
            self.snapshot(name, "client")
            code = data.get("code")
            if not isinstance(code, str) or not re.fullmatch("[0-9a-f]{64}", code):
                raise Problem("کد دعوت معتبر نیست.")
            channel = dict(
                name=name,
                secret=code,
                port=number(data.get("port"), 1, 65535, "پورت محلی"),
                seq=1,
            )
            grant = self.exchange(channel, "join", {})
            self.save(
                {
                    **channel,
                    "side": "client",
                    "secret": grant["secret"],
                    "write": grant["write"] is True,
                }
            )
            self.invite = None
            return self.view()
        if not self.state:
            raise Problem("ابتدا دو پنل را متصل کنید.")
        trial = self.state.get("trial")
        if op == "undo" and trial:
            if self.state.get("decision"):
                raise Problem("در حال پیگیری ثبت نهایی. وضعیت را تازه کنید.")
            try:
                if self.state["side"] == "client":
                    self.call("undo", tx=trial["tx"])
            finally:
                self.undo(trial["tx"])
            return self.view()
        if self.state["side"] != "client":
            raise Problem("این فرمان مخصوص پنل کلاینت است.")
        if op == "read":
            peer = self.call("read")
            return {
                **self.view(),
                "local": self.local(),
                "remote": peer["row"],
                "peer": peer["view"],
            }
        if not self.state["write"]:
            raise Problem("مجوز تغییر ندارید.")
        if op == "trial" and not trial:
            values = profile(data)
            self.check(data.get("local"))
            if (
                not self.manager.demo
                and self.manager.probe_core(self.state["name"])["missed"] == 5
            ):
                raise Problem("قبل از آزمایش باید سمت مقابل به آزمون هسته پاسخ بدهد.")
            tx = secrets.token_hex(16)
            peer = self.call("read")
            if peer["row"]["rev"] != data.get("remote") or peer["view"]["pending"]:
                raise Problem("وضعیت همتا تغییر کرده است. دوباره بخوانید.")
            self.call("trial", tx=tx, rev=data.get("remote"), **values)
            try:
                self.stage(tx, data["local"], values)
                if (
                    not self.manager.demo
                    and self.manager.probe_core(self.state["name"])["missed"] == 5
                ):
                    raise Problem("پس از تغییر هیچ پاسخی نرسید. بازگشت شروع شد.")
            except Exception:
                try:
                    if self.state.get("trial"):
                        self.undo(tx)
                finally:
                    self.call("undo", tx=tx)
                raise
            return self.view()
        if op == "commit" and trial:
            self.check(trial["after"])
            if (
                not self.manager.demo
                and self.manager.probe_core(self.state["name"])["missed"] > 1
            ):
                raise Problem("برای ثبت نهایی دست‌کم چهار پاسخ از پنج درخواست لازم است.")
            if trial["until"] <= time.time() + 30:
                raise Problem("زمان کافی برای ثبت نیست. آزمایش را تکرار کنید.")
            remote = self.call("read")["view"]
            if remote["tx"] != trial["tx"] or remote["until"] <= time.time() + 30:
                raise Problem("مهلت آزمایش همتا تمام شده یا آزمایش لغو شده است.")
            self.update(decision="confirm")
            self.call("commit", tx=trial["tx"])
            self.finish(trial["tx"])
            return self.view()
        raise Problem("عملیات جفت‌سازی معتبر نیست.")
