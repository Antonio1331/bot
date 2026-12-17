import os
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
GAMES_GROUP_ID = int(os.getenv("GAMES_GROUP_ID", "-1005794904247"))   # старая группа (игры)
ORDERS_GROUP_ID = int(os.getenv("ORDERS_GROUP_ID", "-1005317268477")) # новая группа (заказы)
ADMIN_IDS = [
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
]
DATABASE_URL = os.getenv("DATABASE_URL")

MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "@lead_digital")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/lead_digital")
INSTAGRAM_URL = os.getenv("INSTAGRAM_URL", "https://instagram.com/lead_digital")
DB_PATH = "lead_digital.db"

# Базовые пакеты и сроки (в UZS)
BASE_SERVICES = {
    "tg_bot": {"price": 300_000, "days_uz": "1–3 kun", "days_ru": "1–3 дня"},
    "website": {"price": 800_000, "days_uz": "2–4 kun", "days_ru": "2–4 дня"},
    "combo": {"price": 1_200_000, "days_uz": "3–5 kun", "days_ru": "3–5 дней"},
}

# Доп. модули для калькулятора (в UZS)
CALC_MODULES = {
    "catalog": 150_000,
    "payment": 300_000,
    "admin": 100_000,
    "crm": 250_000,
    "multilang": 100_000,
}

UZ_TZ = timezone(timedelta(hours=5))


def fmt_price(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


def uz_now() -> str:
    return datetime.now(UZ_TZ).strftime("%Y-%m-%d %H:%M:%S")


def uz_today() -> str:
    return datetime.now(UZ_TZ).strftime("%Y-%m-%d")