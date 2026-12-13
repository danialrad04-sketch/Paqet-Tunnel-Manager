"""Private Telegram storefront and operator console for Paqet."""

import argparse
import concurrent.futures
import http.client
import json
import logging
import os
import re
import secrets
import socket
import threading
import time
from pathlib import Path

import card
import chat_ui as ui
import mini
import psycopg
import store
from chat_ui import button

LOGGER = logging.getLogger(__name__)


class RemoteError(Exception):
    def __init__(self, code, reason="", retry=0):
        self.code, self.reason, self.retry = code, reason, retry
        super().__init__(f"remote status {code}")


def request(conn, path, body, headers=None):
    try:
        conn.request(
            "POST",
            path,
            body if isinstance(body, bytes) else json.dumps(body).encode(),
            {"Content-Type": "application/json", **(headers or {})},
        )
        response = conn.getresponse()
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise RemoteError(502)
        try:
            result = json.loads(raw)
        except (ValueError, RecursionError):
            raise RemoteError(response.status) from None
        if response.status != 200:
            raise RemoteError(
                response.status,
                str(result.get("description", "")),
                result.get("parameters", {}).get("retry_after", 0),
            )
        return result
    finally:
        conn.close()


class Telegram:
    def __init__(self, token, test=False):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}", token):
            raise ValueError("Invalid Telegram credential format")
        self.token = token
        self.base = f"/bot{token}/" + ("test/" if test else "")

    def __call__(self, method, **body):
        conn = http.client.HTTPSConnection("api.telegram.org", timeout=35)
        result = request(conn, self.base + method, body)
        if not result.get("ok"):
            raise RemoteError(result.get("error_code", 500))
        return result["result"]

    def receipt_photo(self, uid, image):
        boundary = secrets.token_hex(24)
        data = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{uid}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="protect_content"\r\n\r\ntrue\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="receipt.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode()
        data += bytes(image) + f"\r\n--{boundary}--\r\n".encode()
        request(
            http.client.HTTPSConnection("api.telegram.org", timeout=20),
            self.base + "sendDocument",
            data,
            {"Content-Type": "multipart/form-data; boundary=" + boundary},
        )


def node(config, name, operation, **data):
    endpoint = config["nodes"][name]
    conn = http.client.HTTPConnection("127.0.0.1", endpoint["port"], timeout=8)
    return request(
        conn,
        "/node",
        {"operation": operation, **data},
        {"Authorization": "Bearer " + endpoint["key"]},
    )


def config_from(path):
    credential_directory = os.environ.get("CREDENTIALS_DIRECTORY")
    # systemd controls access to the private credential directory. Its copy
    # can have different file mode bits from the source settings file.
    managed = bool(
        credential_directory and path == Path(credential_directory) / "config.json"
    )
    with path.open("rb") as stream:
        permissions = os.fstat(stream.fileno()).st_mode
        if permissions & (0o022 if managed else 0o077):
            raise ValueError("Protect the worker configuration with chmod 600")
        config = json.load(stream)
    if (
        type(config["owner"]) is not int
        or config["owner"] <= 0
        or not 1 <= len(config["nodes"]) <= 8
        or config["ingress"] not in config["nodes"]
    ):
        raise ValueError("Invalid owner or ingress")
    for name, endpoint in config["nodes"].items():
        if (
            not re.fullmatch(r"[a-z0-9-]{1,24}", name)
            or not re.fullmatch(r"[0-9a-f]{64}", endpoint["key"])
            or type(endpoint["port"]) is not int
            or not 1 <= endpoint["port"] <= 65535
        ):
            raise ValueError("Invalid node configuration")
    if (
        type(config["sales"]) is not bool
        or not config["support"].strip()
        or not config["terms"].strip()
    ):
        raise ValueError("Missing sales settings, support contact or service terms")
    card.configured(config)
    return config


def send(api, uid, text, rows=()):
    args = {"reply_markup": {"inline_keyboard": rows}} if rows else {}
    api("sendMessage", chat_id=uid, text=text, protect_content=True, **args)


STATE = {
    "credit": "اعتبار قابل فعال‌سازی",
    "invoice": "در انتظار پرداخت",
    "checkout": "در حال پرداخت",
    "paid": "در صف تحویل",
    "active": "تحویل‌شده",
    "refunding": "در صف بازپرداخت",
    "revoke": "در حال بستن سرویس",
    "refunded": "بازپرداخت‌شده",
}
DNS_STATE = {
    "active": "فعال",
    "expired": "منقضی",
    "exhausted": "پایان حجم",
    "paused": "تعلیق",
    "meter-unavailable": "سنجش مصرف در دسترس نیست",
}


