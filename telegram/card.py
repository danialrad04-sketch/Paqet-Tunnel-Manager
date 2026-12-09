"""Independent card-transfer receipt intake with OCR and owner reconciliation."""

import hashlib
import hmac
import html
import io
import re
import secrets
import subprocess
import threading
import unicodedata
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import store
from psycopg.types.json import Jsonb

MAX_IMAGE = 4 * 1024**2
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يكة", "01234567890123456789یکه")
NUMBER = r"[0-9][0-9 ,٬،٫]*"
AMOUNT = re.compile(
    r"(?:مبلغ(?:\s+(?:تراکنش|انتقال|واریز))?|amount)\s*[:=]?\s*("
    + NUMBER
    + r")\s*(ریال|تومان|irr|irt)",
    re.IGNORECASE,
)
REFERENCE = re.compile(
    r"(?:شماره\s*(?:پیگیری|مرجع)|کد\s*(?:پیگیری|رهگیری)|tracking(?:\s+number)?|reference)\s*[:=]?\s*([0-9]{5,24})(?![0-9])",
    re.IGNORECASE,
)
DATE = re.compile(
    r"(?:تاریخ(?:\s+تراکنش)?|date)\s*[:=]?\s*([0-9]{4}[/.-][0-9]{1,2}[/.-][0-9]{1,2})",
    re.IGNORECASE,
)
DESTINATION = re.compile(
    r"(?:کارت\s*مقصد|مقصد|destination)\s*[:=]?\s*([0-9* xX-]{4,29})", re.IGNORECASE
)


def fields(text):
    text = unicodedata.normalize("NFKC", text).translate(DIGITS)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    amounts = set()
    for number, unit in AMOUNT.findall(text):
        groups = re.split(r"[,٬، \u00a0]+", number.strip())
        if not (
            all(x.isdecimal() for x in groups)
            and (len(groups) == 1 or all(len(x) == 3 for x in groups[1:]))
        ):
            continue
        value = int("".join(groups)) * (10 if unit.lower() in ("تومان", "irt") else 1)
        if 0 < value <= 10**12:
            amounts.add(value)
    refs = set(REFERENCE.findall(text))
    dates = set(DATE.findall(text))
    cards = {
        r[-4:]
        for raw in DESTINATION.findall(text)
        if len(r := re.sub(r"\D", "", raw)) in (4, 16)
    }
    return {
        name: next(iter(values)) if len(values) == 1 else None
        for name, values in (
            ("amount", amounts),
            ("ref", refs),
            ("date", dates),
            ("last4", cards),
        )
    }


def normalize_image(raw):
    from PIL import Image, ImageOps

    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as img:
            return reencode(img, ImageOps)


def reencode(img, image_ops):
    if img.width * img.height > 16_000_000 or getattr(img, "is_animated", False):
        raise ValueError("unsupported image")
    img = image_ops.exif_transpose(img).convert("RGB")
    img.thumbnail((2200, 2200))
    result = io.BytesIO()
    img.save(result, "JPEG", quality=88)

    return result.getvalue()


def scan(image):
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "fas+eng", "--psm", "11"],
            input=image,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=16,
            check=True,
        )
        return fields(result.stdout.decode("utf-8", errors="replace"))
    except (OSError, subprocess.SubprocessError):
        return {"error": True}


def configured(config):
    url = urlsplit(config.get("card_url", ""))
    card = config.get("card_number", "")
    if not url.scheme and not card:
        return None
    if (
        url.scheme != "https"
        or not url.hostname
        or url.path
        or url.query
        or url.fragment
        or url.username
        or url.password
        or not re.fullmatch(r"[0-9]{16}", card)
    ):
        raise ValueError(
            "Configure a dedicated HTTPS card_url and a 16-digit card_number"
        )
    if url.netloc == urlsplit(config.get("mini_url", "")).netloc:
        raise ValueError("Use a separate origin for the receipt portal")
    return url


