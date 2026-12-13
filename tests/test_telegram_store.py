"""Private node protocol, Mini App identity and PostgreSQL commerce integration."""

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "web"), str(ROOT / "telegram")]
import mini
from gaming_dns import GamingDNS
from panel import Manager
from panel_http import Panel, PanelServer, Sessions
from telegram_node import start_node

try:
    import store
    import worker
except ModuleNotFoundError as e:
    if e.name != "psycopg":
        raise
    store = worker = None


def signed(uid, token, age=0, nonce="sample"):
    values = {
        "user": json.dumps({"id": uid}),
        "auth_date": str(int(time.time()) - age),
        "query_id": nonce,
    }
    check = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    key = hmac.digest(b"WebAppData", token.encode(), "sha256")
    return urlencode(
        dict(values, hash=hmac.new(key, check.encode(), hashlib.sha256).hexdigest())
    )


def http(port, method, path, body=None, headers=None):
    con = HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        con.request(
            method,
            path,
            None if body is None else json.dumps(body).encode(),
            {"Content-Type": "application/json", **(headers or {})},
        )
        response = con.getresponse()
        return response.status, response.headers, response.read()
    finally:
        con.close()


class NodeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        loop = asyncio.new_event_loop()
        thread = threading.Thread(target=loop.run_forever)
        thread.start()
        self.addCleanup(
            lambda: (loop.call_soon_threadsafe(loop.stop), thread.join(), loop.close())
        )
        self.dns = GamingDNS(self.directory, loop, demo=True)
        self.dns.state["settings"].update(
            enabled=True, bind="127.0.0.1", activation_domain="dns.example.org"
        )
        self.addCleanup(lambda: self.dns.call("stop"))
        self.panel = PanelServer(("127.0.0.1", 0), Panel)
        self.panel.public_http = False
        self.panel.manager = Manager(demo=True)
        self.panel.manager.demo = False
        self.panel.sessions = Sessions("local admin token")
        self.panel.gaming_dns = self.dns
        self.panel.relay = SimpleNamespace(quic=False)
        panel_thread = threading.Thread(target=self.panel.serve_forever)
        panel_thread.start()
        self.addCleanup(
            lambda: (
                self.panel.shutdown(),
                panel_thread.join(),
                self.panel.server_close(),
            )
        )
        self.key = secrets.token_hex(32)
        self.admin = secrets.token_hex(32)
        self.node = self.start_adapter("sales")

    def start_adapter(self, scope):
        config = self.directory / "node.json"
        config.write_text(
            json.dumps(
                {"key": self.key, "admin_key": self.admin, "scope": scope, "port": 0}
            )
        )
        config.chmod(0o600)
        server = start_node(self.panel, config)
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        return server

    def rpc(self, operation, server=None, **data):
        status, _, body = http(
            (server or self.node).server_port,
            "POST",
            "/node",
            {"operation": operation, **data},
            {"Authorization": "Bearer " + self.key},
        )
        return status, json.loads(body) if status == 200 else None

    def test_node_exposes_only_confirmed_path_alert(self):
        self.panel.manager.inventory = lambda: [{"name": "edge", "state": "active"}]
        self.panel.watch = SimpleNamespace(
            view=lambda: {"edge": {"alert": "down", "history": ["private"]}}
        )
        status, data = self.rpc("health")
        self.assertEqual(status, 200)
        self.assertEqual(
            data["tunnels"], [{"name": "edge", "state": "active", "path": "down"}]
        )

    def test_scoped_delivery_retry_live_usage_and_revoke(self):
        order = secrets.token_hex(16)
        data = {"order": order, "days": 30, "quota_bytes": 100}
        self.assertEqual(http(self.node.server_port, "POST", "/node", {})[0], 403)
        self.assertEqual(
            self.rpc("issue", self.start_adapter("monitor"), **data)[0], 400
        )
        key = self.rpc("issue", **data)[1]["id"]
        expires = self.dns.state["customers"][key]["expires"]
        self.assertTrue(self.dns.consume_usage(key, "dns", 31))
        self.assertEqual(self.rpc("issue", **data)[1]["id"], key)
        self.assertEqual(expires, self.dns.state["customers"][key]["expires"])
        status = self.rpc("subscription", order=order)[1]
        self.assertEqual(status["usage"]["remaining_bytes"], 69)
        self.assertTrue(status["url"].startswith("https://dns.example.org:"))
        self.assertEqual(self.rpc("suspend", order=order)[0], 200)
        self.assertEqual(self.rpc("suspend", order=order)[0], 200)
        self.assertNotIn("url", self.rpc("subscription", order=order)[1])
        self.assertFalse(self.dns.consume_usage(key, "dns", 1))

    def test_mini_owner_proxy_existing_panel_sessions_replay_and_csrf(self):
        token = "1234:" + "z" * 32
        config = {
            "token": token,
            "owner": 42,
            "mini_url": "https://panel.example.org",
            "mini_port": 0,
            "nodes": {
                "iran": {
                    "port": self.node.server_port,
                    "admin_key": self.admin,
                    "key": self.key,
                }
            },
        }
        gateway = mini.start(config)
        self.addCleanup(lambda: (gateway.shutdown(), gateway.server_close()))
        port = gateway.server_port
        headers = {"Host": "panel.example.org", "Origin": config["mini_url"]}

        def login(raw):
            return http(
                port,
                "POST",
                "/telegram/session",
                {"node": "iran", "data": raw},
                headers,
            )

        self.assertEqual(login(signed(9, token))[0], 403)
        self.assertEqual(login(signed(42, token, 400))[0], 403)
        self.assertEqual(login(signed(42, "wrong"))[0], 403)
        data = signed(42, token)
        status, response, _ = login(data)
        self.assertEqual(status, 200)
        self.assertEqual(login(data)[0], 403)
        headers["Cookie"] = response["Set-Cookie"].split(";")[0]
        self.assertEqual(
            http(port, "GET", "/api/session", headers=headers)[2].count(
                b'"authenticated": true'
            ),
            1,
        )
        self.assertIn(
            b"<!doctype html", http(port, "GET", "/", headers=headers)[2].lower()
        )
        self.assertEqual(
            http(
                port,
                "POST",
                "/api/logout",
                {},
                dict(headers, Origin="https://elsewhere.test"),
            )[0],
            403,
        )
        self.assertEqual(http(port, "POST", "/api/logout", {}, headers)[0], 200)
        self.assertEqual(http(port, "GET", "/api/session", headers=headers)[0], 403)
        self.assertEqual(
            http(
                self.node.server_port,
                "GET",
                "/bridge/api/session",
                headers={"Authorization": "Bearer " + self.key},
            )[0],
            403,
        )