class Bot:
    def __init__(self, config, api, db, rpc=node):
        self.config, self.api, self.db, self.rpc = config, api, db, rpc
        self.owner = config["owner"]
        self.edit_message = None
        self.admin_draft = None

    def show(self, uid, text, rows=()):
        data = {
            "chat_id": uid,
            "text": ui.page_text(text),
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        keyboard = [*rows]
        if not any(
            key.get("callback_data") in ("home", "admin")
            for row in keyboard
            for key in row
        ):
            keyboard.append([ui.footer(uid == self.owner)])
        data["reply_markup"] = {"inline_keyboard": keyboard}
        if self.edit_message is not None:
            try:
                self.api("editMessageText", message_id=self.edit_message, **data)
                return
            except RemoteError as error:
                if (
                    error.code == 400
                    and "message is not modified" in error.reason.lower()
                ):
                    return
                if error.code != 400:
                    raise
        self.api("sendMessage", protect_content=True, **data)

    def home(self, uid):
        if uid == self.owner:
            return self.dashboard(uid)
        user = store.account(self.db, uid)
        rows = [
            [button("مشاهدهٔ پلن‌های DNS گیمینگ", "shop")],
            [button("اشتراک‌های من", "subs"), button("سفارش‌های من", "orders")],
            [button("حساب و اعتبار", "account"), button("پشتیبانی", "support")],
            [button("راهنمای راه‌اندازی DNS", "help")],
        ]
        if user["reseller"]:
            rows.insert(1, [button("میز نمایندگی", "dealer")])
        self.show(
            uid,
            "🎮 فروشگاه DNS گیمینگ\n\nپلن مناسب دستگاهت را انتخاب کن. اگر قبلاً خریده‌ای، لینک راه‌اندازی و مصرف را از «اشتراک‌های من» ببین.",
            rows,
        )

    def orders(self, uid, subscriptions, offset):
        if not 0 <= offset <= 2_000_000:
            raise store.Rejected("صفحه معتبر نیست.")
        column = "holder" if subscriptions else "buyer"
        condition = "AND state='active'" if subscriptions else ""
        rows = self.db.execute(
            f"""SELECT id,code,state FROM orders WHERE {column}=%s {condition}
                                ORDER BY created DESC,id LIMIT 9 OFFSET %s""",
            (uid, offset),
        ).fetchall()
        route = "subs" if subscriptions else "orders"
        buttons = [
            [
                button(
                    f"{r['code']} · {STATE[r['state']]} · {r['id'][:8]}",
                    "order:" + r["id"],
                )
            ]
            for r in rows[:8]
        ]
        buttons.extend(ui.pager(route, offset, len(rows) > 8))
        self.show(
            uid,
            ("🔑 اشتراک‌های من" if subscriptions else "🧾 سفارش‌های من")
            + (
                ("\n\nیک مورد را برای دیدن جزئیات انتخاب کن.")
                if rows
                else (
                    "\n\nهنوز اشتراکی برای این حساب ثبت نشده است."
                    if subscriptions
                    else "\n\nهنوز سفارشی ثبت نکرده‌ای."
                )
            ),
            [*buttons, [button("بازگشت", "home")]],
        )

    def detail(self, uid, order_id):
        row = self.db.execute(
            "SELECT * FROM orders WHERE id=%s AND (holder=%s OR buyer=%s)",
            (order_id, uid, uid),
        ).fetchone()
        if not row:
            raise store.Rejected("سفارش پیدا نشد.")
        text = f"پلن {row['code']} · {STATE[row['state']]}\nمدت {row['days']} روز · حجم {row['gib']} GiB\nپیگیری {row['id']}"
        if row["state"] == "active" and row["holder"] == uid:
            try:
                status = self.rpc(
                    self.config, row["node"], "subscription", order=row["id"]
                )
                usage = status["usage"]
                text += (
                    f"\nوضعیت سرویس · {DNS_STATE.get(status['status'], 'نامشخص')}"
                    f"\nزمان باقی‌مانده · {status['remaining_seconds'] // 3600} ساعت"
                )
                if usage["available"]:
                    left = usage["remaining_bytes"]
                    text += (
                        f"\nمصرف · {usage['bytes'] / 1048576:.1f} MiB\nحجم باقی‌مانده · "
                        + ("نامحدود" if left is None else f"{left / 1048576:.1f} MiB")
                    )
                if status.get("url"):
                    text += f"\nلینک خصوصی ثبت IP و راه‌اندازی\n{status['url']}"
            except (OSError, RemoteError, http.client.HTTPException):
                text += "\nگره پاسخ نداد. برای مشاهدهٔ آخرین مصرف و لینک، دوباره امتحان کنید."
        elif row["state"] == "active" and row["reseller"] and not row["holder"]:
            # Plain text can be copied by the reseller even when message forwarding is disabled.
            text += f"\nبرای تحویل به مشتری، این دستور را در اختیار او بگذارید تا در چت خصوصی همین ربات بفرستد\n/claim {row['claim']}"
        extra = []
        if row["state"] == "active" and row["reseller"] and row["holder"] is None:
            extra.append(
                [
                    {
                        "text": "کپی دستور تحویل",
                        "copy_text": {"text": "/claim " + row["claim"]},
                    }
                ]
            )
        self.show(
            uid,
            text,
            [
                *extra,
                [button("به‌روزرسانی", "order:" + order_id), button("خانه", "home")],
            ],
        )

    def dashboard(self, uid):
        if uid != self.owner:
            raise store.Rejected("این بخش مخصوص مالک است.")
        summary = self.db.execute("""SELECT
            (SELECT count(*) FROM orders WHERE state='paid') AS delivery,
            (SELECT count(*) FROM tickets WHERE NOT closed) AS tickets,
            (SELECT count(*) FROM receipts WHERE status='review') +
              (SELECT count(*) FROM card_payments WHERE state='review') AS reviews,
            (SELECT count(*) FROM nodes WHERE seen > now()-interval '90 seconds' AND summary<>'قطع ارتباط') AS online
            """).fetchone()
        self.show(
            uid,
            "🛠 داشبورد مالک\n\n"
            f"🌐 گره‌های در دسترس · {summary['online']} از {len(self.config['nodes'])}\n"
            f"📦 سفارش در صف تحویل · {summary['delivery']}\n"
            f"💳 پرداخت در صف بررسی · {summary['reviews']}\n"
            f"💬 تیکت باز · {summary['tickets']}",
            [
                [button("مدیریت سرورها", "network")],
                [button("پلن‌ها و تعرفه", "plans"), button("سفارش‌ها", "sales")],
                [button("مشتریان", "customers"), button("نمایندگی و اعتبار", "manage")],
                [button("امور مالی", "finance"), button("تیکت‌ها", "support")],
                [button("تازه‌سازی داشبورد", "admin", icon="🔄")],
            ],
        )

    def network(self, uid):
        statuses = self.db.execute("""SELECT name,summary,slots,seen > now()-interval '90 seconds' AS fresh
                                      FROM nodes ORDER BY name""").fetchall()
        labels = ["🌐 مدیریت سرورها"]
        if not statuses:
            labels.append("هنوز وضعیت گره‌ها دریافت نشده است.")
        for row in statuses:
            current = row["fresh"] and row["summary"] != "قطع ارتباط"
            labels.append(
                f"{'🟢' if current else '🔴'} {row['name']}\n"
                + (
                    f"{row['summary']}\nظرفیت ثبت DNS · {row['slots']}"
                    if current
                    else "گره در دسترس نیست یا وضعیت آن قدیمی است."
                )
            )
        links = [
            [
                {
                    "text": f"⚙️ پنل کامل · {name}",
                    "style": "primary",
                    "web_app": {
                        "url": self.config["mini_url"] + "/telegram/open/" + name
                    },
                }
            ]
            for name, cfg in self.config["nodes"].items()
            if self.config.get("mini_url") and cfg.get("admin_key")
        ]
        self.show(
            uid,
            "\n\n".join(labels),
            [*links, [button("تازه‌سازی وضعیت", "network", icon="🔄")]],
        )

    def finance(self, uid):
        totals = self.db.execute("""SELECT
          coalesce(sum(price) FILTER(WHERE channel='XTR'),0) AS stars,
          coalesce(sum(price) FILTER(WHERE channel='IRR'),0) AS rial
          FROM orders WHERE state IN ('credit','paid','active')""").fetchone()
        rows = [[button("بررسی پرداخت‌های Stars", "reviews")]]
        if self.config.get("card_url"):
            rows.extend(
                [
                    [button("رسیدهای کارت‌به‌کارت", "card_receipts")],
                    [button("ساخت لینک کارت‌به‌کارت", "prompt:cardorder")],
                ]
            )
        self.show(
            uid,
            f"💰 امور مالی\n\nپرداخت‌های ثبت‌شده\n⭐ Stars · {totals['stars']:,}\n💳 ریال · {totals['rial']:,}",
            rows,
        )

    def plan_admin(self, uid, code):
        if code:
            row = self.db.execute(
                "SELECT * FROM plans WHERE code=%s", (code,)
            ).fetchone()
            if not row:
                raise store.Rejected("پلن پیدا نشد.")
            active = row["available"]
            return self.show(
                uid,
                f"📦 پلن {code}\n\n"
                f"{row['days']} روز · {row['gib']} GiB\n"
                f"قیمت فروش {row['retail']} ⭐ · قیمت نماینده {row['wholesale']} ⭐",
                [
                    [button("ویرایش پلن", "prompt:plan:" + code)],
                    [
                        button(
                            "بستن فروش پلن" if active else "بازکردن فروش پلن",
                            f"toggle_plan:{code}:{int(not active)}",
                            style="danger" if active else "success",
                        )
                    ],
                    [button("فهرست پلن‌ها", "plans")],
                ],
            )
        rows = self.db.execute(
            "SELECT code, available FROM plans ORDER BY code"
        ).fetchall()
        self.show(
            uid,
            "📦 پلن‌ها و تعرفه‌ها",
            [
                [button("تعریف پلن", "prompt:plan")],
                *[
                    [
                        button(
                            row["code"],
                            "plan_admin:" + row["code"],
                            icon="🟢" if row["available"] else "⚪",
                        )
                    ]
                    for row in rows
                ],
            ],
        )

    def receipts(self, uid, action, arg):
        if uid != self.owner:
            raise store.Rejected("این بخش مخصوص مالک است.")
        if action == "card_receipts":
            rows = self.db.execute("""SELECT id,amount,state FROM card_payments WHERE state IN ('review','scanning')
                                      ORDER BY created LIMIT 20""").fetchall()
            keys = [
                [
                    button(
                        f"{row['id'][:8]} · {row['amount']:,} ریال",
                        "card_view:" + row["id"],
                    )
                ]
                for row in rows
            ]
            return self.show(
                uid, "رسیدهای در صف" if rows else "صف رسید خالی است.", keys
            )
        row = self.db.execute(
            "SELECT * FROM card_payments WHERE id=%s", (arg,)
        ).fetchone()
        if not row or row["state"] != "review":
            raise store.Rejected("رسید آمادهٔ بررسی پیدا نشد.")
        if action == "card_reject":
            card.decide(self.db, uid, arg, False)
            return self.show(uid, "رسید رد شد.")
        ocr = row["details"] or {}
        amount = ocr.get("amount")
        last4 = ocr.get("last4")
        flags = []
        if amount is not None and amount != row["amount"]:
            flags.append("مبلغ با سفارش فرق دارد.")
        if last4 and last4 != row["destination"][-4:]:
            flags.append("چهار رقم کارت مقصد با سفارش فرق دارد.")
        if (
            ocr.get("ref")
            and self.db.execute(
                "SELECT 1 FROM card_payments WHERE bank_ref=%s", (ocr["ref"],)
            ).fetchone()
        ):
            flags.append("شمارهٔ پیگیری قبلاً ثبت شده است.")
        labels = [
            f"کد سفارش {arg}",
            f"مبلغ سفارش {row['amount']:,} ریال",
            f"مبلغ خوانده‌شده {amount if amount is not None else 'نامشخص'}",
            f"شمارهٔ پیگیری {ocr.get('ref') or 'نامشخص'}",
            f"تاریخ {ocr.get('date') or 'نامشخص'}",
            f"چهار رقم مقصد {last4 or 'نامشخص'}",
        ]
        labels.extend(flags)
        labels.append(
            f"پس از تطبیق در حساب بانکی، تأیید با شمارهٔ پیگیری واقعی\n/confirmcard {arg} TRACKING"
        )
        self.show(
            uid,
            "\n".join(labels),
            [
                [button("تأیید واریز", "prompt:confirmcard:" + arg, style="success")],
                [
                    button("رد رسید", "card_reject:" + arg),
                    button("صف رسیدها", "card_receipts"),
                ],
            ],
        )
        self.api.receipt_photo(uid, row["image"])

    def management(self, uid, action, arg):
        if uid != self.owner:
            raise store.Rejected("این بخش مخصوص مالک است.")
        if action == "reviews":
            rows = self.db.execute("""SELECT review_id,amount,currency FROM receipts WHERE status='review'
                                      ORDER BY created LIMIT 20""").fetchall()
            return self.show(
                uid,
                "پرداخت‌های نیازمند بررسی"
                if rows
                else "پرداخت معلقی برای بررسی وجود ندارد.",
                [
                    [
                        button(
                            f"{r['review_id']} · {r['amount']} {r['currency']}",
                            f"review:{r['review_id']}",
                        )
                    ]
                    for r in rows
                ],
            )
        if action in ("review", "returnreceipt"):
            row = self.db.execute(
                "SELECT * FROM receipts WHERE review_id=%s AND status='review'",
                (int(arg),),
            ).fetchone()
            if not row:
                raise store.Rejected("این پرداخت برای بررسی در دسترس نیست.")
            if action == "review":
                return self.show(
                    uid,
                    f"پرداخت {arg} · {row['amount']} {row['currency']}\nپرداخت‌کننده {row['uid']}\n"
                    f"شناسهٔ فاکتور {row['payload']}\nاین پرداخت با سفارش تطبیق نداشت.",
                    [
                        [
                            button("تأیید بازپرداخت کامل", f"returnreceipt:{arg}"),
                            button("بازگشت", "reviews"),
                        ]
                    ],
                )
            self.db.execute(
                "UPDATE receipts SET status='returning',retry=now() WHERE review_id=%s AND status='review'",
                (int(arg),),
            )
            return self.show(uid, "درخواست بازپرداخت ثبت شد.")
        if action == "customer":
            client = self.db.execute(
                "SELECT * FROM accounts WHERE uid=%s", (int(arg),)
            ).fetchone()
            if not client:
                raise store.Rejected("مشتری پیدا نشد.")
            orders = self.db.execute(
                "SELECT count(*) AS n FROM orders WHERE buyer=%s", (client["uid"],)
            ).fetchone()["n"]
            role = "نماینده" if client["reseller"] else "مشتری"
            return self.show(
                uid,
                f"👤 حساب {arg}\n\nنقش · {role}\nتعداد سفارش‌ها · {orders}",
                [
                    [
                        button("تغییر نقش", "prompt:dealer:" + arg),
                        button("افزایش اعتبار", "prompt:grant:" + arg),
                    ],
                    [button("فهرست مشتریان", "customers")],
                ],
            )
        if action == "sale":
            row = self.db.execute("SELECT * FROM orders WHERE id=%s", (arg,)).fetchone()
            if not row:
                raise store.Rejected("سفارش پیدا نشد.")
            return self.show(
                uid,
                f"🧾 سفارش {arg}\n\nخریدار · {row['buyer']}\nپلن · {row['code']}\n"
                f"مبلغ · {row['price']:,} {row['channel']}\nوضعیت · {STATE[row['state']]}",
                [
                    [button("حساب مشتری", f"customer:{row['buyer']}")],
                    *(
                        [
                            [
                                button(
                                    "بازپرداخت Stars",
                                    "refund_preview:" + arg,
                                    style="danger",
                                )
                            ]
                        ]
                        if row["channel"] == "XTR"
                        and row["state"] in ("credit", "paid", "active")
                        else []
                    ),
                    [button("فهرست سفارش‌ها", "sales")],
                ],
            )
        offset = int(arg or 0)
        if not 0 <= offset <= 2_000_000:
            raise store.Rejected("صفحه معتبر نیست.")
        if action == "customers":
            rows = self.db.execute(
                "SELECT uid,reseller FROM accounts ORDER BY uid LIMIT 9 OFFSET %s",
                (offset,),
            ).fetchall()
            keys = [
                [
                    button(
                        str(r["uid"]) + (" · نماینده" if r["reseller"] else ""),
                        f"customer:{r['uid']}",
                    )
                ]
                for r in rows[:8]
            ]
        else:
            rows = self.db.execute(
                "SELECT id,code,state FROM orders ORDER BY created DESC,id LIMIT 9 OFFSET %s",
                (offset,),
            ).fetchall()
            keys = [
                [
                    button(
                        f"{r['code']} · {STATE[r['state']]} · {r['id'][:8]}",
                        "sale:" + r["id"],
                    )
                ]
                for r in rows[:8]
            ]
        keys.extend(ui.pager(action, offset, len(rows) > 8))
        if action == "customers":
            keys.insert(0, [button("جست‌وجو با شناسه", "prompt:customer")])
        self.show(
            uid,
            "مشتریان فروشگاه" if action == "customers" else "سفارش‌های فروشگاه",
            [*keys, [button("داشبورد", "admin")]],
        )

    def support(self, uid, action, arg):
        if action == "support":
            offset = int(arg or 0)
            if not 0 <= offset <= 2_000_000:
                raise store.Rejected("صفحه معتبر نیست.")
            self.db.execute("DELETE FROM compose WHERE uid=%s", (uid,))
            rows = self.db.execute(
                """SELECT id,closed FROM tickets WHERE uid=%s OR %s=%s
                   ORDER BY closed,id DESC LIMIT 9 OFFSET %s""",
                (uid, uid, self.owner, offset),
            ).fetchall()
            return self.show(
                uid,
                "💬 صف پشتیبانی"
                if uid == self.owner
                else "💬 پشتیبانی\n\n" + self.config["support"],
                [
                    *(
                        [[button("تیکت جدید", "newticket")]]
                        if uid != self.owner
                        else []
                    ),
                    *[
                        [
                            button(
                                f"تیکت {r['id']} · "
                                + ("بسته" if r["closed"] else "باز"),
                                f"ticket:{r['id']}",
                            )
                        ]
                        for r in rows[:8]
                    ],
                    *ui.pager("support", offset, len(rows) > 8),
                ],
            )
        ticket = None
        if action != "newticket":
            ticket = self.db.execute(
                "SELECT * FROM tickets WHERE id=%s AND (uid=%s OR %s=%s)",
                (int(arg), uid, uid, self.owner),
            ).fetchone()
            if not ticket:
                raise store.Rejected("تیکت پیدا نشد.")
        if action in ("newticket", "reply"):
            if ticket and ticket["closed"]:
                raise store.Rejected("تیکت بسته است.")
            self.db.execute(
                "INSERT INTO compose(uid,ticket) VALUES (%s,%s) ON CONFLICT(uid) DO UPDATE SET ticket=excluded.ticket",
                (uid, ticket["id"] if ticket else None),
            )
            return self.show(
                uid, "پیام پشتیبانی را در همین چت بنویسید. برای انصراف /start را بزنید."
            )
        if action == "close":
            self.db.execute(
                "UPDATE tickets SET closed=true WHERE id=%s", (ticket["id"],)
            )
            return self.show(uid, "تیکت بسته شد.")
        messages = self.db.execute(
            "SELECT sender,body FROM ticket_messages WHERE ticket=%s ORDER BY created DESC LIMIT 4",
            (ticket["id"],),
        ).fetchall()
        text = "\n\n".join(
            ("پشتیبانی" if r["sender"] == self.owner else "مشتری") + " · " + r["body"]
            for r in reversed(messages)
        )
        self.show(
            uid,
            f"💬 تیکت {arg}\n\n" + text[-3500:],
            []
            if ticket["closed"]
            else [[button("پاسخ", "reply:" + arg), button("بستن", "close:" + arg)]],
        )

    def admin_prompt(self, uid, arg):
        task, _, context = arg.partition(":")
        if task not in ui.PROMPTS:
            raise store.Rejected("فرم پیدا نشد.")
        title, instructions, example = ui.PROMPTS[task]
        self.db.execute("DELETE FROM compose WHERE uid=%s", (uid,))
        self.admin_draft = task, context
        self.show(
            uid,
            f"✍️ {title}\n\n{instructions}\nنمونه · {example}"
            + (f"\nشناسه یا پلن فعلی · {context}" if context else ""),
            [[button("انصراف", "cancel")]],
        )

    def confirm_refund(self, uid, order_id):
        if not re.fullmatch(r"[a-f0-9]{32}", order_id):
            raise store.Rejected("شناسهٔ سفارش معتبر نیست.")
        self.show(
            uid,
            f"↩️ بازپرداخت سفارش\n\nبازپرداخت کامل و بستن اشتراک را تأیید می‌کنید؟\n{order_id}",
            [
                [
                    button("تأیید بازپرداخت", "refund:" + order_id),
                    button("انصراف", "sale:" + order_id),
                ]
            ],
        )

    def action(self, uid, value, source):
        action, _, arg = value.partition(":")
        owner = uid == self.owner
        if not owner and action in ui.ADMIN:
            raise store.Rejected("این بخش مخصوص مالک است.")
        if owner and (action in ui.CUSTOMER or action == "newticket"):
            raise store.Rejected("حساب مالک از داشبورد مدیریت استفاده می‌کند.")
        if owner and action != "prompt":
            self.admin_draft = None
        if action in ("network", "finance"):
            return (self.network if action == "network" else self.finance)(uid)
        if action in ("plans", "plan_admin"):
            return self.plan_admin(uid, arg)
        if action == "toggle_plan":
            code, _, state = arg.partition(":")
            if state not in ("0", "1"):
                raise store.Rejected("وضعیت پلن معتبر نیست.")
            self.db.execute(
                """UPDATE plans SET available=%s,version=version+1
                               WHERE code=%s AND available<>%s""",
                (state == "1", code, state == "1"),
            )
            return self.plan_admin(uid, code)
        if action == "prompt":
            return self.admin_prompt(uid, arg)
        if action == "cancel":
            return self.dashboard(uid)
        if action == "refund_preview":
            return self.confirm_refund(uid, arg)
        if action in ("card_receipts", "card_view", "card_reject"):
            return self.receipts(uid, action, arg)
        if action in (
            "customers",
            "customer",
            "sale",
            "sales",
            "reviews",
            "review",
            "returnreceipt",
        ):
            return self.management(uid, action, arg)
        if action in ("support", "newticket", "ticket", "reply", "close"):
            return self.support(uid, action, arg)
        if action == "home":
            return self.home(uid)
        if action in ("orders", "subs"):
            return self.orders(uid, action == "subs", int(arg or 0))
        if action == "order":
            return self.detail(uid, arg)
        if action == "admin":
            return self.dashboard(uid)
        if action == "refund" and uid == self.owner:
            store.refund(self.db, arg)
            return self.show(uid, "بازپرداخت در صف قرار گرفت.")
        if action == "manage":
            count = self.db.execute(
                "SELECT count(*) AS n FROM accounts WHERE reseller"
            ).fetchone()["n"]
            return self.show(
                uid,
                f"🤝 نمایندگی و اعتبار\n\nنمایندهٔ فعال · {count}\nتعرفهٔ عمده برای هر پلن از «پلن‌ها و تعرفه» در دسترس است.",
                [
                    [button("تغییر نقش نماینده", "prompt:dealer")],
                    [
                        button("افزایش اعتبار", "prompt:grant"),
                        button("مشتریان", "customers"),
                    ],
                    [button("تعرفهٔ عمده", "plans")],
                ],
            )
        if action in ("shop", "plan", "buy", "credit", "unit"):
            if not self.config["sales"] and action != "unit":
                raise store.Rejected(
                    "فروش فعلاً بسته است. سفارش‌های قبلی در حساب شما در دسترس‌اند."
                )
            user = store.account(self.db, uid)
            price = "wholesale" if user["reseller"] else "retail"
            if action == "shop":
                offset = int(arg or 0)
                if not 0 <= offset <= 2_000_000:
                    raise store.Rejected("صفحه معتبر نیست.")
                plans = self.db.execute(
                    "SELECT * FROM plans WHERE available ORDER BY "
                    + price
                    + ",code LIMIT 9 OFFSET %s",
                    (offset,),
                ).fetchall()
                return self.show(
                    uid,
                    "🎮 پلن‌های DNS گیمینگ\n\n"
                    + (
                        "مدت، حجم و قیمت هر پلن را ببین و یک گزینه انتخاب کن."
                        if plans
                        else "هنوز پلنی برای فروش فعال نشده است."
                    ),
                    [
                        [
                            button(
                                f"{p['code']} · {p['days']} روز · {p['gib']} GiB · {p[price]} ⭐",
                                "plan:" + p["code"],
                            )
                        ]
                        for p in plans[:8]
                    ]
                    + ui.pager("shop", offset, len(plans) > 8),
                )
            if action == "plan":
                p = self.db.execute(
                    "SELECT * FROM plans WHERE code=%s AND available", (arg,)
                ).fetchone()
                if not p:
                    raise store.Rejected("پلن پیدا نشد.")
                return self.show(
                    uid,
                    f"📦 پلن {p['code']}\n\n🗓 مدت · {p['days']} روز\n📊 حجم · {p['gib']} GiB\n💰 قیمت · {p[price]} Stars\n\n"
                    + (
                        "خرید نمایندگی با کد تحویل یک‌بارمصرف"
                        if user["reseller"]
                        else "تحویل در بخش اشتراک‌های من"
                    )
                    + "\nپیش از خرید شرایط سرویس را بخوانید.",
                    [
                        [button("خرید اشتراک با Stars", "buy:" + arg)],
                        [
                            button("استفاده از اعتبار", "unit:" + arg),
                            button("خرید اعتبار", "credit:" + arg),
                        ],
                        [
                            button("شرایط سرویس", "terms"),
                            button("همهٔ پلن‌ها", "shop", style=None, icon="◀️"),
                        ],
                    ],
                )
            order = store.quote(
                self.db,
                source,
                uid,
                arg,
                self.config["ingress"],
                "unit" if action == "unit" else "XTR",
                prepaid=action == "credit",
            )
            if action != "unit" and order["state"] != "invoice":
                return self.detail(uid, order["id"])
            if action == "unit":
                return self.show(
                    uid,
                    "یک واحد برای این سفارش ثبت شد. تحویل از بخش سفارش‌های من قابل پیگیری است.",
                    [[button("پیگیری", "order:" + order["id"])]],
                )
            return self.api(
                "sendInvoice",
                chat_id=uid,
                title="DNS · " + arg,
                description=("اعتبار یک واحد سرویس · " if order["prepaid"] else "")
                + f"{order['days']} روز · {order['gib']} GiB",
                payload=order["id"],
                currency="XTR",
                provider_token="",
                start_parameter="shop",
                prices=[{"label": arg, "amount": order["price"]}],
            )
        if action == "dealer" and store.account(self.db, uid)["reseller"]:
            return self.show(
                uid,
                "تعرفهٔ عمده در فروشگاه برای شما فعال است. پس از پرداخت، کد تحویل را از جزئیات سفارش بردارید.",
                [[button("خرید عمده", "shop"), button("سفارش‌های نمایندگی", "orders")]],
            )
        if action == "account":
            balances = self.db.execute(
                """SELECT code,sum(qty) AS n FROM (
                                      SELECT code,delta AS qty FROM units WHERE uid=%s
                                      UNION ALL SELECT code,1 AS qty FROM orders WHERE buyer=%s AND state='credit'
                                      ) balance GROUP BY code HAVING sum(qty)>0 ORDER BY code""",
                (uid, uid),
            ).fetchall()
            return self.show(
                uid,
                f"👛 حساب و اعتبار\n\nشناسهٔ حساب · {uid}\n\nاعتبار قابل استفاده\n"
                + (
                    "\n".join(f"{r['code']} · {r['n']} واحد" for r in balances)
                    or "۰ واحد"
                ),
                [
                    [{"text": "📋 کپی شناسهٔ حساب", "copy_text": {"text": str(uid)}}],
                    *[
                        [button("فعال‌سازی یک واحد · " + r["code"], "unit:" + r["code"])]
                        for r in balances
                    ],
                ],
            )
        static = {
            "help": "از «اشتراک‌های من» سرویس را انتخاب کنید. لینک ثبت IP را روی اینترنت دستگاه بازی باز کنید و طبق راهنمای همان صفحه DNS را تنظیم کنید.",
            "terms": self.config["terms"],
        }
        if action in static:
            return self.show(uid, static[action], [[button("خانه", "home")]])
        raise store.Rejected("این گزینه در حساب شما در دسترس نیست.")

    def message(self, uid, text, source):
        if uid == self.owner and self.admin_draft and not text.startswith("/"):
            task, context = self.admin_draft
            value = text.strip()
            if task == "customer":
                self.management(uid, task, value)
            else:
                values = value.split()
                use_context = (
                    task == "confirmcard"
                    or (task in ("dealer", "grant") and not values[0].isdecimal())
                    or (task == "plan" and len(values) == 4)
                )
                if context and use_context:
                    values.insert(0, context)
                required = {
                    "plan": 5,
                    "dealer": 2,
                    "grant": 4,
                    "cardorder": 3,
                    "confirmcard": 2,
                }[task]
                if len(values) != required and not (
                    task == "grant" and len(values) > required
                ):
                    raise store.Rejected("ورودی فرم کامل نیست. نمونهٔ فرم را بررسی کن.")
                result = self.message(uid, f"/{task} " + " ".join(values), source)
                self.admin_draft = None
                return result
            self.admin_draft = None
            return
        if not text.startswith("/") and store.ticket_message(
            self.db, uid, self.owner, text.strip(), source
        ):
            return self.show(uid, "پیام شما ثبت شد.", [[button("پشتیبانی", "support")]])
        cmd, *args = text.split()
        cmd = cmd.partition("@")[0]
        if cmd == "/claim" and len(args) == 1 and uid != self.owner:
            return self.detail(uid, store.claim(self.db, uid, args[0]))
        if cmd in ("/paysupport", "/support", "/terms"):
            return self.action(uid, "terms" if cmd == "/terms" else "support", source)
        if cmd in ("/start", "/menu", "/admin"):
            if uid == self.owner:
                self.admin_draft = None
            self.db.execute("DELETE FROM compose WHERE uid=%s", (uid,))
            return self.home(uid)
        if uid != self.owner:
            return self.home(uid)
        if cmd == "/cardorder" and len(args) == 3:
            link = card.create(
                self.db, self.config, source, int(args[0]), args[1], int(args[2])
            )
            return self.api(
                "sendMessage",
                chat_id=uid,
                text=link,
                link_preview_options={"is_disabled": True},
            )
        if cmd == "/receipt" and len(args) == 1:
            return self.receipts(uid, "card_view", args[0])
        if cmd == "/confirmcard" and len(args) == 2:
            card.decide(self.db, uid, args[0], True, args[1])
            return self.show(uid, "رسید تأیید شد و تحویل سرویس در صف قرار گرفت.")
        if cmd == "/plan" and len(args) == 5:
            store.set_plan(self.db, args[0], *map(int, args[1:]))
        elif cmd == "/hide" and len(args) == 1:
            if not self.db.execute(
                "UPDATE plans SET available=false WHERE code=%s RETURNING code",
                (args[0],),
            ).fetchone():
                raise store.Rejected("پلن پیدا نشد.")
        elif (
            cmd == "/dealer"
            and len(args) == 2
            and args[1] in ("on", "off")
            and 0 < int(args[0]) < 2**63
        ):
            store.account(self.db, int(args[0]))
            self.db.execute(
                "UPDATE accounts SET reseller=%s WHERE uid=%s",
                (args[1] == "on", int(args[0])),
            )
        elif cmd == "/grant" and len(args) >= 4 and 0 < int(args[0]) < 2**63:
            store.grant(
                self.db,
                source,
                uid,
                int(args[0]),
                args[1],
                int(args[2]),
                " ".join(args[3:]),
            )
        elif cmd == "/refund" and len(args) == 1:
            return self.confirm_refund(uid, args[0])
        else:
            return self.home(uid)
        self.show(uid, "درخواست ثبت شد.")

    def update(self, event):
        query = event.get("pre_checkout_query")
        if query:
            try:
                if query["from"]["id"] == self.owner:
                    raise store.Rejected("خرید از حساب مالک در دسترس نیست.")
                if not self.config["sales"]:
                    raise store.Rejected("فروش فعلاً بسته است.")
                store.checkout(self.db, query["from"]["id"], query)
            except store.Rejected as error:
                return self.api(
                    "answerPreCheckoutQuery",
                    pre_checkout_query_id=query["id"],
                    ok=False,
                    error_message=str(error),
                )
            return self.api(
                "answerPreCheckoutQuery", pre_checkout_query_id=query["id"], ok=True
            )
        callback = event.get("callback_query", {})
        msg = callback.get("message", {}) if callback else event.get("message", {})
        uid = (callback or msg).get("from", {}).get("id")
        if (
            not uid
            or msg.get("chat", {}).get("type") != "private"
            or msg["chat"]["id"] != uid
        ):
            return
        store.account(self.db, uid)
        source = f"tg:{event['update_id']}:{msg.get('message_id', 0)}:{uid}"
        try:
            if callback:
                try:
                    self.api("answerCallbackQuery", callback_query_id=callback["id"])
                except RemoteError as error:
                    if error.code != 400:
                        raise
                value = callback.get("data", "")
                action = value.partition(":")[0]
                if action in ("buy", "credit", "unit"):
                    source = f"card:{uid}:{msg['message_id']}:{value}"
                # A new plan or wallet card gets a fresh message ID for payment idempotency.
                if msg.get("date") != 0 and action not in (
                    "plan",
                    "account",
                    "card_view",
                ):
                    self.edit_message = msg["message_id"]
                return self.action(uid, value, source)
            if "successful_payment" in msg:
                return store.paid(self.db, uid, msg["successful_payment"], self.owner)
            if "refunded_payment" in msg:
                return store.refunded(
                    self.db, msg["refunded_payment"]["telegram_payment_charge_id"]
                )
            if msg.get("text", "").strip():
                return self.message(uid, msg["text"], source)
        except store.Rejected as error:
            self.show(uid, str(error))
        except (ValueError, OverflowError):
            self.show(uid, "قالب ورودی معتبر نیست. نمونهٔ فرم را بررسی کن.")
        finally:
            self.edit_message = None


def sample_nodes(db, config, rpc):
    def health(item):
        try:
            result = rpc(config, item, "health")
            tunnels = result["tunnels"]
            labels = {"weak": " · افت کیفیت KCP", "down": " · هسته بی‌پاسخ"}
            summary = (
                "، ".join(f"{r['name']} {r['state']}" + labels.get(r.get("path"), "") for r in tunnels)[:1500]
                or "بدون تونل"
            )
            return item, summary, result["slots"]
        except (OSError, RemoteError, http.client.HTTPException):
            return item, "قطع ارتباط", 0

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=len(config["nodes"])
    ) as pool:
        for name, summary, slots in pool.map(health, config["nodes"]):
            with db.transaction():
                old = db.execute(
                    "SELECT summary FROM nodes WHERE name=%s FOR UPDATE", (name,)
                ).fetchone()
                db.execute(
                    """INSERT INTO nodes(name,seen,slots,summary) VALUES (%s,now(),%s,%s) ON CONFLICT(name)
                              DO UPDATE SET seen=now(),slots=excluded.slots,summary=excluded.summary""",
                    (name, slots, summary),
                )
                if (old and old["summary"] != summary) or (
                    not old and summary == "قطع ارتباط"
                ):
                    store.notice(db, config["owner"], f"تغییر وضعیت {name}\n{summary}")