def create(db, config, source, buyer, code, amount):
    if (
        not configured(config)
        or not 0 < buyer < 2**63
        or not 0 < amount <= 2_000_000_000
    ):
        raise store.Rejected("تنظیمات کارت، شناسهٔ مشتری یا مبلغ ریالی معتبر نیست.")
    # A stable token makes replay of an owner command return the original link.
    digest_key = config["token"].encode()
    token = hmac.digest(digest_key, ("receipt:" + source).encode(), "sha256").hex()
    with db.transaction():
        store.account(db, buyer)
        plan = db.execute(
            "SELECT * FROM plans WHERE code=%s AND available", (code,)
        ).fetchone()
        if not plan:
            raise store.Rejected("پلن فعال پیدا نشد.")
        db.execute(
            """INSERT INTO card_payments(id,source,token_hash,buyer,node,code,version,days,gib,amount,destination)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(source) DO NOTHING""",
            (
                secrets.token_hex(16),
                source,
                hashlib.sha256(token.encode()).hexdigest(),
                buyer,
                config["ingress"],
                code,
                plan["version"],
                plan["days"],
                plan["gib"],
                amount,
                config["card_number"],
            ),
        )
    return config["card_url"] + "/receipt/" + token


def upload(db, token_hash, raw):
    from psycopg.errors import UniqueViolation

    if not db.execute(
        "SELECT 1 FROM card_payments WHERE token_hash=%s AND state='waiting' AND expires>now()",
        (token_hash,),
    ).fetchone():
        return False
    image = normalize_image(raw)
    try:
        row = db.execute(
            """UPDATE card_payments SET image=%s,digest=%s,state='scanning'
                            WHERE token_hash=%s AND state='waiting' AND expires>now() RETURNING id""",
            (image, hashlib.sha256(image).hexdigest(), token_hash),
        ).fetchone()
    except UniqueViolation:
        return False
    return bool(row)


def scan_pending(db, owner, reader=scan):
    row = db.execute(
        "SELECT id,image FROM card_payments WHERE state='scanning' ORDER BY created LIMIT 1"
    ).fetchone()
    if row:
        result = reader(row["image"])
        with db.transaction():
            updated = db.execute(
                """UPDATE card_payments SET details=%s,state='review' WHERE id=%s
                                    AND state='scanning' RETURNING id""",
                (Jsonb(result), row["id"]),
            ).fetchone()
            if updated:
                store.notice(
                    db, owner, f"رسید کارت‌به‌کارت آمادهٔ بررسی است. /receipt {row['id']}"
                )


def decide(db, owner, payment, accept, reference=None):
    from psycopg.errors import UniqueViolation

    try:
        with db.transaction():
            row = db.execute(
                "SELECT * FROM card_payments WHERE id=%s AND state='review' FOR UPDATE",
                (payment,),
            ).fetchone()
            if not row:
                raise store.Rejected("رسید قبلاً بررسی شده یا هنوز آماده نیست.")
            if accept:
                reference = (reference or "").translate(DIGITS)
                if not re.fullmatch("[0-9]{5,24}", reference):
                    raise store.Rejected(
                        "شمارهٔ پیگیری را از حساب بانکی بررسی و وارد کنید."
                    )
                # Persist the bank reference and the fulfillment job in the same transaction.
                db.execute(
                    """INSERT INTO orders(id,source,buyer,holder,node,code,version,days,gib,price,channel,reseller,state)
                              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'IRR',false,'paid')""",
                    (
                        row["id"],
                        "card:" + row["id"],
                        row["buyer"],
                        row["buyer"],
                        row["node"],
                        row["code"],
                        row["version"],
                        row["days"],
                        row["gib"],
                        row["amount"],
                    ),
                )
            db.execute(
                """UPDATE card_payments SET state=%s,decided=now(),decided_by=%s,bank_ref=%s,image=NULL
                          WHERE id=%s""",
                (
                    "approved" if accept else "rejected",
                    owner,
                    reference if accept else None,
                    payment,
                ),
            )
            store.notice(
                db,
                row["buyer"],
                f"رسید {'تأیید' if accept else 'رد'} شد. پیگیری {payment}",
            )
    except UniqueViolation:
        raise store.Rejected(
            "این شمارهٔ پیگیری قبلاً برای رسید دیگری تأیید شده است."
        ) from None


