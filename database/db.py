import sqlite3
from config import DB_PATH, uz_now, uz_today


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                full_name TEXT,
                username TEXT,
                language TEXT DEFAULT 'uz',
                source TEXT,
                created_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                service_type TEXT,
                modules_text TEXT,
                estimated_price TEXT,
                description TEXT,
                budget TEXT,
                contact TEXT,
                status TEXT DEFAULT 'new',
                assigned_id INTEGER,
                assigned_name TEXT,
                admin_message_id INTEGER,
                created_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS group_members (
                user_id INTEGER PRIMARY KEY,
                name TEXT,
                tomato_count INTEGER DEFAULT 0,
                duel_wins INTEGER DEFAULT 0
            )
        """)
        conn.commit()


def upsert_user(telegram_id: int, full_name: str, username: str | None, source: str | None = None):
    with _connect() as conn:
        row = conn.execute("SELECT telegram_id FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET full_name = ?, username = ? WHERE telegram_id = ?",
                (full_name, username, telegram_id),
            )
        else:
            conn.execute(
                "INSERT INTO users (telegram_id, full_name, username, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (telegram_id, full_name, username, source, uz_now()),
            )
        conn.commit()


def set_user_lang(telegram_id: int, lang: str):
    with _connect() as conn:
        conn.execute("UPDATE users SET language = ? WHERE telegram_id = ?", (lang, telegram_id))
        conn.commit()


def get_user_lang(telegram_id: int) -> str:
    with _connect() as conn:
        row = conn.execute("SELECT language FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone()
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
        cur = conn.execute(
            """INSERT INTO leads
               (user_id, service_type, modules_text, estimated_price, description, budget, contact, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'new', ?)""",
            (user_id, service_type, modules_text, estimated_price, description, budget, contact, uz_now()),
        )
        conn.commit()
        return cur.lastrowid


def set_lead_admin_msg(lead_id: int, message_id: int):
    with _connect() as conn:
        conn.execute("UPDATE leads SET admin_message_id = ? WHERE id = ?", (message_id, lead_id))
        conn.commit()


def get_lead(lead_id: int) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict(row) if row else None


def update_lead_status(lead_id: int, status: str, assigned_id: int | None = None, assigned_name: str | None = None):
    with _connect() as conn:
        if assigned_id is not None:
            conn.execute(
                "UPDATE leads SET status = ?, assigned_id = ?, assigned_name = ? WHERE id = ?",
                (status, assigned_id, assigned_name, lead_id),
            )
        else:
            conn.execute("UPDATE leads SET status = ? WHERE id = ?", (status, lead_id))
        conn.commit()


def get_today_stats() -> dict:
    today = uz_today()
    with _connect() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        new_users = conn.execute(
            "SELECT COUNT(*) FROM users WHERE substr(created_at, 1, 10) = ?", (today,)
        ).fetchone()[0]
        total_leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        today_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE substr(created_at, 1, 10) = ?", (today,)
        ).fetchone()[0]
        won_leads = conn.execute("SELECT COUNT(*) FROM leads WHERE status = 'won'").fetchone()[0]
    return {
        "total_users": total_users,
        "new_users": new_users,
        "total_leads": total_leads,
        "today_leads": today_leads,
        "won_leads": won_leads,
    }


def get_sales_top() -> list[tuple]:
    with _connect() as conn:
        rows = conn.execute("""
            SELECT assigned_name,
                   COUNT(*) AS taken_cnt,
                   SUM(CASE WHEN status = 'won' THEN 1 ELSE 0 END) AS won_cnt
            FROM leads
            WHERE assigned_name IS NOT NULL
            GROUP BY assigned_id, assigned_name
            ORDER BY won_cnt DESC, taken_cnt DESC
            LIMIT 10
        """).fetchall()
        return [(r["assigned_name"], r["taken_cnt"], r["won_cnt"]) for r in rows]


# --- Таблица участников группы и игр ---

def remember_group_member(user_id: int, name: str):
    with _connect() as conn:
        row = conn.execute("SELECT user_id FROM group_members WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            conn.execute("UPDATE group_members SET name = ? WHERE user_id = ?", (name, user_id))
        else:
            conn.execute("INSERT INTO group_members (user_id, name) VALUES (?, ?)", (user_id, name))
        conn.commit()


def get_group_members() -> list[tuple]:
    with _connect() as conn:
        rows = conn.execute("SELECT user_id, name FROM group_members").fetchall()
        return [(r["user_id"], r["name"]) for r in rows]


def inc_tomato(user_id: int, name: str) -> int:
    remember_group_member(user_id, name)
    with _connect() as conn:
        conn.execute(
            "UPDATE group_members SET tomato_count = tomato_count + 1 WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()
        return conn.execute(
            "SELECT tomato_count FROM group_members WHERE user_id = ?", (user_id,)
        ).fetchone()[0]


def get_tomato_top() -> list[tuple]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT name, tomato_count FROM group_members WHERE tomato_count > 0 ORDER BY tomato_count DESC LIMIT 10"
        ).fetchall()
        return [(r["name"], r["tomato_count"]) for r in rows]


def inc_duel_win(user_id: int, name: str) -> int:
    remember_group_member(user_id, name)
    with _connect() as conn:
        conn.execute(
            "UPDATE group_members SET duel_wins = duel_wins + 1 WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()
        return conn.execute(
            "SELECT duel_wins FROM group_members WHERE user_id = ?", (user_id,)
        ).fetchone()[0]


def get_duel_top() -> list[tuple]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT name, duel_wins FROM group_members WHERE duel_wins > 0 ORDER BY duel_wins DESC LIMIT 10"
        ).fetchall()
        return [(r["name"], r["duel_wins"]) for r in rows]

PENDING_STATUSES = ("new", "in_progress", "negotiation")
FINISHED_STATUSES = ("won", "lost")


def get_leads_count(category: str) -> int:
    statuses = PENDING_STATUSES if category == "pending" else FINISHED_STATUSES
    placeholders = ",".join("?" for _ in statuses)
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            f"SELECT COUNT(*) FROM leads WHERE status IN ({placeholders})",
            statuses,
        )
        return cur.fetchone()[0]


def get_leads_by_category(category: str, limit: int = 8, offset: int = 0) -> list[dict]:
    statuses = PENDING_STATUSES if category == "pending" else FINISHED_STATUSES
    placeholders = ",".join("?" for _ in statuses)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            f"""
            SELECT * FROM leads
            WHERE status IN ({placeholders})
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (*statuses, limit, offset),
        )
        return [dict(row) for row in cur.fetchall()]

def get_admin_dashboard() -> dict:
    today = uz_today()
    with _connect() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        today_users = conn.execute(
            "SELECT COUNT(*) FROM users WHERE substr(created_at, 1, 10) = ?", (today,)
        ).fetchone()[0]
        week_users = conn.execute(
            "SELECT COUNT(*) FROM users WHERE date(created_at) >= date(?, '-7 days')", (today,)
        ).fetchone()[0]

        total_leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        today_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE substr(created_at, 1, 10) = ?", (today,)
        ).fetchone()[0]
        pending_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE status IN ('new', 'in_progress', 'negotiation')"
        ).fetchone()[0]
        won_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE status = 'won'"
        ).fetchone()[0]
        lost_leads = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE status = 'lost'"
        ).fetchone()[0]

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
        if lang in ("uz", "ru"):
            rows = conn.execute(
                "SELECT telegram_id FROM users WHERE language = ?", (lang,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT telegram_id FROM users").fetchall()
    return [row["telegram_id"] for row in rows]


def get_all_leads_for_export() -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]