def process_order(db, config, api, rpc, row):
    state, order_id = row["state"], row["id"]
    if state == "refunding":
        try:
            api(
                "refundStarPayment",
                user_id=row["buyer"],
                telegram_payment_charge_id=row["charge"],
            )
        except RemoteError as error:
            if error.code != 400 or "CHARGE_ALREADY_REFUNDED" not in error.reason:
                raise
        store.refunded(db, row["charge"])
        return
    if state == "paid":
        rpc(
            config,
            row["node"],
            "issue",
            order=order_id,
            days=row["days"],
            quota_bytes=row["gib"] * 1024**3,
        )
        new_state, message = (
            "active",
            "سفارش آماده شد. لینک راه‌اندازی یا کد تحویل را از «سفارش‌های من» بردارید.",
        )
    else:
        rpc(config, row["node"], "suspend", order=order_id)
        new_state, message = "refunded", "بازپرداخت ثبت و دسترسی این سفارش بسته شد."
    with db.transaction():
        updated = db.execute(
            """UPDATE orders SET state=%s,attempts=0 WHERE id=%s AND state=%s RETURNING id""",
            (new_state, order_id, state),
        ).fetchone()
        if updated:
            if new_state == "active":
                db.execute(
                    "UPDATE nodes SET slots=greatest(0,slots-1) WHERE name=%s",
                    (row["node"],),
                )
            store.notice(db, row["buyer"], message + "\nپیگیری " + order_id)
            if row["holder"] and row["holder"] != row["buyer"]:
                store.notice(db, row["holder"], message + "\nپیگیری " + order_id)


