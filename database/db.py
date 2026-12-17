import psycopg2
from psycopg2.extras import RealDictCursor
from config import DATABASE_URL, uz_now, uz_today


def _connect():
    return psycopg2.connect(
        DATABASE_URL,
        cursor_factory=RealDictCursor,
        sslmode="require",
    )


def init_db():
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id BIGINT PRIMARY KEY,
                    full_name TEXT,
                    username TEXT,
                    language TEXT DEFAULT 'uz',
                    source TEXT,
                    created_at TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS leads (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    service_type TEXT,
                    modules_text TEXT,
                    estimated_price TEXT,
                    description TEXT,
                    budget TEXT,
                    contact TEXT,
                    status TEXT DEFAULT 'new',
                    assigned_id BIGINT,
                    assigned_name TEXT,
                    admin_message_id BIGINT,
                    created_at TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS group_members (
                    user_id BIGINT PRIMARY KEY,
                    name TEXT,
                    tomato_count INTEGER DEFAULT 0,
                    duel_wins INTEGER DEFAULT 0
                )
            """)
        conn.commit()


def upsert_user(telegram_id: int, full_name: str, username: str | None, source: str | None = None):
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT telegram_id FROM users WHERE telegram_id = %s", (telegram_id,))
            if cur.fetchone():
                cur.execute(
                    "UPDATE users SET full_name = %s, username = %s WHERE telegram_id = %s",
                    (full_name, username, telegram_id),
                )
            else:
                cur.execute(
                    "INSERT INTO users (telegram_id, full_name, username, source, created_at) VALUES (%s, %s, %s, %s, %s)",
                    (telegram_id, full_name, username, source, uz_now()),
                )
        conn.commit()


def set_user_lang(telegram_id: int, lang: str):
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE users SET language = %s WHERE telegram_id = %s", (lang, telegram_id))
        conn.commit()


def get_user_lang(telegram_id: int) -> str:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT language FROM users WHERE telegram_id = %s", (telegram_id,))
            row = cur.fetchone()
            return row["language"] if row and row["language"] in ("uz", "ru") else "uz"


def create_lead(
    user_id: int,
    service_type: str,
    modules_text: str,
    estimated_price: str,
    description: str,
    budget: str,
    contact: str,
) -> int:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO leads
                   (user_id, service_type, modules_text, estimated_price, description, budget, contact, status, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'new', %s)
                   RETURNING id""",
                (user_id, service_type, modules_text, estimated_price, description, budget, contact, uz_now()),
            )
            lead_id = cur.fetchone()["id"]
        conn.commit()
        return lead_id


def set_lead_admin_msg(lead_id: int, message_id: int):
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE leads SET admin_message_id = %s WHERE id = %s", (message_id, lead_id))
        conn.commit()


def get_lead(lead_id: int) -> dict | None:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM leads WHERE id = %s", (lead_id,))
            row = cur.fetchone()
            return dict(row) if row else None


def update_lead_status(lead_id: int, status: str, assigned_id: int | None = None, assigned_name: str | None = None):
    with _connect() as conn:
        with conn.cursor() as cur:
            if assigned_id is not None:
                cur.execute(
                    "UPDATE leads SET status = %s, assigned_id = %s, assigned_name = %s WHERE id = %s",
                    (status, assigned_id, assigned_name, lead_id),
                )
            else:
                cur.execute("UPDATE leads SET status = %s WHERE id = %s", (status, lead_id))
        conn.commit()


def get_today_stats() -> dict:
    today = uz_today()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM users")
            total_users = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE LEFT(created_at, 10) = %s", (today,))
            new_users = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads")
            total_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE LEFT(created_at, 10) = %s", (today,))
            today_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'won'")
            won_leads = cur.fetchone()["cnt"]

    return {
        "total_users": total_users,
        "new_users": new_users,
        "total_leads": total_leads,
        "today_leads": today_leads,
        "won_leads": won_leads,
    }


