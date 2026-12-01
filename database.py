"""SQLite database layer for the Telegram Super Bot.

All functions are synchronous and thread-safe (single lock + one
connection per call). Call them from async handlers via
``asyncio.to_thread`` so the event loop is never blocked.
"""
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from config import DB_PATH

_LOCK = threading.RLock()  # re-entrant: ad helpers call each other (e.g. record_ad_view -> get_ad_setting) while holding the lock


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    """Create the database file and every table on first launch."""
    with _LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id   INTEGER PRIMARY KEY,
                    username  TEXT,
                    full_name TEXT,
                    language  TEXT NOT NULL DEFAULT 'en',
                    is_banned INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    settings TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS usage_stats (
                    id      INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    tool_id TEXT NOT NULL,
                    used_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_usage_user ON usage_stats(user_id);
                CREATE INDEX IF NOT EXISTS idx_usage_tool ON usage_stats(tool_id);
                CREATE INDEX IF NOT EXISTS idx_usage_time ON usage_stats(used_at);

                CREATE TABLE IF NOT EXISTS banned_users (
                    user_id   INTEGER PRIMARY KEY,
                    reason    TEXT,
                    banned_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admin_settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS group_settings (
                    chat_id      INTEGER PRIMARY KEY,
                    welcome_text TEXT DEFAULT '',
                    goodbye_text TEXT DEFAULT '',
                    block_links  INTEGER NOT NULL DEFAULT 0,
                    anti_spam    INTEGER NOT NULL DEFAULT 0,
                    rules_text   TEXT DEFAULT '',
                    word_filters TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS auto_replies (
                    chat_id INTEGER NOT NULL,
                    trigger TEXT NOT NULL,
                    reply   TEXT NOT NULL,
                    PRIMARY KEY (chat_id, trigger)
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id    INTEGER NOT NULL,
                    title      TEXT NOT NULL,
                    content    TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_notes_user ON notes(user_id);

                CREATE TABLE IF NOT EXISTS todos (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id    INTEGER NOT NULL,
                    text       TEXT NOT NULL,
                    done       INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_todos_user ON todos(user_id);

                CREATE TABLE IF NOT EXISTS reminders (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id   INTEGER NOT NULL,
                    text      TEXT NOT NULL,
                    remind_at INTEGER NOT NULL,
                    done      INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(remind_at, done);

                CREATE TABLE IF NOT EXISTS error_logs (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    error      TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS advertisements (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    title         TEXT NOT NULL,
                    description   TEXT NOT NULL DEFAULT '',
                    button_text   TEXT NOT NULL DEFAULT '',
                    url           TEXT NOT NULL,
                    advertiser_id INTEGER,
                    status        TEXT NOT NULL DEFAULT 'active'
                                  CHECK (status IN ('active', 'inactive')),
                    priority      INTEGER NOT NULL DEFAULT 0,
                    price         REAL NOT NULL DEFAULT 0,
                    daily_limit   INTEGER,
                    total_limit   INTEGER,
                    start_date    TEXT,
                    end_date      TEXT,
                    impressions   INTEGER NOT NULL DEFAULT 0,
                    clicks        INTEGER NOT NULL DEFAULT 0,
                    created_at    INTEGER NOT NULL,
                    updated_at    INTEGER NOT NULL,
                    FOREIGN KEY (advertiser_id) REFERENCES advertisers(id)
                        ON DELETE SET NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ads_status ON advertisements(status);
                CREATE INDEX IF NOT EXISTS idx_ads_priority ON advertisements(priority);
                CREATE INDEX IF NOT EXISTS idx_ads_advertiser ON advertisements(advertiser_id);

                CREATE TABLE IF NOT EXISTS advertisement_views (
                    id       INTEGER PRIMARY KEY AUTOINCREMENT,
                    ad_id    INTEGER NOT NULL REFERENCES advertisements(id) ON DELETE CASCADE,
                    user_id  INTEGER NOT NULL,
                    viewed_at INTEGER NOT NULL,
                    date     TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_adv_ad ON advertisement_views(ad_id);
                CREATE INDEX IF NOT EXISTS idx_adv_user ON advertisement_views(user_id);
                CREATE INDEX IF NOT EXISTS idx_adv_date ON advertisement_views(date);

                CREATE TABLE IF NOT EXISTS advertisement_clicks (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    ad_id      INTEGER NOT NULL REFERENCES advertisements(id) ON DELETE CASCADE,
                    user_id    INTEGER NOT NULL,
                    clicked_at INTEGER NOT NULL,
                    date       TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_adc_ad ON advertisement_clicks(ad_id);
                CREATE INDEX IF NOT EXISTS idx_adc_user ON advertisement_clicks(user_id);
                CREATE INDEX IF NOT EXISTS idx_adc_date ON advertisement_clicks(date);

                CREATE TABLE IF NOT EXISTS advertisers (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    name       TEXT NOT NULL,
                    contact    TEXT NOT NULL DEFAULT '',
                    phone      TEXT NOT NULL DEFAULT '',
                    email      TEXT NOT NULL DEFAULT '',
                    balance    REAL NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS advertisement_payments (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    ad_id         INTEGER REFERENCES advertisements(id) ON DELETE SET NULL,
                    advertiser_id INTEGER REFERENCES advertisers(id) ON DELETE SET NULL,
                    amount        REAL NOT NULL,
                    method        TEXT NOT NULL DEFAULT '',
                    reference     TEXT NOT NULL DEFAULT '',
                    status        TEXT NOT NULL DEFAULT 'pending'
                                  CHECK (status IN ('pending', 'completed', 'rejected')),
                    payment_date  TEXT NOT NULL DEFAULT '',
                    created_at    INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_adp_status ON advertisement_payments(status);
                CREATE INDEX IF NOT EXISTS idx_adp_advertiser ON advertisement_payments(advertiser_id);

                CREATE TABLE IF NOT EXISTS advertisement_settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS admin_logs (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id   INTEGER NOT NULL,
                    action     TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_admin_logs_time ON admin_logs(created_at);
                """
            )
            conn.commit()
            _seed_ad_settings(conn)
            conn.commit()
        finally:
            conn.close()


def _seed_ad_settings(conn) -> None:
    defaults = {
        "ads_enabled": "1",
        "max_ads_per_user_per_day": "3",
        "rotation": "1",
        "default_duration_days": "30",
        "max_daily_impressions": "1000",
        "max_total_impressions": "10000",
        "auto_expire": "1",
        "display_mode": "rotate",
    }
    for key, value in defaults.items():
        conn.execute(
            "INSERT OR IGNORE INTO advertisement_settings (key, value) VALUES (?, ?)",
            (key, value),
        )


def _now() -> int:
    return int(time.time())


# ---------------------------------------------------------------- users
def upsert_user(user_id: int, username: Optional[str] = None,
                full_name: Optional[str] = None) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO users (user_id, username, full_name, created_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET
                       username=excluded.username,
                       full_name=excluded.full_name""",
                (user_id, username, full_name, _now()),
            )
            conn.commit()
        finally:
            conn.close()


def get_user(user_id: int) -> Optional[dict]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_all_users() -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM users ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def set_language(user_id: int, language: str) -> None:
    if language not in ("en", "ps", "fa"):
        language = "en"
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE users SET language = ? WHERE user_id = ?",
                (language, user_id),
            )
            conn.commit()
        finally:
            conn.close()


def get_language(user_id: int) -> str:
    user = get_user(user_id)
    if user and user.get("language") in ("en", "ps", "fa"):
        return user["language"]
    return "en"


# ---------------------------------------------------------------- banned
def is_banned(user_id: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM banned_users WHERE user_id = ?", (user_id,)
            ).fetchone()
            return row is not None
        finally:
            conn.close()


def ban_user(user_id: int, reason: str = "") -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO banned_users (user_id, reason, banned_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET reason=excluded.reason""",
                (user_id, reason, _now()),
            )
            conn.execute(
                "UPDATE users SET is_banned = 1 WHERE user_id = ?", (user_id,)
            )
            conn.commit()
        finally:
            conn.close()


def unban_user(user_id: int) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM banned_users WHERE user_id = ?", (user_id,))
            conn.execute(
                "UPDATE users SET is_banned = 0 WHERE user_id = ?", (user_id,)
            )
            conn.commit()
        finally:
            conn.close()


# ---------------------------------------------------------------- usage
def log_usage(user_id: int, tool_id: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO usage_stats (user_id, tool_id, used_at) VALUES (?, ?, ?)",
                (user_id, tool_id, _now()),
            )
            conn.commit()
        finally:
            conn.close()


def get_stats() -> dict:
    with _LOCK:
        conn = _connect()
        try:
            total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            day_ago = _now() - 86400
            active_today = conn.execute(
                "SELECT COUNT(DISTINCT user_id) FROM usage_stats WHERE used_at >= ?",
                (day_ago,),
            ).fetchone()[0]
            total_uses = conn.execute("SELECT COUNT(*) FROM usage_stats").fetchone()[0]
            banned = conn.execute("SELECT COUNT(*) FROM banned_users").fetchone()[0]
            top = conn.execute(
                """SELECT tool_id, COUNT(*) AS c FROM usage_stats
                   GROUP BY tool_id ORDER BY c DESC LIMIT 10"""
            ).fetchall()
            return {
                "total_users": total_users,
                "active_today": active_today,
                "total_uses": total_uses,
                "banned_users": banned,
                "top_tools": [(r["tool_id"], r["c"]) for r in top],
            }
        finally:
            conn.close()


def get_top_users(limit: int = 5) -> list[dict]:
    """Top users by number of tool uses (from the existing usage_stats
    table), each with their user record merged in. Returns [] if none."""
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                """SELECT u.user_id, u.username, u.full_name, u.language,
                          u.is_banned, u.created_at, COUNT(s.id) AS uses
                   FROM usage_stats s
                   JOIN users u ON u.user_id = s.user_id
                   GROUP BY s.user_id
                   ORDER BY uses DESC LIMIT ?""",
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# ---------------------------------------------------------------- notes / todos / reminders
def add_note(user_id: int, title: str, content: str = "") -> int:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO notes (user_id, title, content, created_at) VALUES (?, ?, ?, ?)",
                (user_id, title, content, _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def list_notes(user_id: int) -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM notes WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def add_todo(user_id: int, text: str) -> int:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO todos (user_id, text, created_at) VALUES (?, ?, ?)",
                (user_id, text, _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def list_todos(user_id: int) -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM todos WHERE user_id = ? ORDER BY done, created_at DESC LIMIT 50",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def toggle_todo(todo_id: int, user_id: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT done FROM todos WHERE id = ? AND user_id = ?",
                (todo_id, user_id),
            ).fetchone()
            if not row:
                return False
            conn.execute(
                "UPDATE todos SET done = ? WHERE id = ?",
                (0 if row["done"] else 1, todo_id),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def add_reminder(user_id: int, text: str, remind_at: int) -> int:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO reminders (user_id, text, remind_at) VALUES (?, ?, ?)",
                (user_id, text, remind_at),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_due_reminders(now: Optional[int] = None) -> list[dict]:
    now = now if now is not None else _now()
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE done = 0 AND remind_at <= ? ORDER BY remind_at",
                (now,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def mark_reminder_done(reminder_id: int) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE reminders SET done = 1 WHERE id = ?", (reminder_id,)
            )
            conn.commit()
        finally:
            conn.close()


# ---------------------------------------------------------------- groups
def set_group_setting(chat_id: int, **kwargs: Any) -> None:
    allowed = {"welcome_text", "goodbye_text", "block_links",
               "anti_spam", "rules_text", "word_filters"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    if "word_filters" in updates and not isinstance(updates["word_filters"], str):
        updates["word_filters"] = json.dumps(updates["word_filters"], ensure_ascii=False)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO group_settings (chat_id) VALUES (?)",
                (chat_id,),
            )
            for key, value in updates.items():
                conn.execute(
                    f"UPDATE group_settings SET {key} = ? WHERE chat_id = ?",
                    (value, chat_id),
                )
            conn.commit()
        finally:
            conn.close()


def get_group_setting(chat_id: int, key: Optional[str] = None) -> Any:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM group_settings WHERE chat_id = ?", (chat_id,)
            ).fetchone()
            if not row:
                return None if key else {}
            data = dict(row)
            if key:
                return data.get(key)
            try:
                data["word_filters"] = json.loads(data.get("word_filters") or "[]")
            except (ValueError, TypeError):
                data["word_filters"] = []
            return data
        finally:
            conn.close()


def set_auto_reply(chat_id: int, trigger: str, reply: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO auto_replies (chat_id, trigger, reply) VALUES (?, ?, ?)
                   ON CONFLICT(chat_id, trigger) DO UPDATE SET reply=excluded.reply""",
                (chat_id, trigger.strip().lower(), reply),
            )
            conn.commit()
        finally:
            conn.close()


def get_auto_replies(chat_id: int) -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM auto_replies WHERE chat_id = ?", (chat_id,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# ---------------------------------------------------------------- errors / settings / services
def log_error(error: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO error_logs (error, created_at) VALUES (?, ?)",
                (str(error)[:2000], _now()),
            )
            conn.commit()
        finally:
            conn.close()


def get_error_logs(limit: int = 50) -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM error_logs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def set_setting(key: str, value: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO admin_settings (key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (key, str(value)),
            )
            conn.commit()
        finally:
            conn.close()


def get_setting(key: str, default: str = "") -> str:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT value FROM admin_settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else default
        finally:
            conn.close()


def set_service_enabled(tool_id: str, enabled: bool) -> None:
    set_setting(f"service:{tool_id}", "1" if enabled else "0")


def is_service_enabled(tool_id: str) -> bool:
    return get_setting(f"service:{tool_id}", "1") == "1"




# ---------------------------------------------------------------- advertisements
import datetime as _dt


def _today_str() -> str:
    return _dt.date.today().isoformat()


def _parse_date(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s or s in ("-", "skip", "none"):
        return None
    return _dt.datetime.strptime(s, "%Y-%m-%d").date()


def validate_ad_url(url: str) -> bool:
    """Only http/https URLs with a host are allowed (no javascript:/data:)."""
    try:
        from urllib.parse import urlparse
        u = urlparse((url or "").strip())
        return u.scheme in ("http", "https") and bool(u.netloc) and "." in u.netloc
    except Exception:
        return False


def log_admin_action(admin_id: int, action: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO admin_logs (admin_id, action, created_at) VALUES (?, ?, ?)",
                (int(admin_id), str(action)[:500], _now()),
            )
            conn.commit()
        finally:
            conn.close()


def get_ad_setting(key: str, default: str = "") -> str:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT value FROM advertisement_settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else default
        finally:
            conn.close()


def set_ad_setting(key: str, value: str) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO advertisement_settings (key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (key, str(value)),
            )
            conn.commit()
        finally:
            conn.close()


def get_ad_settings() -> dict:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT key, value FROM advertisement_settings").fetchall()
            return {r["key"]: r["value"] for r in rows}
        finally:
            conn.close()


def create_ad(title, description="", button_text="", url="", advertiser_id=None,
              status="active", priority=0, price=0.0, daily_limit=None,
              total_limit=None, start_date=None, end_date=None) -> int:
    if not (title or "").strip():
        raise ValueError("Title is required.")
    if not validate_ad_url(url):
        raise ValueError("Invalid URL. Use a full http:// or https:// link.")
    if status not in ("active", "inactive"):
        status = "active"
    if start_date:
        _parse_date(start_date)
    if end_date:
        _parse_date(end_date)
        if start_date and _parse_date(end_date) < _parse_date(start_date):
            raise ValueError("End date must be after the start date.")
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """INSERT INTO advertisements
                   (title, description, button_text, url, advertiser_id, status,
                    priority, price, daily_limit, total_limit, start_date,
                    end_date, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (title.strip(), (description or "").strip(), (button_text or "").strip(),
                 url.strip(), advertiser_id, status, int(priority), float(price),
                 daily_limit, total_limit,
                 (str(start_date).strip() or None) if start_date else None,
                 (str(end_date).strip() or None) if end_date else None, now, now),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_ad(ad_id: int):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM advertisements WHERE id = ?", (int(ad_id),)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_ads(status=None) -> list:
    with _LOCK:
        conn = _connect()
        try:
            if status:
                rows = conn.execute(
                    "SELECT * FROM advertisements WHERE status = ? ORDER BY priority DESC, id DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM advertisements ORDER BY priority DESC, id DESC"
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_ad(ad_id: int, **fields) -> bool:
    allowed = {"title", "description", "button_text", "url", "advertiser_id",
               "status", "priority", "price", "daily_limit", "total_limit",
               "start_date", "end_date"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return False
    if "url" in updates and not validate_ad_url(updates["url"]):
        raise ValueError("Invalid URL. Use a full http:// or https:// link.")
    if "status" in updates and updates["status"] not in ("active", "inactive"):
        raise ValueError("Status must be active or inactive.")
    if "start_date" in updates and updates["start_date"]:
        _parse_date(updates["start_date"])
    if "end_date" in updates and updates["end_date"]:
        _parse_date(updates["end_date"])
    updates["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in updates)
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                f"UPDATE advertisements SET {cols} WHERE id = ?",
                (*updates.values(), int(ad_id)),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def delete_ad(ad_id: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM advertisement_views WHERE ad_id = ?", (int(ad_id),))
            conn.execute("DELETE FROM advertisement_clicks WHERE ad_id = ?", (int(ad_id),))
            cur = conn.execute(
                "DELETE FROM advertisements WHERE id = ?", (int(ad_id),)
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def set_ad_status(ad_id: int, status: str) -> bool:
    if status not in ("active", "inactive"):
        raise ValueError("Status must be active or inactive.")
    return update_ad(ad_id, status=status)


def expire_ads() -> int:
    """Deactivate ads whose end_date has passed (only if auto_expire is on)."""
    if get_ad_setting("auto_expire", "1") != "1":
        return 0
    today = _today_str()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """UPDATE advertisements SET status = 'inactive', updated_at = ?
                   WHERE status = 'active' AND end_date IS NOT NULL
                   AND end_date != '' AND end_date < ?""",
                (_now(), today),
            )
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()


def _ad_is_live(ad: dict, today: str) -> bool:
    if ad.get("status") != "active":
        return False
    if ad.get("start_date") and str(ad["start_date"]) > today:
        return False
    if ad.get("end_date") and str(ad["end_date"]) < today:
        return False
    return True


def record_ad_view(ad_id: int, user_id: int) -> bool:
    """Record an impression. Returns False if a limit blocks it."""
    today = _today_str()
    ad = get_ad(ad_id)
    if not ad or not _ad_is_live(ad, today):
        return False
    if ad.get("total_limit") is not None and int(ad.get("impressions") or 0) >= int(ad["total_limit"]):
        return False
    with _LOCK:
        conn = _connect()
        try:
            daily = conn.execute(
                "SELECT COUNT(*) FROM advertisement_views WHERE ad_id = ? AND date = ?",
                (int(ad_id), today),
            ).fetchone()[0]
            if ad.get("daily_limit") is not None and daily >= int(ad["daily_limit"]):
                return False
            max_total = get_ad_setting("max_total_impressions", "10000")
            try:
                if int(ad.get("impressions") or 0) >= int(max_total):
                    return False
            except ValueError:
                pass
            conn.execute(
                "INSERT INTO advertisement_views (ad_id, user_id, viewed_at, date) VALUES (?, ?, ?, ?)",
                (int(ad_id), int(user_id), _now(), today),
            )
            conn.execute(
                "UPDATE advertisements SET impressions = impressions + 1 WHERE id = ?",
                (int(ad_id),),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def record_ad_click(ad_id: int, user_id: int) -> bool:
    """Record a click. Deduped: one counted click per user per ad per hour."""
    ad = get_ad(ad_id)
    if not ad:
        return False
    today = _today_str()
    hour_ago = _now() - 3600
    with _LOCK:
        conn = _connect()
        try:
            dup = conn.execute(
                """SELECT 1 FROM advertisement_clicks
                   WHERE ad_id = ? AND user_id = ? AND clicked_at >= ?""",
                (int(ad_id), int(user_id), hour_ago),
            ).fetchone()
            if dup:
                return False
            conn.execute(
                "INSERT INTO advertisement_clicks (ad_id, user_id, clicked_at, date) VALUES (?, ?, ?, ?)",
                (int(ad_id), int(user_id), _now(), today),
            )
            conn.execute(
                "UPDATE advertisements SET clicks = clicks + 1 WHERE id = ?",
                (int(ad_id),),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def get_next_ad_for_user(user_id: int):
    """Pick ONE ad for this user (rotation by priority, then least
    impressions today). Returns None when nothing qualifies."""
    if get_ad_setting("ads_enabled", "1") != "1":
        return None
    try:
        max_per_day = int(get_ad_setting("max_ads_per_user_per_day", "3"))
    except ValueError:
        max_per_day = 3
    today = _today_str()
    with _LOCK:
        conn = _connect()
        try:
            seen_today = conn.execute(
                "SELECT COUNT(*) FROM advertisement_views WHERE user_id = ? AND date = ?",
                (int(user_id), today),
            ).fetchone()[0]
            if seen_today >= max_per_day:
                return None
            last = conn.execute(
                """SELECT ad_id FROM advertisement_views WHERE user_id = ?
                   ORDER BY viewed_at DESC LIMIT 1""",
                (int(user_id),),
            ).fetchone()
            last_ad = last["ad_id"] if last else None
            rows = conn.execute(
                """SELECT a.*, COALESCE(
                       (SELECT COUNT(*) FROM advertisement_views v
                        WHERE v.ad_id = a.id AND v.date = ?), 0) AS today_views
                   FROM advertisements a
                   WHERE a.status = 'active'
                   ORDER BY a.priority DESC, today_views ASC, a.id ASC""",
                (today,),
            ).fetchall()
            rotation = get_ad_setting("rotation", "1") == "1"
            candidates = []
            for r in rows:
                ad = dict(r)
                if not _ad_is_live(ad, today):
                    continue
                if ad.get("total_limit") is not None and int(ad.get("impressions") or 0) >= int(ad["total_limit"]):
                    continue
                if ad.get("daily_limit") is not None and int(ad.get("today_views") or 0) >= int(ad["daily_limit"]):
                    continue
                candidates.append(ad)
            if not candidates:
                return None
            if rotation and len(candidates) > 1:
                others = [a for a in candidates if a["id"] != last_ad]
                return others[0] if others else candidates[0]
            return candidates[0]
        finally:
            conn.close()


def get_ad_stats() -> dict:
    today = _today_str()
    month = today[:7]
    with _LOCK:
        conn = _connect()
        try:
            total = conn.execute("SELECT COUNT(*) FROM advertisements").fetchone()[0]
            active = conn.execute(
                "SELECT COUNT(*) FROM advertisements WHERE status = 'active'").fetchone()[0]
            inactive = total - active
            total_imp = conn.execute("SELECT COUNT(*) FROM advertisement_views").fetchone()[0]
            unique_imp = conn.execute(
                "SELECT COUNT(*) FROM (SELECT DISTINCT ad_id, user_id FROM advertisement_views)"
            ).fetchone()[0]
            total_clicks = conn.execute("SELECT COUNT(*) FROM advertisement_clicks").fetchone()[0]
            daily_imp = conn.execute(
                "SELECT COUNT(*) FROM advertisement_views WHERE date = ?", (today,)).fetchone()[0]
            daily_clicks = conn.execute(
                "SELECT COUNT(*) FROM advertisement_clicks WHERE date = ?", (today,)).fetchone()[0]
            monthly_imp = conn.execute(
                "SELECT COUNT(*) FROM advertisement_views WHERE substr(date, 1, 7) = ?", (month,)).fetchone()[0]
            monthly_clicks = conn.execute(
                "SELECT COUNT(*) FROM advertisement_clicks WHERE substr(date, 1, 7) = ?", (month,)).fetchone()[0]
            per_ad = conn.execute(
                """SELECT id, title, status, impressions, clicks,
                          CASE WHEN impressions > 0
                               THEN ROUND(100.0 * clicks / impressions, 2) ELSE 0 END AS ctr
                   FROM advertisements ORDER BY impressions DESC"""
            ).fetchall()
            ctr = round(100.0 * total_clicks / total_imp, 2) if total_imp else 0.0
            return {
                "total": total, "active": active, "inactive": inactive,
                "total_impressions": total_imp, "unique_impressions": unique_imp,
                "total_clicks": total_clicks, "ctr": ctr,
                "daily_impressions": daily_imp, "daily_clicks": daily_clicks,
                "monthly_impressions": monthly_imp, "monthly_clicks": monthly_clicks,
                "per_ad": [dict(r) for r in per_ad],
            }
        finally:
            conn.close()


# ---------------------------------------------------------------- advertisers
def create_advertiser(name, contact="", phone="", email="") -> int:
    if not (name or "").strip():
        raise ValueError("Advertiser name is required.")
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO advertisers (name, contact, phone, email, created_at) VALUES (?, ?, ?, ?, ?)",
                (name.strip(), (contact or "").strip(), (phone or "").strip(),
                 (email or "").strip(), _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_advertiser(advertiser_id: int):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM advertisers WHERE id = ?", (int(advertiser_id),)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_advertisers() -> list:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM advertisers ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_advertiser(advertiser_id: int, **fields) -> bool:
    allowed = {"name", "contact", "phone", "email", "balance"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return False
    cols = ", ".join(f"{k} = ?" for k in updates)
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                f"UPDATE advertisers SET {cols} WHERE id = ?",
                (*updates.values(), int(advertiser_id)),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def delete_advertiser(advertiser_id: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE advertisements SET advertiser_id = NULL WHERE advertiser_id = ?",
                (int(advertiser_id),),
            )
            cur = conn.execute(
                "DELETE FROM advertisers WHERE id = ?", (int(advertiser_id),)
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def get_advertiser_detail(advertiser_id: int):
    adv = get_advertiser(advertiser_id)
    if not adv:
        return None
    with _LOCK:
        conn = _connect()
        try:
            ads = conn.execute(
                "SELECT * FROM advertisements WHERE advertiser_id = ? ORDER BY id DESC",
                (int(advertiser_id),),
            ).fetchall()
            pays = conn.execute(
                "SELECT * FROM advertisement_payments WHERE advertiser_id = ? ORDER BY created_at DESC LIMIT 10",
                (int(advertiser_id),),
            ).fetchall()
            return {"advertiser": adv, "campaigns": [dict(r) for r in ads],
                    "payments": [dict(r) for r in pays]}
        finally:
            conn.close()


# ---------------------------------------------------------------- ad payments
def create_ad_payment(ad_id=None, advertiser_id=None, amount=0.0, method="",
                      reference="", payment_date=None, status="pending") -> int:
    amount = float(amount)
    if amount <= 0:
        raise ValueError("Payment amount must be greater than 0.")
    if status not in ("pending", "completed", "rejected"):
        status = "pending"
    if not payment_date:
        payment_date = _today_str()
    else:
        _parse_date(payment_date)
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """INSERT INTO advertisement_payments
                   (ad_id, advertiser_id, amount, method, reference, status,
                    payment_date, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (ad_id, advertiser_id, amount, (method or "").strip(),
                 (reference or "").strip(), status, payment_date, _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_ad_payment(payment_id: int):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM advertisement_payments WHERE id = ?", (int(payment_id),)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_ad_payments(status=None, limit: int = 20) -> list:
    with _LOCK:
        conn = _connect()
        try:
            if status:
                rows = conn.execute(
                    "SELECT * FROM advertisement_payments WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM advertisement_payments ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def set_ad_payment_status(payment_id: int, status: str) -> bool:
    """Admin-only state change. Confirming a payment adds its amount to
    the advertiser balance (once — only when moving to completed)."""
    if status not in ("pending", "completed", "rejected"):
        raise ValueError("Invalid payment status.")
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM advertisement_payments WHERE id = ?", (int(payment_id),)
            ).fetchone()
            if not row:
                return False
            if row["status"] == status:
                return True
            conn.execute(
                "UPDATE advertisement_payments SET status = ? WHERE id = ?",
                (status, int(payment_id)),
            )
            if status == "completed" and row["status"] != "completed" and row["advertiser_id"]:
                conn.execute(
                    "UPDATE advertisers SET balance = balance + ? WHERE id = ?",
                    (float(row["amount"]), int(row["advertiser_id"])),
                )
            conn.commit()
            return True
        finally:
            conn.close()


def get_ad_revenue_stats() -> dict:
    today = _today_str()
    month = today[:7]
    with _LOCK:
        conn = _connect()
        try:
            def _sum(where, params=()):
                r = conn.execute(
                    f"SELECT COALESCE(SUM(amount), 0) FROM advertisement_payments WHERE {where}",
                    params).fetchone()[0]
                return float(r or 0)
            return {
                "total_revenue": _sum("status = 'completed'"),
                "today_revenue": _sum("status = 'completed' AND payment_date = ?", (today,)),
                "monthly_revenue": _sum("status = 'completed' AND substr(payment_date, 1, 7) = ?", (month,)),
                "pending": _sum("status = 'pending'"),
                "completed": _sum("status = 'completed'"),
                "pending_count": conn.execute(
                    "SELECT COUNT(*) FROM advertisement_payments WHERE status = 'pending'").fetchone()[0],
                "completed_count": conn.execute(
                    "SELECT COUNT(*) FROM advertisement_payments WHERE status = 'completed'").fetchone()[0],
                "history": [dict(r) for r in conn.execute(
                    "SELECT * FROM advertisement_payments ORDER BY created_at DESC LIMIT 10").fetchall()],
            }
        finally:
            conn.close()


__all__ = [
    "init_db", "upsert_user", "get_user", "get_all_users",
    "set_language", "get_language", "is_banned", "ban_user", "unban_user",
    "log_usage", "get_stats", "get_top_users",
    "add_note", "list_notes", "add_todo", "list_todos", "toggle_todo",
    "add_reminder", "get_due_reminders", "mark_reminder_done",
    "set_group_setting", "get_group_setting",
    "set_auto_reply", "get_auto_replies",
    "log_error", "get_error_logs",
    "set_setting", "get_setting",
    "set_service_enabled", "is_service_enabled",
    "validate_ad_url", "log_admin_action",
    "get_ad_setting", "set_ad_setting", "get_ad_settings",
    "create_ad", "get_ad", "list_ads", "update_ad", "delete_ad",
    "set_ad_status", "expire_ads", "record_ad_view", "record_ad_click",
    "get_next_ad_for_user", "get_ad_stats",
    "create_advertiser", "get_advertiser", "list_advertisers",
    "update_advertiser", "delete_advertiser", "get_advertiser_detail",
    "create_ad_payment", "get_ad_payment", "list_ad_payments",
    "set_ad_payment_status", "get_ad_revenue_stats",
]