def review_returns(db, api, owner):
    for (
        row
    ) in db.execute("""SELECT * FROM receipts WHERE status='returning' AND retry<=now()
                             ORDER BY created LIMIT 4""").fetchall():
        try:
            api(
                "refundStarPayment",
                user_id=row["uid"],
                telegram_payment_charge_id=row["charge"],
            )
        except RemoteError as error:
            if "CHARGE_ALREADY_REFUNDED" not in error.reason or error.code != 400:
                permanent = error.code in (400, 403)
                with db.transaction():
                    db.execute(
                        "UPDATE receipts SET status=%s,retry=now()+%s*interval '1 second' WHERE charge=%s AND status='returning'",
                        (
                            "review" if permanent else "returning",
                            max(error.retry, 60),
                            row["charge"],
                        ),
                    )
                    if permanent:
                        store.notice(
                            db,
                            owner,
                            f"بازپرداخت ناموفق · بررسی پرداخت شمارهٔ {row['review_id']}",
                        )
                continue
        with db.transaction():
            store.refunded(db, row["charge"])
            store.notice(
                db, row["uid"], f"بازپرداخت پرداخت شمارهٔ {row['review_id']} ثبت شد."
            )


def maintain(db, config, api, rpc=node):
    if config.get("card_url"):
        card.scan_pending(db, config["owner"])
    review_returns(db, api, config["owner"])
    for row in db.execute("""SELECT * FROM orders WHERE state IN ('paid','refunding','revoke') AND retry<=now()
                             ORDER BY retry,created LIMIT 8""").fetchall():
        try:
            process_order(db, config, api, rpc, row)
        except (RemoteError, OSError, http.client.HTTPException, KeyError) as error:
            wait = max(
                min(300, 2 ** min(row["attempts"] + 1, 9)), getattr(error, "retry", 0)
            )
            with db.transaction():
                db.execute(
                    """UPDATE orders SET retry=now()+%s*interval '1 second',attempts=attempts+1
                              WHERE id=%s AND state=%s""",
                    (wait, row["id"], row["state"]),
                )
                if row["attempts"] == 2:
                    store.notice(
                        db,
                        config["owner"],
                        "سفارش در انتظار رسیدگی است. پیگیری " + row["id"],
                    )
    notices = db.execute(
        "SELECT * FROM notices WHERE retry<=now() ORDER BY id LIMIT 12"
    ).fetchall()
    for msg in notices:
        try:
            send(api, msg["uid"], msg["body"])
        except RemoteError as error:
            if error.code not in (400, 403):
                db.execute(
                    "UPDATE notices SET retry=now()+%s*interval '1 second' WHERE id=%s",
                    (max(30, error.retry), msg["id"]),
                )
                continue
        db.execute("DELETE FROM notices WHERE id=%s", (msg["id"],))


