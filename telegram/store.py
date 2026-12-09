"""Transactional Telegram Stars orders, wholesale claims and plan-specific service units."""

import re
import secrets
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


class Rejected(ValueError):
    """A message safe to display to the current user."""


def connect(dsn):
    return psycopg.connect(
        dsn, autocommit=True, row_factory=dict_row, client_encoding="UTF8"
    )


def initialize(db):
    with db.transaction():
        db.execute(Path(__file__).with_name("schema.sql").read_text())
        migration = db.execute(
            "INSERT INTO bot_state(name,value) VALUES ('card_schema',1) "
            "ON CONFLICT DO NOTHING RETURNING value"
        ).fetchone()
        if migration:
            db.execute(
                "ALTER TABLE orders DROP CONSTRAINT orders_channel_check, "
                "ADD CONSTRAINT orders_channel_check CHECK (channel IN ('XTR','unit','IRR'))"
            )
        db.execute(Path(__file__).with_name("card_schema.sql").read_text())


def account(db, uid):
    db.execute("INSERT INTO accounts(uid) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
    return db.execute("SELECT * FROM accounts WHERE uid=%s", (uid,)).fetchone()


def notice(db, uid, body):
    db.execute("INSERT INTO notices(uid,body) VALUES (%s,%s)", (uid, body))


def set_plan(db, code, days, gib, retail, wholesale):
    if not re.fullmatch(r"[a-z0-9-]{1,18}", code) or not (
        1 <= days <= 366 and 1 <= gib <= 1024 and 1 <= wholesale <= retail <= 10000
    ):
        raise Rejected("کد، مدت، حجم یا تعرفهٔ پلن معتبر نیست.")
    db.execute(
        """INSERT INTO plans(code,days,gib,retail,wholesale) VALUES (%s,%s,%s,%s,%s)
                  ON CONFLICT(code) DO UPDATE SET days=excluded.days,gib=excluded.gib,
                  retail=excluded.retail,wholesale=excluded.wholesale,available=true,version=plans.version+1
                  WHERE (plans.days,plans.gib,plans.retail,plans.wholesale,plans.available) IS DISTINCT FROM
                        (excluded.days,excluded.gib,excluded.retail,excluded.wholesale,true)""",
        (code, days, gib, retail, wholesale),
    )


def grant(db, source, actor, uid, code, qty, reason):
    if not 1 <= qty <= 1000 or uid <= 0 or not 1 <= len(reason) <= 150:
        raise Rejected("تعداد، کاربر یا دلیل تخصیص معتبر نیست.")
    if not db.execute(
        "SELECT 1 FROM plans WHERE code=%s AND available", (code,)
    ).fetchone():
        raise Rejected("پلن فعال پیدا نشد.")
    with db.transaction():
        account(db, uid)
        added = db.execute(
            """INSERT INTO units(ref,uid,code,delta,actor,reason) VALUES (%s,%s,%s,%s,%s,%s)
                              ON CONFLICT DO NOTHING RETURNING ref""",
            (source, uid, code, qty, actor, reason),
        ).fetchone()
        if added:
            notice(db, uid, f"{qty} واحد پلن {code} به حساب شما اضافه شد.")


def reserve_slot(db, node):
    row = db.execute(
        """SELECT slots FROM nodes WHERE name=%s AND seen > now()-interval '90 seconds'
                        FOR UPDATE""",
        (node,),
    ).fetchone()
    waiting = db.execute(
        """SELECT count(*) AS n FROM orders WHERE node=%s AND
                         (state IN ('paid','credit') OR (state='checkout' AND reserved_until>now()))""",
        (node,),
    ).fetchone()["n"]
    if not row or row["slots"] <= waiting:
        raise Rejected(
            "ظرفیت تأییدشده برای این ورودی در دسترس نیست. کمی بعد دوباره امتحان کنید."
        )


def quote(db, source, uid, code, node, channel, *, prepaid=False):
    with db.transaction():
        user = db.execute(
            "SELECT reseller FROM accounts WHERE uid=%s FOR UPDATE", (uid,)
        ).fetchone()
        existing = db.execute(
            "SELECT * FROM orders WHERE source=%s AND buyer=%s", (source, uid)
        ).fetchone()
        if existing:
            return existing
        if channel == "unit":
            redeemed = db.execute(
                """SELECT o.* FROM redemptions r JOIN orders o ON o.id=r.order_id
                                     WHERE r.source=%s AND o.buyer=%s""",
                (source, uid),
            ).fetchone()
            if redeemed:
                return redeemed
            credit = db.execute(
                """SELECT id FROM orders WHERE buyer=%s AND code=%s AND state='credit'
                                   ORDER BY created,id LIMIT 1 FOR UPDATE""",
                (uid, code),
            ).fetchone()
            if credit:
                db.execute(
                    "INSERT INTO redemptions(source,order_id) VALUES (%s,%s)",
                    (source, credit["id"]),
                )
                return db.execute(
                    "UPDATE orders SET state='paid',retry=now() WHERE id=%s RETURNING *",
                    (credit["id"],),
                ).fetchone()
        plan = db.execute(
            "SELECT * FROM plans WHERE code=%s AND available", (code,)
        ).fetchone()
        if not plan:
            raise Rejected("این پلن برای خرید فعال نیست.")
        reserve_slot(db, node)
        order = secrets.token_hex(16)
        reseller = user["reseller"]
        price = plan["wholesale"] if reseller else plan["retail"]
        if channel == "unit":
            balance = db.execute(
                "SELECT coalesce(sum(delta),0) AS n FROM units WHERE uid=%s AND code=%s",
                (uid, code),
            ).fetchone()["n"]
            if balance < 1:
                raise Rejected("موجودی این پلن کافی نیست.")
            db.execute(
                "INSERT INTO units(ref,uid,code,delta,actor,reason) VALUES (%s,%s,%s,-1,%s,'purchase')",
                (order, uid, code, uid),
            )
        return db.execute(
            """INSERT INTO orders(id,source,buyer,holder,node,code,version,days,gib,price,
                          channel,reseller,state,claim,prepaid) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                          RETURNING *""",
            (
                order,
                source,
                uid,
                None if reseller else uid,
                node,
                code,
                plan["version"],
                plan["days"],
                plan["gib"],
                price if channel == "XTR" else 1,
                channel,
                reseller,
                "invoice" if channel == "XTR" else "paid",
                secrets.token_urlsafe(24) if reseller else None,
                prepaid,
            ),
        ).fetchone()


def matches(order, uid, payload):
    return (
        order
        and order["channel"] == payload.get("currency") == "XTR"
        and order["buyer"] == uid
        and order["price"] == payload.get("total_amount")
    )


def checkout(db, uid, query):
    with db.transaction():
        order = db.execute(
            """SELECT * FROM orders WHERE id=%s AND created>now()-interval '15 minutes'
                              FOR UPDATE""",
            (query["invoice_payload"],),
        ).fetchone()
        if not matches(order, uid, query):
            raise Rejected("فاکتور معتبر نیست. از فروشگاه فاکتور تازه بگیرید.")
        if order["state"] == "checkout" and order["checkout_id"] == query["id"]:
            return
        if order["state"] != "invoice":
            raise Rejected("این فاکتور قبلاً بررسی شده است.")
        plan = db.execute(
            "SELECT available,version FROM plans WHERE code=%s", (order["code"],)
        ).fetchone()
        user = db.execute(
            "SELECT reseller FROM accounts WHERE uid=%s", (uid,)
        ).fetchone()
        if (
            not plan["available"]
            or plan["version"] != order["version"]
            or user["reseller"] != order["reseller"]
        ):
            raise Rejected("تعرفه تغییر کرده است. فاکتور تازه بگیرید.")
        reserve_slot(db, order["node"])
        db.execute(
            """UPDATE orders SET state='checkout',checkout_id=%s,reserved_until=now()+interval '15 minutes'
                      WHERE id=%s""",
            (query["id"], order["id"]),
        )


def paid(db, uid, payload, owner):
    charge = payload["telegram_payment_charge_id"]
    with db.transaction():
        inserted = db.execute(
            """INSERT INTO receipts(charge,uid,payload,currency,amount,status)
                              VALUES (%s,%s,%s,%s,%s,'review') ON CONFLICT DO NOTHING RETURNING charge""",
            (
                charge,
                uid,
                payload["invoice_payload"],
                payload["currency"],
                payload["total_amount"],
            ),
        ).fetchone()
        if not inserted:
            return
        order = db.execute(
            "SELECT * FROM orders WHERE id=%s FOR UPDATE", (payload["invoice_payload"],)
        ).fetchone()
        if db.execute(
            "SELECT 1 FROM refund_events WHERE charge=%s", (charge,)
        ).fetchone():
            db.execute(
                "UPDATE receipts SET status='refunded' WHERE charge=%s", (charge,)
            )
            if matches(order, uid, payload) and order["state"] == "checkout":
                db.execute(
                    "UPDATE orders SET state='refunded',charge=%s WHERE id=%s",
                    (charge, order["id"]),
                )
            return
        if not matches(order, uid, payload) or order["state"] != "checkout":
            notice(db, owner, f"یک پرداخت نیاز به تطبیق دارد. مرجع پرداخت: {charge}")
            notice(
                db, uid, "پرداخت دریافت شد و برای بررسی به مدیر ارجاع شد. /paysupport"
            )
            return
        db.execute("UPDATE receipts SET status='accepted' WHERE charge=%s", (charge,))
        db.execute(
            "UPDATE orders SET state=%s,charge=%s WHERE id=%s",
            ("credit" if order["prepaid"] else "paid", charge, order["id"]),
        )
        if order["prepaid"]:
            notice(
                db,
                uid,
                f"یک واحد {order['code']} به اعتبار حساب شما اضافه شد. از بخش حساب آن را فعال کنید.",
            )


def claim(db, uid, token):
    with db.transaction():
        row = db.execute(
            "SELECT * FROM orders WHERE claim=%s AND state='active' FOR UPDATE",
            (token,),
        ).fetchone()
        if not row or row["holder"] not in (None, uid):
            raise Rejected("کد تحویل معتبر نیست یا قبلاً استفاده شده است.")
        db.execute("UPDATE orders SET holder=%s WHERE id=%s", (uid, row["id"]))
        return row["id"]


def refund(db, order_id):
    row = db.execute(
        """UPDATE orders SET state='refunding',retry=now(),attempts=0 WHERE id=%s
                        AND channel='XTR' AND state IN ('credit','paid','active') RETURNING id""",
        (order_id,),
    ).fetchone()
    if not row:
        raise Rejected("سفارش قابل بازپرداخت پیدا نشد.")


def refunded(db, charge):
    with db.transaction():
        db.execute(
            "INSERT INTO refund_events(charge) VALUES (%s) ON CONFLICT DO NOTHING",
            (charge,),
        )
        db.execute("UPDATE receipts SET status='refunded' WHERE charge=%s", (charge,))
        db.execute(
            """UPDATE orders SET state='revoke',retry=now(),attempts=0 WHERE charge=%s
                      AND state IN ('credit','paid','active','refunding')""",
            (charge,),
        )


def ticket_message(db, uid, owner, body, source):
    with db.transaction():
        draft = db.execute(
            "DELETE FROM compose WHERE uid=%s RETURNING ticket", (uid,)
        ).fetchone()
        if not draft:
            return False
        if not 1 <= len(body) <= 1500:
            raise Rejected("متن تیکت باید بین ۱ تا ۱۵۰۰ نویسه باشد.")
        if draft["ticket"]:
            ticket = db.execute(
                "SELECT id,uid FROM tickets WHERE id=%s AND NOT closed FOR UPDATE",
                (draft["ticket"],),
            ).fetchone()
            if not ticket or uid not in (owner, ticket["uid"]):
                raise Rejected("تیکت برای پاسخ در دسترس نیست.")
        else:
            ticket = db.execute(
                "INSERT INTO tickets(uid) VALUES (%s) RETURNING id,uid", (uid,)
            ).fetchone()
        db.execute(
            "INSERT INTO ticket_messages(source,ticket,sender,body) VALUES (%s,%s,%s,%s)",
            (source, ticket["id"], uid, body),
        )
        recipient = ticket["uid"] if uid == owner else owner
        notice(
            db,
            recipient,
            f"پیام تازه برای تیکت {ticket['id']} ثبت شد. از بخش پشتیبانی آن را باز کنید.",
        )
        return True