JS = """document.querySelector('form')?.addEventListener('submit',async e=>{
e.preventDefault(); const f=document.querySelector('input').files[0], b=document.querySelector('button');
if(!f)return; b.disabled=true;
try {const r=await fetch(location.pathname,{method:'POST',body:f,headers:{'Content-Type':'application/octet-stream'}});
document.querySelector('#status').textContent=await r.text();}
catch{document.querySelector('#status').textContent='خطا در ارسال. دوباره امتحان کنید.';}
finally{b.disabled=false;}
});""".encode()


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body, mime="text/plain; charset=utf-8"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def valid_path(self):
        self.connection.settimeout(8)
        return self.headers.get("Host") == self.server.origin.netloc and re.fullmatch(
            r"/receipt/([a-f0-9]{64})", self.path
        )

    def do_GET(self):
        match = self.valid_path()
        if (
            self.headers.get("Host") == self.server.origin.netloc
            and self.path == "/receipt.js"
        ):
            return self.reply(200, JS, "text/javascript")
        if not match:
            return self.reply(404, "پیوند رسید معتبر نیست.")
        with store.connect(self.server.config["database"]) as db:
            row = db.execute(
                """SELECT amount,code,destination,state,expires>now() AS valid FROM card_payments
                                WHERE token_hash=%s""",
                (hashlib.sha256(match[1].encode()).hexdigest(),),
            ).fetchone()
        if not row:
            return self.reply(404, "پیوند رسید معتبر نیست.")
        status = {
            "scanning": "در حال خواندن رسید",
            "review": "در انتظار بررسی",
            "approved": "تأیید شد",
            "rejected": "رد شد",
        }
        if row["state"] != "waiting":
            return self.reply(200, status[row["state"]])
        if not row["valid"]:
            return self.reply(410, "مهلت این سفارش تمام شده است.")
        card = " ".join(row["destination"][i : i + 4] for i in range(0, 16, 4))
        return self.reply(
            200,
            f"""<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ارسال رسید</title>
<style>body{{font:1rem system-ui;max-width:36rem;margin:10vh auto;padding:1.2rem;background:#111827;color:#fff}}
form{{display:grid;gap:1rem}}button{{padding:.8rem;background:#a5f3fc;color:#102030;cursor:pointer;border:0;border-radius:.5rem}}</style>
<h1>رسید کارت‌به‌کارت</h1><p>پلن {html.escape(row["code"])} · {row["amount"]:,} ریال</p>
<p>کارت مقصد <bdi>{card}</bdi></p><form><label for="photo">عکس رسید تا ۴ مگابایت</label>
<input id="photo" type="file" accept="image/jpeg,image/png,image/webp" required><button>ارسال رسید</button></form>
<p id="status" role="status"></p><script src="/receipt.js" defer></script></html>""",
            "text/html; charset=utf-8",
        )

    def do_POST(self):
        from PIL import Image

        match = self.valid_path()
        if (
            not match
            or self.headers.get("Origin") != "https://" + self.server.origin.netloc
        ):
            return self.reply(403, "درخواست معتبر نیست.")
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if (
                len(lengths) != 1
                or self.headers.get("Transfer-Encoding")
                or self.headers.get_content_type() != "application/octet-stream"
                or not 1 <= int(lengths[0]) <= MAX_IMAGE
            ):
                raise ValueError()
            raw = self.rfile.read(int(lengths[0]))
            if len(raw) != int(lengths[0]):
                raise ValueError()
            with store.connect(self.server.config["database"]) as db:
                accepted = upload(
                    db, hashlib.sha256(match[1].encode()).hexdigest(), raw
                )
        except (
            ValueError,
            OSError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            return self.reply(
                400, "یک عکس سالم JPEG، PNG یا WebP تا ۴ مگابایت بفرستید."
            )
        return self.reply(
            200 if accepted else 409,
            "رسید ثبت شد و در انتظار بررسی است."
            if accepted
            else "این رسید تکراری است یا سفارش دیگر در انتظار ارسال رسید نیست.",
        )


def start(config):
    origin = configured(config)
    if origin is None:
        return None
    server = ThreadingHTTPServer(("127.0.0.1", config.get("card_port", 8789)), Portal)
    server.origin, server.config = origin, config
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