def sync_commands(db, api, owner):
    # The default list is neutral. Only the exact owner chat receives owner commands.
    old = db.execute(
        "SELECT value FROM bot_state WHERE name='command_owner'"
    ).fetchone()
    if old and old["value"] != owner:
        api("deleteMyCommands", scope={"type": "chat", "chat_id": old["value"]})
    for is_owner, scope in (
        (False, {"type": "all_private_chats"}),
        (True, {"type": "chat", "chat_id": owner}),
    ):
        api(
            "setMyCommands",
            scope=scope,
            commands=[
                {"command": name, "description": label}
                for name, label in ui.COMMANDS[is_owner]
            ],
        )
    db.execute(
        """INSERT INTO bot_state(name,value) VALUES ('command_owner',%s)
                  ON CONFLICT(name) DO UPDATE SET value=excluded.value""",
        (owner,),
    )


def housekeeping(config, api, stop):
    next_sample = 0
    commands_synced = False
    next_sync = 0
    while not stop.is_set():
        try:
            with store.connect(config["database"]) as db:
                while not stop.is_set():
                    if not commands_synced and time.monotonic() >= next_sync:
                        try:
                            sync_commands(db, api, config["owner"])
                            commands_synced = True
                        except (RemoteError, OSError, http.client.HTTPException):
                            LOGGER.warning(
                                "Could not register Telegram commands, retrying"
                            )
                            next_sync = time.monotonic() + 60
                    if time.monotonic() >= next_sample:
                        sample_nodes(db, config, node)
                        next_sample = time.monotonic() + 30
                    maintain(db, config, api)
                    stop.wait(2)
        except (OSError, psycopg.Error, http.client.HTTPException):
            LOGGER.warning("Maintenance connection failed, retrying")
            stop.wait(3)


