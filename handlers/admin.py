"""Admin panel and bot management (tools 193-210) + /admin command.

Access is restricted to the single ADMIN_ID from config. Every entry
point checks it first; normal users get a denial and nothing else.
``handle_admin_tool`` is called by handlers.tools_handler for
``tool:<id>`` callbacks in this range — no ``tool:<id>`` callback is
registered here, so nothing is handled twice.
"""
import asyncio
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

from config import ADMIN_ID
from database import (
    ban_user, get_all_users, get_language, get_stats, get_top_users,
    is_banned, log_error, set_service_enabled, is_service_enabled, unban_user,
)
from keyboards.main_menu import back_kb, main_menu_kb
from tools import TOOLS
from utils.i18n import get_text

router = Router()

DB_PATH = Path(__file__).resolve().parent.parent / "bot.db"


class AdminStates(StatesGroup):
    waiting_ban_id = State()
    waiting_unban_id = State()
    waiting_search = State()
    waiting_broadcast = State()
    waiting_restore = State()


def _t(lang: str, key: str) -> str:
    try:
        text = get_text(lang, key)
    except Exception:
        text = None
    return text or key


def _lang(user_id: int) -> str:
    try:
        lang = get_language(user_id)
    except Exception:
        lang = None
    return lang or "en"


def _is_admin(user_id: int) -> bool:
    # ADMIN_ID 0 means 'not configured' — nobody is admin then
    # (no real Telegram user has id 0).
    return bool(ADMIN_ID) and user_id == ADMIN_ID


def _tool_name(tool_id: int, lang: str = "en") -> str:
    try:
        tool = TOOLS.get(int(tool_id)) if isinstance(TOOLS, dict) else None
        if tool is None:
            return str(tool_id)
        if isinstance(tool, dict):
            return str(tool.get(f"name_{lang}") or tool.get("name_en")
                       or tool.get("name") or tool.get("title") or tool_id)
        return str(getattr(tool, "name", tool_id))
    except Exception:
        return str(tool_id)


def _fmt_date(epoch) -> str:
    """Epoch seconds -> YYYY-MM-DD, or '?' if unknown."""
    try:
        import datetime
        return datetime.datetime.fromtimestamp(int(epoch)).strftime("%Y-%m-%d")
    except Exception:
        return "?"


def _user_line(u: dict, lang: str, uses=None) -> str:
    name = (u.get("full_name") or u.get("first_name") or "").strip() or "?"
    username = u.get("username")
    handle = f"@{username}" if username else "—"
    lang_name = {"en": "English", "ps": "پښتو", "fa": "دري"}.get(
        u.get("language") or "en", u.get("language") or "?")
    banned = " 🚫" if u.get("is_banned") else ""
    parts = [f"• {name} {handle}{banned}",
             f"  ID: {u.get('user_id', u.get('id', '?'))} · "
             f"{_t(lang, 'user_language')}: {lang_name} · "
             f"{_t(lang, 'user_joined')}: {_fmt_date(u.get('created_at'))}"]
    if uses is not None:
        parts[1] += f" · {uses} {_t(lang, 'user_uses')}"
    return "\n".join(parts)