@unittest.skipUnless(
    store and os.environ.get("PAQET_TEST_DATABASE"),
    "requires a disposable PostgreSQL database and psycopg",
)
class CommerceTest(unittest.TestCase):
    def setUp(self):
        self.dsn = os.environ["PAQET_TEST_DATABASE"]
        self.db = store.connect(self.dsn)
        schema = "test_" + secrets.token_hex(8)
        self.db.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(
            lambda: (self.db.execute(f"DROP SCHEMA {schema} CASCADE"), self.db.close())
        )
        self.schema = schema
        self.db.execute(f"SET search_path TO {schema}")
        store.initialize(self.db)
        self.config = {
            "sales": True,
            "support": "@help",
            "terms": "terms",
            "ingress": "iran",
            "owner": 1,
            "nodes": {"iran": {}},
        }
        self.calls = []
        self.api = lambda method, **body: self.calls.append((method, body))
        self.bot = worker.Bot(self.config, self.api, self.db)
        for uid in (1, 2, 3, 4):
            store.account(self.db, uid)
        store.set_plan(self.db, "pro", 30, 10, 90, 60)
        worker.sample_nodes(
            self.db, self.config, lambda *_: {"tunnels": [], "slots": 5}
        )

    def test_stars_mismatch_replay_offline_delivery_and_refund(self):
        order = store.quote(self.db, "req", 2, "pro", "iran", "XTR")
        query = {
            "invoice_payload": order["id"],
            "currency": "XTR",
            "total_amount": 90,
            "id": "check",
        }
        with self.assertRaises(store.Rejected):
            store.checkout(self.db, 3, query)
        store.checkout(self.db, 2, query)
        store.checkout(self.db, 2, query)
        payload = dict(query, telegram_payment_charge_id="wrong", total_amount=89)
        store.paid(self.db, 2, payload, 1)
        self.assertEqual(
            self.db.execute("SELECT state FROM orders").fetchone()["state"], "checkout"
        )
        payload.update(total_amount=90, telegram_payment_charge_id="right")
        store.paid(self.db, 2, payload, 1)
        store.paid(self.db, 2, payload, 1)

        def offline(*args, **kwargs):
            raise OSError()

        worker.maintain(self.db, self.config, self.api, offline)
        row = self.db.execute("SELECT * FROM orders").fetchone()
        self.assertEqual((row["state"], row["attempts"]), ("paid", 1))
        self.db.execute("UPDATE orders SET retry=now()")
        issued = []
        rpc = lambda cfg, name, op, **kw: issued.append((op, kw))
        worker.maintain(self.db, self.config, self.api, rpc)
        worker.maintain(self.db, self.config, self.api, rpc)
        self.assertEqual(len(issued), 1)
        store.refund(self.db, order["id"])
        worker.maintain(self.db, self.config, self.api, rpc)
        worker.maintain(self.db, self.config, self.api, rpc)
        self.assertEqual([x[0] for x in issued], ["issue", "suspend"])
        self.assertEqual(
            self.db.execute("SELECT state FROM orders").fetchone()["state"], "refunded"
        )

    def test_concurrent_credit_wholesale_claim_and_owner_boundaries(self):
        self.db.execute("UPDATE accounts SET reseller=true WHERE uid=2")
        store.grant(self.db, "grant", 1, 2, "pro", 1, "pilot")
        store.grant(self.db, "grant", 1, 2, "pro", 1, "pilot")

        def purchase(source):
            with store.connect(self.dsn) as conn:
                conn.execute(f"SET search_path TO {self.schema}")
                try:
                    return store.quote(conn, source, 2, "pro", "iran", "unit")["id"]
                except store.Rejected:
                    return None

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(purchase, ["a", "b"])), 1)
        quote = store.quote(self.db, "wholesale", 2, "pro", "iran", "XTR")
        self.assertEqual(quote["price"], 60)
        self.db.execute("UPDATE orders SET state='active' WHERE channel='unit'")
        claim = self.db.execute(
            "SELECT claim FROM orders WHERE channel='unit'"
        ).fetchone()["claim"]
        self.assertEqual(store.claim(self.db, 3, claim), store.claim(self.db, 3, claim))
        with self.assertRaises(store.Rejected):
            store.claim(self.db, 4, claim)
        with self.assertRaises(store.Rejected):
            self.bot.detail(4, quote["id"])
        with self.assertRaises(store.Rejected):
            self.bot.action(2, "admin", "event")
        self.bot.update(
            {
                "update_id": 4,
                "message": {
                    "from": {"id": 1},
                    "chat": {"id": -5, "type": "group"},
                    "text": "/plan hacked 1 1 1 1",
                },
            }
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) AS n FROM plans").fetchone()["n"], 1
        )

    def test_prepaid_frozen_quote_account_activation_when_shop_closed(self):
        offer = store.quote(self.db, "book", 2, "pro", "iran", "XTR", prepaid=True)
        q = {
            "id": "q",
            "total_amount": 90,
            "currency": "XTR",
            "invoice_payload": offer["id"],
        }
        store.checkout(self.db, 2, q)
        store.paid(self.db, 2, dict(q, telegram_payment_charge_id="c"), 1)
        self.bot.action(2, "account", "account-view")
        self.assertIn("1 واحد", self.calls[-1][1]["text"])
        self.db.execute("UPDATE plans SET available=false WHERE code='pro'")
        self.config["sales"] = False
        self.bot.action(2, "unit:pro", "activate")
        self.bot.action(2, "unit:pro", "activate")
        row = self.db.execute("SELECT id,state,price FROM orders").fetchone()
        self.assertEqual(
            (row["id"], row["state"], row["price"]), (offer["id"], "paid", 90)
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) AS n FROM redemptions").fetchone()["n"], 1
        )
        with self.assertRaises(store.Rejected):
            self.bot.action(2, "buy:pro", "second")

    def test_ticket_and_owner_customer_views_are_scoped(self):
        self.bot.action(2, "newticket", "u1")
        self.bot.message(2, "پیگیری خرید", "u2")
        number = self.db.execute("SELECT id FROM tickets").fetchone()["id"]
        with self.assertRaises(store.Rejected):
            self.bot.action(3, f"ticket:{number}", "u3")
        with self.assertRaises(store.Rejected):
            self.bot.action(3, "customers", "u4")
        self.bot.action(1, f"reply:{number}", "u5")
        self.bot.message(1, "در حال بررسی", "u6")
        self.bot.action(2, f"ticket:{number}", "u7")
        self.assertIn("در حال بررسی", self.calls[-1][1]["text"])
        self.bot.action(2, f"close:{number}", "u8")
        with self.assertRaises(store.Rejected):
            self.bot.action(1, f"reply:{number}", "u9")

    def test_chat_invoice_to_real_dns_and_live_balance(self):
        fixture = NodeTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.panel.manager.demo = True
        self.config["nodes"] = {
            "iran": {"port": fixture.node.server_port, "key": fixture.key}
        }
        worker.sample_nodes(self.db, self.config, worker.node)

        def event(index, kind, contents):
            base = {
                "chat": {"type": "private", "id": 2},
                "from": {"id": 2},
                "message_id": index,
            }
            if kind == "callback":
                update = {
                    "callback_query": {
                        "id": str(index),
                        "from": {"id": 2},
                        "message": base,
                        "data": contents,
                    }
                }
            else:
                update = {"message": {**base, kind: contents}}
            self.bot.update({"update_id": index, **update})

        event(1, "text", "/start")
        event(2, "callback", "buy:pro")
        invoice = self.calls[-1][1]
        q = {
            "from": {"id": 2},
            "id": "q",
            "invoice_payload": invoice["payload"],
            "currency": "XTR",
            "total_amount": 90,
        }
        self.bot.update({"update_id": 3, "pre_checkout_query": q})
        self.assertTrue(self.calls[-1][1]["ok"])
        self.assertEqual(len(fixture.dns.state["customers"]), 0)
        event(
            4, "successful_payment", dict(q, telegram_payment_charge_id="chat-charge")
        )
        worker.maintain(self.db, self.config, self.api)
        order = invoice["payload"]
        self.assertTrue(fixture.dns.consume_usage(order[:16], "dns", 1048576))
        event(5, "callback", "order:" + order)
        self.assertIn("1.0 MiB", self.calls[-1][1]["text"])
        self.assertIn("https://dns.example.org:", self.calls[-1][1]["text"])

    def test_owner_refunds_unmatched_charge_without_issuing(self):
        payload = {
            "telegram_payment_charge_id": "unmatched",
            "invoice_payload": "expired",
            "currency": "XTR",
            "total_amount": 3,
        }
        store.paid(self.db, 2, payload, 1)
        review = self.db.execute("SELECT review_id FROM receipts").fetchone()[
            "review_id"
        ]
        with self.assertRaises(store.Rejected):
            self.bot.action(2, f"returnreceipt:{review}", "c1")
        self.bot.action(1, f"returnreceipt:{review}", "c2")
        worker.maintain(self.db, self.config, self.api)
        worker.maintain(self.db, self.config, self.api)
        refunds = [args for method, args in self.calls if method == "refundStarPayment"]
        self.assertEqual(
            refunds, [{"user_id": 2, "telegram_payment_charge_id": "unmatched"}]
        )
        self.assertEqual(
            self.db.execute("SELECT status FROM receipts").fetchone()["status"],
            "refunded",
        )

    def test_refund_arrives_before_payment_confirmation(self):
        offer = store.quote(self.db, "late", 2, "pro", "iran", "XTR")
        query = {
            "invoice_payload": offer["id"],
            "currency": "XTR",
            "total_amount": 90,
            "id": "check",
        }
        store.checkout(self.db, 2, query)
        store.refunded(self.db, "late-charge")
        store.paid(self.db, 2, dict(query, telegram_payment_charge_id="late-charge"), 1)
        self.assertEqual(
            self.db.execute("SELECT state FROM orders").fetchone()["state"], "refunded"
        )
        self.assertEqual(
            self.db.execute("SELECT status FROM receipts").fetchone()["status"],
            "refunded",
        )

    def test_card_image_ocr_review_and_single_delivery(self):
        import io
        from urllib.parse import urlsplit
        from PIL import Image, ImageDraw
        from card import create, decide, fields, scan_pending, start

        self.config.update(
            card_url="https://pay.example.org",
            card_number="1234567812345678",
            token="12345:" + "z" * 32,
            database=f"{self.dsn} options='-c search_path={self.schema}'",
            card_port=0,
        )
        data = "مبلغ تراکنش ۱۲۳٬۰۰۰ تومان\nشماره پیگیری ۰۰۱۲۳۴۵۶\nتاریخ ۱۴۰۵/۰۹/۱۸\nکارت مقصد **** ۵۶۷۸"
        expected = {
            "amount": 1230000,
            "ref": "00123456",
            "date": "1405/09/18",
            "last4": "5678",
        }
        self.assertEqual(fields(data), expected)
        self.assertIsNone(fields(data + "\nمبلغ: ۱ ریال")["amount"])
        portal = start(self.config)
        self.addCleanup(lambda: (portal.shutdown(), portal.server_close()))
        headers = {
            "Host": "pay.example.org",
            "Origin": "https://pay.example.org",
            "Content-Type": "application/octet-stream",
        }

        def submit(path, content):
            connection = HTTPConnection("127.0.0.1", portal.server_port, timeout=4)
            try:
                connection.request("POST", path, content, headers)
                return connection.getresponse().status
            finally:
                connection.close()

        def photo(marker):
            stream = io.BytesIO()
            img = Image.new("RGB", (480, 240), "white")
            ImageDraw.Draw(img).text((40, 60), marker, fill="black")
            img.save(stream, "PNG")
            return stream.getvalue()

        a = urlsplit(create(self.db, self.config, "first", 2, "pro", 1230000)).path
        b = urlsplit(create(self.db, self.config, "second", 3, "pro", 1230000)).path
        self.assertEqual(http(portal.server_port, "GET", a, headers=headers)[0], 200)
        self.assertEqual(submit(a, photo("one")), 200)
        self.assertEqual(submit(b, photo("one")), 409)
        self.assertEqual(submit(b, photo("two")), 200)
        scan_pending(self.db, 1, reader=lambda _: fields(data))
        scan_pending(self.db, 1, reader=lambda _: fields(data))
        rows = self.db.execute(
            "SELECT id,state,details FROM card_payments ORDER BY buyer"
        ).fetchall()
        self.assertEqual(rows[0]["details"], expected)
        self.assertEqual(rows[0]["state"], "review")
        self.assertEqual(
            self.db.execute("SELECT count(*) AS n FROM orders").fetchone()["n"], 0
        )
        with self.assertRaises(store.Rejected):
            self.bot.action(2, "card_view:" + rows[0]["id"], "unauthorized")
        self.bot.api.receipt_photo = lambda uid, image: self.calls.append(
            ("photo", {"uid": uid, "image": image})
        )
        self.bot.action(1, "card_view:" + rows[0]["id"], "view")
        self.assertEqual(self.calls[-1][1]["uid"], 1)
        self.bot.message(1, f"/confirmcard {rows[0]['id']} 00123456", "confirm")
        with self.assertRaises(store.Rejected):
            decide(self.db, 1, rows[1]["id"], True, "00123456")
        self.bot.action(1, "card_reject:" + rows[1]["id"], "reject")
        statuses = self.db.execute(
            "SELECT state,image FROM card_payments ORDER BY buyer"
        ).fetchall()
        self.assertEqual(
            [(r["state"], r["image"]) for r in statuses],
            [("approved", None), ("rejected", None)],
        )
        issued = []
        worker.maintain(
            self.db,
            self.config,
            self.api,
            lambda cfg, name, op, **kwargs: issued.append(op),
        )
        worker.maintain(
            self.db,
            self.config,
            self.api,
            lambda cfg, name, op, **kwargs: issued.append(op),
        )
        self.assertEqual(issued, ["issue"])

    def test_owner_and_customer_navigation_are_enforced_by_callback_role(self):
        def event(uid, value, number):
            self.bot.update(
                {
                    "update_id": number,
                    "callback_query": {
                        "id": str(number),
                        "data": value,
                        "from": {"id": uid},
                        "message": {
                            "chat": {"id": uid, "type": "private"},
                            "message_id": number,
                        },
                    },
                }
            )

        def buttons():
            markup = self.calls[-1][1]["reply_markup"]["inline_keyboard"]
            return {key.get("callback_data"): key for row in markup for key in row}

        self.bot.home(2)
        customer = buttons()
        self.assertEqual(customer["shop"]["style"], "primary")
        self.assertNotIn("admin", customer)
        self.bot.home(1)
        owner = buttons()
        self.assertEqual(owner["network"]["style"], "primary")
        self.assertNotIn("shop", owner)
        event(2, "admin", 12)
        self.assertIn("مخصوص مالک", self.calls[-1][1]["text"])
        event(1, "shop", 13)
        self.assertIn("داشبورد مدیریت", self.calls[-1][1]["text"])
        self.assertNotIn("home", buttons())
        event(2, "plan:pro", 14)
        self.assertEqual(self.calls[-1][0], "sendMessage")
        self.assertEqual(buttons()["buy:pro"]["style"], "success")
        event(1, "sales", 15)
        self.assertEqual(self.calls[-1][0], "editMessageText")

    def test_owner_guided_plan_and_command_menu_migration(self):
        self.bot.action(1, "prompt:plan", "form")
        self.bot.message(1, "new 15 7 110 75", "submission")
        self.assertEqual(
            self.db.execute("SELECT retail FROM plans WHERE code='new'").fetchone()[
                "retail"
            ],
            110,
        )
        self.bot.action(1, "toggle_plan:new:0", "toggle")
        self.bot.action(1, "toggle_plan:new:0", "replay")
        self.assertFalse(
            self.db.execute("SELECT available FROM plans WHERE code='new'").fetchone()[
                "available"
            ]
        )
        worker.sync_commands(self.db, self.api, 1)
        worker.sync_commands(self.db, self.api, 4)
        self.assertIn(
            ("deleteMyCommands", {"scope": {"type": "chat", "chat_id": 1}}), self.calls
        )
        owner_menu = self.calls[-1][1]
        self.assertEqual(owner_menu["scope"], {"type": "chat", "chat_id": 4})
        self.assertNotIn(
            "terms", [command["command"] for command in owner_menu["commands"]]
        )


