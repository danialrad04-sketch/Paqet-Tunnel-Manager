"""Telegram storefront and owner navigation, labels, and button treatments."""

from html import escape

CUSTOMER = frozenset(
    {
        "shop",
        "plan",
        "buy",
        "credit",
        "unit",
        "orders",
        "subs",
        "order",
        "dealer",
        "account",
        "help",
        "terms",
    }
)
ADMIN = frozenset(
    {
        "admin",
        "customers",
        "customer",
        "sale",
        "sales",
        "reviews",
        "review",
        "returnreceipt",
        "card_receipts",
        "card_view",
        "card_reject",
        "refund",
        "refund_preview",
        "manage",
        "plans",
        "plan_admin",
        "toggle_plan",
        "finance",
        "network",
        "prompt",
        "cancel",
    }
)
ICONS = {
    "home": "🏠",
    "help": "📱",
    "shop": "🎮",
    "subs": "🔑",
    "orders": "🧾",
    "account": "👛",
    "support": "💬",
    "dealer": "🤝",
    "terms": "📄",
    "buy": "⭐",
    "credit": "💳",
    "unit": "⚡",
    "admin": "🛠",
    "customers": "👥",
    "sales": "🧾",
    "reviews": "🔎",
    "card_receipts": "💳",
    "manage": "🤝",
    "plans": "📦",
    "network": "🌐",
    "finance": "💰",
    "reply": "✍️",
    "close": "✖️",
    "newticket": "✉️",
    "refund": "↩️",
    "card_reject": "✖️",
    "returnreceipt": "↩️",
}
STYLES = {
    "shop": "primary",
    "network": "primary",
    "buy": "success",
    "unit": "success",
    "newticket": "primary",
    "prompt": "primary",
    "reject": "danger",
    "card_reject": "danger",
    "refund": "danger",
    "returnreceipt": "danger",
}

COMMANDS = {
    False: (
        ("start", "🎮 فروشگاه و اشتراک‌ها"),
        ("support", "💬 پشتیبانی"),
        ("paysupport", "💳 پیگیری پرداخت"),
        ("terms", "📄 شرایط سرویس"),
    ),
    True: (("start", "🛠 داشبورد مالک"), ("support", "💬 صف تیکت‌ها")),
}


PROMPTS = {
    "plan": (
        "تعریف یا ویرایش پلن",
        "کد پلن، روز، حجم GiB، قیمت مشتری و قیمت نماینده را به‌ترتیب وارد کنید.",
        "pro 30 20 100 80",
    ),
    "customer": ("جست‌وجوی مشتری", "شناسهٔ عددی حساب را وارد کنید.", "123456789"),
    "grant": (
        "افزایش اعتبار",
        "شناسهٔ مشتری، کد پلن، تعداد واحد و دلیل را وارد کنید.",
        "123456789 pro 2 هدیه",
    ),
    "dealer": (
        "تغییر نقش نماینده",
        "شناسهٔ مشتری و on برای فعال‌سازی یا off برای لغو را وارد کنید.",
        "123456789 on",
    ),
    "cardorder": (
        "ساخت لینک پرداخت کارت‌به‌کارت",
        "شناسهٔ مشتری، کد پلن و مبلغ به ریال را وارد کنید.",
        "123456789 pro 1200000",
    ),
    "confirmcard": (
        "تأیید واریز",
        "بعد از تطبیق گردش حساب، شمارهٔ پیگیری واقعی را وارد کنید.",
        "12345678",
    ),
}


def button(text, data, *, style=None, icon=None):
    action = data.partition(":")[0]
    icon = ICONS.get(action) if icon is None else icon
    result = {"text": f"{icon} {text}" if icon else text, "callback_data": data}
    if color := style or STYLES.get(action):
        result["style"] = color
    return result


def page_text(text):
    title, newline, details = text.partition("\n")
    return (
        f"<b>{escape(title, quote=False)}</b>" + newline + escape(details, quote=False)
    )


def footer(admin):
    return button("داشبورد مالک", "admin") if admin else button("فروشگاه", "home")


def pager(action, offset, more):
    rows = []
    if offset:
        rows.append(button("قبلی", f"{action}:{max(0, offset - 8)}", icon="◀️"))
    if more:
        rows.append(button("بعدی", f"{action}:{offset + 8}", icon="▶️"))
    return [rows] if rows else []