def _admin_kb(lang: str) -> InlineKeyboardMarkup:
    """Grouped, localised admin panel. Buttons use the existing
    tool:193-210 ids, so the Pashto fix (user_id passed explicitly
    in tools_handler) applies to every button here."""
    b = lambda key, cb: InlineKeyboardButton(text=_t(lang, key), callback_data=cb)
    rows = [
        # 📊 Stats
        [b("admin_btn_users", "tool:195"),
         b("admin_btn_stats", "tool:199")],
        [b("admin_btn_daily", "tool:200"),
         b("admin_btn_top", "tool:201")],
        # 👥 Users
        [b("admin_btn_user_details", "tool:195"),
         b("admin_btn_search", "tool:209")],
        [b("admin_btn_ban", "tool:196"),
         b("admin_btn_unban", "tool:197")],
        # 📣 Broadcast
        [b("admin_btn_broadcast", "tool:198")],
        # 🧩 Services & logs
        [b("admin_btn_services", "tool:204"),
         b("admin_btn_errors", "tool:207")],
        # 💾 Backup / restore
        [b("admin_btn_backup", "tool:208"),
         b("admin_btn_restore", "admin_restore")],
        # 📢 Advertisements (handlers/ads.py — full management system)
        [b("admin_btn_ads", "ads_menu")],
        # ⚙️ Settings
        [b("admin_btn_settings", "tool:210")],
        [InlineKeyboardButton(text=_t(lang, "main"), callback_data="back_main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _stats_text(lang: str) -> str:
    """Beautiful admin panel: totals, then top 5 users by usage
    (or the 5 newest users if nobody has used a tool yet).
    get_stats() keys are total_users / active_today / total_uses /
    banned_users / top_tools — the old code read different keys
    and always showed '?'."""
    try:
        stats = get_stats() or {}
    except Exception as exc:
        log_error("admin_stats", str(exc))
        stats = {}
    if isinstance(stats, dict):
        total = stats.get("total_users", "?")
        active = stats.get("active_today", stats.get("active_users", "?"))
        blocked = stats.get("banned_users", "?")
        usage = stats.get("total_uses", stats.get("total_usage", "?"))
    else:
        total = active = blocked = usage = "?"
    lines = [
        f"✨ ━━━ {_t(lang, 'admin_panel')} ━━━ ✨",
        "",
        f"{_t(lang, 'bot_statistics')}",
        f"{_t(lang, 'total_users')}: {total}",
        f"{_t(lang, 'active_users')}: {active}",
        f"{_t(lang, 'blocked_users')}: {blocked}",
        f"{_t(lang, 'total_usage')}: {usage}",
        "",
    ]
    # Top 5 users by usage (real data from usage_stats).
    try:
        top_users = get_top_users(5) or []
    except Exception:
        top_users = []
    if top_users:
        lines.append(f"{_t(lang, 'admin_top_users')}")
        for u in top_users:
            lines.append(_user_line(u, lang, uses=u.get("uses")))
    else:
        try:
            newest = (get_all_users() or [])[:5]
        except Exception:
            newest = []
        if newest:
            lines.append(f"{_t(lang, 'admin_newest_users')}")
            for u in newest:
                lines.append(_user_line(u, lang))
    return "\n".join(lines)


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not _is_admin(message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    await message.answer(_t(lang, "admin_panel"), reply_markup=_admin_kb(lang))


async def handle_admin_tool(tool_id: int, message: Message, lang: str, state: FSMContext, user_id: int | None = None) -> bool:
    """Run an admin tool (193-210). Returns True if handled.
    Denies non-admins immediately.

    ``user_id`` must be the user who pressed the button. When this is
    called from a callback, ``message.from_user`` is the bot itself
    (the sender of the message), not the clicker, so the caller has
    to pass ``callback.from_user.id`` explicitly.
    """
    if user_id is None:
        user_id = message.from_user.id if message.from_user else 0
    if not _is_admin(user_id):
        await message.answer(_t(lang, "admin_only"), reply_markup=main_menu_kb(lang))
        return True

    if tool_id == 193:  # Admin panel
        await message.answer(_t(lang, "admin_panel"), reply_markup=_admin_kb(lang))
        return True
    if tool_id == 194:  # User registration info
        await message.answer(_t(lang, "user_registration_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 195:  # User counter (total / active / blocked)
        await message.answer(_stats_text(lang), reply_markup=back_kb(lang))
        return True
    if tool_id == 196:  # Ban users
        await state.set_state(AdminStates.waiting_ban_id)
        await message.answer(_t(lang, "send_ban_id"), reply_markup=back_kb(lang))
        return True
    if tool_id == 197:  # Unban users
        await state.set_state(AdminStates.waiting_unban_id)
        await message.answer(_t(lang, "send_unban_id"), reply_markup=back_kb(lang))
        return True
    if tool_id == 198:  # Broadcast messages
        await state.set_state(AdminStates.waiting_broadcast)
        await message.answer(_t(lang, "send_broadcast"), reply_markup=back_kb(lang))
        return True
    if tool_id == 199:  # Bot statistics
        await message.answer(_stats_text(lang), reply_markup=back_kb(lang))
        return True
    if tool_id == 200:  # Daily usage statistics
        try:
            stats = get_stats() or {}
            daily = stats.get("daily_usage", stats.get("today_usage", "?")) if isinstance(stats, dict) else "?"
        except Exception:
            daily = "?"
        await message.answer(_t(lang, "daily_usage").format(count=daily), reply_markup=back_kb(lang))
        return True
    if tool_id == 201:  # Service usage counter / most used tools
        try:
            stats = get_stats() or {}
            most = stats.get("most_used", stats.get("top_tools", [])) if isinstance(stats, dict) else []
        except Exception:
            most = []
        if most:
            lines = []
            for item in most[:10]:
                if isinstance(item, dict):
                    lines.append(f"• {_tool_name(item.get('tool_id', '?'), lang)}: {item.get('count', '?')}")
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    # get_stats() returns top_tools as (tool_id, count) tuples.
                    lines.append(f"• {_tool_name(item[0], lang)}: {item[1]}")
                else:
                    lines.append(f"• {item}")
            text = _t(lang, "most_used_tools") + "\n" + "\n".join(lines)
        else:
            text = _t(lang, "most_used_tools") + "\n" + _t(lang, "no_data")
        await message.answer(text, reply_markup=back_kb(lang))
        return True
    if tool_id == 202:  # Bot activity reports
        await message.answer(_stats_text(lang), reply_markup=back_kb(lang))
        return True
    if tool_id == 203:  # User message logs
        await message.answer(_t(lang, "message_logs_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 204:  # Enable/disable services
        rows = []
        try:
            items = TOOLS.items() if isinstance(TOOLS, dict) else []
        except Exception:
            items = []
        for tid, _tool in sorted(items):
            try:
                enabled = is_service_enabled(tid)
            except Exception:
                enabled = True
            rows.append([InlineKeyboardButton(
                text=f"{'✅' if enabled else '❌'} {_tool_name(tid, lang)}",
                callback_data=f"admin_toggle:{tid}",
            )])
        rows.append([InlineKeyboardButton(text="🔙 Back", callback_data="tool:193")])
        await message.answer(_t(lang, "toggle_service"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return True
    if tool_id == 205:  # Language settings
        await message.answer(_t(lang, "language_settings_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 206:  # Pashto, Dari and English menus
        await message.answer(_t(lang, "languages_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 207:  # Error logging — last 10
        try:
            from database import get_error_logs
            logs = get_error_logs(10) or []
        except Exception:
            logs = []
        if logs:
            lines = []
            for entry in logs:
                if isinstance(entry, dict):
                    lines.append(f"• {entry.get('created_at', '')} {entry.get('source', '')}: {entry.get('message', entry)}")
                else:
                    lines.append(f"• {entry}")
            text = _t(lang, "error_logs") + "\n" + "\n".join(lines)[:3500]
        else:
            text = _t(lang, "error_logs") + "\n" + _t(lang, "no_data")
        await message.answer(text, reply_markup=back_kb(lang))
        return True
    if tool_id == 208:  # Database backup — send the SQLite file
        if DB_PATH.exists():
            await message.answer_document(FSInputFile(DB_PATH), caption=_t(lang, "backup_ready"))
        else:
            await message.answer(_t(lang, "backup_not_found"), reply_markup=back_kb(lang))
        return True
    if tool_id == 209:  # User search
        await state.set_state(AdminStates.waiting_search)
        await message.answer(_t(lang, "send_search_query"), reply_markup=back_kb(lang))
        return True
    if tool_id == 210:  # Bot settings
        await message.answer(
            f"⚙️ {_t(lang, 'bot_settings')}\n\n"
            f"Admin ID: {ADMIN_ID}\n"
            f"Database: {DB_PATH.name}\n"
            f"Languages: Pashto / Dari / English",
            reply_markup=back_kb(lang),
        )
        return True
    return False


@router.callback_query(F.data == "admin_restore")
async def cb_restore_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    await state.set_state(AdminStates.waiting_restore)
    await callback.answer()
    await callback.message.answer(_t(lang, "send_restore_file"), reply_markup=back_kb(lang))


@router.callback_query(F.data.startswith("admin_toggle:"))
async def cb_toggle_service(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    try:
        tool_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer()
        return
    try:
        enabled = is_service_enabled(tool_id)
    except Exception:
        enabled = True
    try:
        set_service_enabled(tool_id, not enabled)
    except Exception as exc:
        log_error("admin_toggle", str(exc))
    await callback.answer(_t(lang, "service_disabled" if enabled else "service_enabled"))
    # Refresh the toggle list.
    await handle_admin_tool(204, callback.message, lang, state, user_id=callback.from_user.id)


@router.message(AdminStates.waiting_ban_id)
async def msg_ban_id(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not _is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    try:
        ban_user(int(text))
        await message.answer(_t(lang, "user_banned").format(name=text), reply_markup=back_kb(lang))
    except Exception as exc:
        log_error("admin_ban", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))


@router.message(AdminStates.waiting_unban_id)
async def msg_unban_id(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not _is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    try:
        unban_user(int(text))
        await message.answer(_t(lang, "user_unbanned"), reply_markup=back_kb(lang))
    except Exception as exc:
        log_error("admin_unban", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))


@router.message(AdminStates.waiting_search)
async def msg_search_user(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not _is_admin(message.from_user.id):
        return
    query = (message.text or "").strip().lower()
    try:
        users = get_all_users() or []
    except Exception as exc:
        log_error("admin_search", str(exc))
        users = []
    found = []
    for u in users:
        if isinstance(u, dict):
            hay = " ".join(str(u.get(k, "")) for k in ("user_id", "id", "username", "first_name")).lower()
            uid = u.get("user_id", u.get("id"))
        else:
            hay, uid = str(u).lower(), getattr(u, "user_id", u)
        if query in hay:
            found.append((uid, u))
    if not found:
        await message.answer(_t(lang, "user_not_found"), reply_markup=back_kb(lang))
        return
    lines = []
    for uid, u in found[:20]:
        if isinstance(u, dict):
            lines.append(f"• {uid} — @{u.get('username', '')} {u.get('first_name', '')} lang={u.get('language', '')}")
        else:
            lines.append(f"• {uid}")
    await message.answer("\n".join(lines), reply_markup=back_kb(lang))


@router.message(AdminStates.waiting_broadcast)
async def msg_broadcast(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not _is_admin(message.from_user.id) or not message.text:
        return
    progress = await message.answer(_t(lang, "broadcast_started"))
    try:
        users = get_all_users() or []
    except Exception as exc:
        log_error("admin_broadcast", str(exc))
        users = []
    sent = failed = 0
    for u in users:
        uid = u.get("user_id", u.get("id")) if isinstance(u, dict) else getattr(u, "user_id", None)
        if not uid:
            continue
        try:
            if is_banned(uid):
                continue
        except Exception:
            pass
        try:
            await message.bot.send_message(uid, message.text)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # Telegram flood protection
    try:
        await progress.edit_text(
            _t(lang, "broadcast_done").format(sent=sent, failed=failed),
            reply_markup=back_kb(lang),
        )
    except Exception:
        await message.answer(_t(lang, "broadcast_done").format(sent=sent, failed=failed))


@router.message(AdminStates.waiting_restore)
async def msg_restore(message: Message, state: FSMContext) -> None:
    """Restore: the uploaded .db is saved as a pending file and NOT swapped
    in while the bot is running (that would corrupt the live database).
    The admin restarts the bot after replacing bot.db with it."""
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not _is_admin(message.from_user.id) or not message.document:
        return
    doc = message.document
    if not (doc.file_name or "").endswith(".db"):
        await message.answer(_t(lang, "restore_invalid"), reply_markup=back_kb(lang))
        return
    dest = Path(__file__).resolve().parent.parent / "backups" / "restore_pending.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        await message.bot.download(doc, destination=dest)
        await message.answer(_t(lang, "restore_saved"), reply_markup=back_kb(lang))
    except Exception as exc:
        log_error("admin_restore", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