def get_sales_top() -> list[tuple]:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT assigned_name,
                       COUNT(*) AS taken_cnt,
                       SUM(CASE WHEN status = 'won' THEN 1 ELSE 0 END) AS won_cnt
                FROM leads
                WHERE assigned_name IS NOT NULL
                GROUP BY assigned_id, assigned_name
                ORDER BY won_cnt DESC, taken_cnt DESC
                LIMIT 10
            """)
            rows = cur.fetchall()
            return [(r["assigned_name"], r["taken_cnt"], r["won_cnt"]) for r in rows]


# --- Таблица участников группы и игр ---

def remember_group_member(user_id: int, name: str):
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM group_members WHERE user_id = %s", (user_id,))
            if cur.fetchone():
                cur.execute("UPDATE group_members SET name = %s WHERE user_id = %s", (name, user_id))
            else:
                cur.execute("INSERT INTO group_members (user_id, name) VALUES (%s, %s)", (user_id, name))
        conn.commit()


def get_group_members() -> list[tuple]:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id, name FROM group_members")
            rows = cur.fetchall()
            return [(r["user_id"], r["name"]) for r in rows]


def inc_tomato(user_id: int, name: str) -> int:
    remember_group_member(user_id, name)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE group_members SET tomato_count = tomato_count + 1 WHERE user_id = %s RETURNING tomato_count",
                (user_id,),
            )
            cnt = cur.fetchone()["tomato_count"]
        conn.commit()
        return cnt


def get_tomato_top() -> list[tuple]:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name, tomato_count FROM group_members WHERE tomato_count > 0 ORDER BY tomato_count DESC LIMIT 10"
            )
            rows = cur.fetchall()
            return [(r["name"], r["tomato_count"]) for r in rows]


def inc_duel_win(user_id: int, name: str) -> int:
    remember_group_member(user_id, name)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE group_members SET duel_wins = duel_wins + 1 WHERE user_id = %s RETURNING duel_wins",
                (user_id,),
            )
            wins = cur.fetchone()["duel_wins"]
        conn.commit()
        return wins


def get_duel_top() -> list[tuple]:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name, duel_wins FROM group_members WHERE duel_wins > 0 ORDER BY duel_wins DESC LIMIT 10"
            )
            rows = cur.fetchall()
            return [(r["name"], r["duel_wins"]) for r in rows]


# --- Админ-панель и заказы ---

PENDING_STATUSES = ("new", "in_progress", "negotiation")
FINISHED_STATUSES = ("won", "lost")


def get_leads_count(category: str) -> int:
    statuses = PENDING_STATUSES if category == "pending" else FINISHED_STATUSES
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM leads WHERE status = ANY(%s)",
                (list(statuses),),
            )
            return cur.fetchone()["cnt"]


def get_leads_by_category(category: str, limit: int = 8, offset: int = 0) -> list[dict]:
    statuses = PENDING_STATUSES if category == "pending" else FINISHED_STATUSES
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM leads
                WHERE status = ANY(%s)
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                (list(statuses), limit, offset),
            )
            return [dict(row) for row in cur.fetchall()]


def get_admin_dashboard() -> dict:
    today = uz_today()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM users")
            total_users = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE LEFT(created_at, 10) = %s", (today,))
            today_users = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE LEFT(created_at, 10) >= TO_CHAR(%s::date - INTERVAL '7 days', 'YYYY-MM-DD')",
                (today,),
            )
            week_users = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads")
            total_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE LEFT(created_at, 10) = %s", (today,))
            today_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status IN ('new', 'in_progress', 'negotiation')")
            pending_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'won'")
            won_leads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM leads WHERE status = 'lost'")
            lost_leads = cur.fetchone()["cnt"]

    conversion = round((total_leads / total_users) * 100, 1) if total_users else 0.0
    return {
        "total_users": total_users,
        "today_users": today_users,
        "week_users": week_users,
        "total_leads": total_leads,
        "today_leads": today_leads,
        "pending_leads": pending_leads,
        "won_leads": won_leads,
        "lost_leads": lost_leads,
        "conversion": conversion,
    }


def get_users_for_broadcast(lang: str = "all") -> list[int]:
    with _connect() as conn:
        with conn.cursor() as cur:
            if lang in ("uz", "ru"):
                cur.execute("SELECT telegram_id FROM users WHERE language = %s", (lang,))
            else:
                cur.execute("SELECT telegram_id FROM users")
            return [row["telegram_id"] for row in cur.fetchall()]


def get_all_leads_for_export() -> list[dict]:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM leads ORDER BY id DESC")
            return [dict(r) for r in cur.fetchall()]