def run(config):
    api = Telegram(config["token"], config.get("telegram_test", False))
    with store.connect(config["database"]) as db:
        if not db.execute("SELECT pg_try_advisory_lock(384731,1) AS ok").fetchone()[
            "ok"
        ]:
            raise SystemExit("Another Paqet Telegram worker owns this database")
        store.initialize(db)
        identity = api("getMe")["id"]
        environment = -identity if config.get("telegram_test") else identity
        db.execute(
            "INSERT INTO bot_state(name,value) VALUES ('bot',%s) ON CONFLICT DO NOTHING",
            (environment,),
        )
        if (
            db.execute("SELECT value FROM bot_state WHERE name='bot'").fetchone()[
                "value"
            ]
            != environment
        ):
            raise SystemExit(
                "Use a separate database for each bot and Telegram environment"
            )
        if api("getWebhookInfo").get("url"):
            raise SystemExit(
                "This bot has an active webhook. Complete the planned handover before polling."
            )
        bot = Bot(config, api, db)
        stop = threading.Event()
        background = threading.Thread(
            target=housekeeping, args=(config, api, stop), daemon=True
        )
        gateway = mini.start(config)
        receipt_portal = card.start(config)
        offset = db.execute("""SELECT value FROM bot_state WHERE name='offset'
                               AND changed>now()-interval '6 days'""").fetchone()
        cursor = offset["value"] if offset else 0
        try:
            # A zero-timeout check confirms Telegram has granted this worker polling access.
            api("getUpdates", offset=cursor, timeout=0, limit=1)
            address = os.environ.get("NOTIFY_SOCKET")
            if address:
                if address.startswith("@"):
                    address = "\0" + address[1:]
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notifier:
                    notifier.sendto(b"READY=1", address)
            background.start()
            while True:
                try:
                    updates = api(
                        "getUpdates",
                        offset=cursor,
                        timeout=20,
                        limit=20,
                        allowed_updates=[
                            "message",
                            "callback_query",
                            "pre_checkout_query",
                        ],
                    )
                    for update in updates:
                        try:
                            bot.update(update)
                        except RemoteError as error:
                            if error.code not in (400, 403):
                                raise
                            LOGGER.warning(
                                "Telegram declined response for update %d",
                                update["update_id"],
                            )
                        cursor = update["update_id"] + 1
                        db.execute(
                            """INSERT INTO bot_state(name,value) VALUES ('offset',%s) ON CONFLICT(name)
                                      DO UPDATE SET value=excluded.value,changed=now()""",
                            (cursor,),
                        )
                except (RemoteError, OSError, http.client.HTTPException) as error:
                    LOGGER.warning(
                        "Telegram unavailable (status %s)",
                        getattr(error, "code", "network"),
                    )
                    time.sleep(max(3, getattr(error, "retry", 0)))
        finally:
            stop.set()
            for server in (gateway, receipt_portal):
                if server:
                    server.shutdown()
                    server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("/etc/paqet-telegram/config.json")
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate configuration and database access",
    )
    options = parser.parse_args()
    settings = config_from(options.config)
    if options.check:
        Telegram(settings["token"])
        with store.connect(settings["database"]) as connection:
            store.initialize(connection)
        print("Configuration and database ready")
    else:
        run(settings)
