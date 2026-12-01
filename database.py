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

_LOCK = threading.Lock()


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
                """
            )
            conn.commit()
        finally:
            conn.close()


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
]