class MigrationTest(unittest.TestCase):
    def test_reads_legacy_without_executing_shell_and_only_trusts_private_recipient(
        self,
    ):
        import setup

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.conf"
            path.write_text(
                'BOT_TOKEN="100:'
                + "x" * 24
                + '"\nCHAT_ID="-1005"\nOTHER="$(touch ignored)"\n'
            )
            path.chmod(0o600)
            self.assertEqual(setup.legacy_credentials(path), ("100:" + "x" * 24, None))
            path.write_text(path.read_text().replace('"-1005"', '"7654321"'))
            self.assertEqual(setup.legacy_credentials(path)[1], "7654321")
            path.chmod(0o644)
            self.assertEqual(setup.legacy_credentials(path), (None, None))

    def test_pairing_code_carries_keys_only(self):
        import base64

        import setup

        data = {"key": "a" * 64, "admin_key": "b" * 64, "port": 8766, "owner": 42}
        code = base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
        self.assertEqual(
            setup.pairing_data(code),
            {"key": data["key"], "admin_key": data["admin_key"]},
        )
        with self.assertRaises(SystemExit):
            setup.pairing_data("unauthenticated input")

    @unittest.skipUnless(worker, "requires psycopg")
    def test_systemd_credential_copy_modes_preserve_manual_config_protection(self):
        from unittest.mock import patch

        config = {
            "owner": 42,
            "ingress": "iran",
            "sales": False,
            "terms": "terms",
            "support": "support",
            "nodes": {"iran": {"key": "a" * 64, "port": 8766}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            systemd = directory / "credentials"
            systemd.mkdir(mode=0o700)
            source = directory / "config.json"
            credential = systemd / "config.json"
            for path in (source, credential):
                path.write_text(json.dumps(config))
                path.chmod(0o444)
            with patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": str(systemd)}):
                self.assertEqual(worker.config_from(credential), config)
                with self.assertRaises(ValueError):
                    worker.config_from(source)
                credential.chmod(0o664)
                with self.assertRaises(ValueError):
                    worker.config_from(credential)
                source.chmod(0o600)
                self.assertEqual(worker.config_from(source), config)
