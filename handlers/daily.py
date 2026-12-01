"""Daily utility tools (172-182).

Timer / reminder / alarm use asyncio tasks plus the SQLite reminders
table. ``start_reminder_loop(bot)`` is a background coroutine main.py
should start on launch; it polls ``get_due_reminders(now)`` every 30 s.
Entry points ``handle_daily_tool`` / the DailyStates message handlers are
called from handlers.tools_handler — no ``tool:<id>`` callback is
registered here, so nothing is handled twice.
"""
import asyncio
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import (
    add_note, add_reminder, add_todo, get_due_reminders, get_language,
    list_notes, list_todos, log_error,
)
from keyboards.main_menu import back_kb
from services.text_service import generate_password as _gen_password
from utils.i18n import get_text

router = Router()

_reminder_loop_started = False
_sent_reminders: set = set()


class DailyStates(StatesGroup):
    waiting_timer = State()        # "10m do the laundry" / "30s ..."
    waiting_reminder = State()     # same format as timer
    waiting_todo = State()
    waiting_note = State()
    waiting_hijri = State()        # YYYY-MM-DD
    waiting_jalali = State()       # YYYY-MM-DD
    stopwatch_running = State()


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


def _parse_duration(text: str):
    """Parse '10m', '30s', '2h', '1d' (or a plain number = seconds).

    Returns (seconds, remainder_text) or None."""
    m = re.match(r"^\s*(\d+)\s*([smhd])?\s*(.*)$", text.strip(), re.IGNORECASE)
    if not m:
        return None
    value, unit, rest = int(m.group(1)), (m.group(2) or "s").lower(), m.group(3).strip()
    seconds = value * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    if seconds <= 0 or seconds > 7 * 86400:
        return None
    return seconds, rest


async def _sleep_then_send(bot, chat_id: int, text: str, delay: float) -> None:
    await asyncio.sleep(delay)
    try:
        await bot.send_message(chat_id, text)
    except Exception as exc:
        log_error("timer", str(exc))


async def start_reminder_loop(bot) -> None:
    """Background loop for stored reminders (172-175). Start once from main.

    get_due_reminders(now_unix) is expected to return reminders whose
    remind_at <= now. Reminders already delivered in this process are
    remembered in-memory so a row is never sent twice per run.
    """
    global _reminder_loop_started
    if _reminder_loop_started:
        return
    _reminder_loop_started = True
    while True:
        try:
            due = get_due_reminders(int(time.time())) or []
            for item in due:
                rid = item.get("id") if isinstance(item, dict) else getattr(item, "id", None)
                if rid is not None and rid in _sent_reminders:
                    continue
                if rid is not None:
                    _sent_reminders.add(rid)
                uid = item.get("user_id") if isinstance(item, dict) else getattr(item, "user_id", None)
                text = item.get("text") if isinstance(item, dict) else getattr(item, "text", "")
                if uid:
                    await bot.send_message(uid, f"⏰ {_t(_lang(uid), 'reminder')}: {text}")
        except Exception as exc:
            log_error("reminder_loop", str(exc))
        await asyncio.sleep(30)


async def handle_daily_tool(tool_id: int, message: Message, lang: str, state: FSMContext) -> bool:
    """Run a daily tool (172-182). Returns True if handled."""
    user_id = message.from_user.id if message.from_user else 0

    if tool_id == 172:  # Timer
        await state.set_state(DailyStates.waiting_timer)
        await message.answer(_t(lang, "send_timer"), reply_markup=back_kb(lang))
        return True
    if tool_id == 173:  # Stopwatch — start; a Stop button ends it
        await state.set_state(DailyStates.stopwatch_running)
        await state.update_data(stopwatch_start=time.time())
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏹ Stop", callback_data="stopwatch_stop")]
        ])
        await message.answer(_t(lang, "stopwatch_started"), reply_markup=kb)
        return True
    if tool_id == 174:  # Reminder
        await state.set_state(DailyStates.waiting_reminder)
        await message.answer(_t(lang, "send_reminder"), reply_markup=back_kb(lang))
        return True
    if tool_id == 175:  # Alarm — same as a timer with an alarm label
        await state.set_state(DailyStates.waiting_timer)
        await state.update_data(is_alarm=True)
        await message.answer(_t(lang, "send_alarm"), reply_markup=back_kb(lang))
        return True
    if tool_id == 176:  # World clock
        zones = ["Asia/Kabul", "Asia/Tehran", "Europe/London", "America/New_York",
                 "Asia/Dubai", "Asia/Karachi", "UTC"]
        lines = []
        for zone in zones:
            try:
                now = datetime.now(ZoneInfo(zone))
                lines.append(f"🕐 {zone}: {now.strftime('%Y-%m-%d %H:%M')}")
            except Exception:
                continue
        await message.answer("\n".join(lines), reply_markup=back_kb(lang))
        return True
    if tool_id == 177:  # Date checker
        now = datetime.now()
        await message.answer(
            _t(lang, "today_is").format(date=now.strftime("%A, %Y-%m-%d %H:%M")),
            reply_markup=back_kb(lang),
        )
        return True
    if tool_id == 178:  # Hijri date converter
        try:
            from hijri_converter import Hijri
            today = Hijri.today()
            text = f"🌙 {_t(lang, 'hijri_today')}: {today.day}-{today.month}-{today.year} AH"
        except Exception:
            text = _t(lang, "hijri_unavailable")
        await state.set_state(DailyStates.waiting_hijri)
        await message.answer(text + "\n\n" + _t(lang, "send_gregorian_date"), reply_markup=back_kb(lang))
        return True
    if tool_id == 179:  # Solar (Jalali) date converter
        try:
            import jdatetime
            today = jdatetime.date.today()
            text = f"☀️ {_t(lang, 'jalali_today')}: {today.year}/{today.month}/{today.day}"
        except Exception:
            text = _t(lang, "jalali_unavailable")
        await state.set_state(DailyStates.waiting_jalali)
        await message.answer(text + "\n\n" + _t(lang, "send_gregorian_date"), reply_markup=back_kb(lang))
        return True
    if tool_id == 180:  # To-do list — add, then list
        await state.set_state(DailyStates.waiting_todo)
        todos = list_todos(user_id) or []
        lines = "\n".join(f"• {t}" for t in _todo_texts(todos)) or _t(lang, "todo_empty")
        await message.answer(f"{_t(lang, 'your_todos')}\n{lines}\n\n{_t(lang, 'send_todo')}",
                             reply_markup=back_kb(lang))
        return True
    if tool_id == 181:  # Daily notes
        await state.set_state(DailyStates.waiting_note)
        notes = list_notes(user_id) or []
        lines = "\n".join(f"• {n}" for n in _note_texts(notes)) or _t(lang, "notes_empty")
        await message.answer(f"{_t(lang, 'your_notes')}\n{lines}\n\n{_t(lang, 'send_note')}",
                             reply_markup=back_kb(lang))
        return True
    if tool_id == 182:  # Random password generator (reuses text_service)
        try:
            password = _gen_password(16)
        except Exception:
            import secrets, string
            alphabet = string.ascii_letters + string.digits + "!@#$%"
            password = "".join(secrets.choice(alphabet) for _ in range(16))
        await message.answer(f"🔑 `{password}`", reply_markup=back_kb(lang), parse_mode="Markdown")
        return True
    return False


def _todo_texts(todos):
    out = []
    for t in todos:
        if isinstance(t, dict):
            out.append(t.get("text", str(t)))
        else:
            out.append(getattr(t, "text", str(t)))
    return out


def _note_texts(notes):
    out = []
    for n in notes:
        if isinstance(n, dict):
            out.append(n.get("text", str(n)))
        else:
            out.append(getattr(n, "text", str(n)))
    return out


@router.message(DailyStates.waiting_timer)
async def msg_timer(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    parsed = _parse_duration(message.text or "")
    data = await state.get_data()
    await state.clear()
    if not parsed:
        await message.answer(_t(lang, "invalid_duration"), reply_markup=back_kb(lang))
        return
    seconds, rest = parsed
    label = rest or _t(lang, "timer")
    if data.get("is_alarm"):
        label = f"⏰ {_t(lang, 'alarm')}: {label}"
    asyncio.create_task(_sleep_then_send(message.bot, message.chat.id, f"⏰ {label}", seconds))
    await message.answer(_t(lang, "timer_set").format(seconds=seconds), reply_markup=back_kb(lang))


@router.message(DailyStates.waiting_reminder)
async def msg_reminder(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    parsed = _parse_duration(message.text or "")
    await state.clear()
    if not parsed:
        await message.answer(_t(lang, "invalid_duration"), reply_markup=back_kb(lang))
        return
    seconds, rest = parsed
    text = rest or _t(lang, "reminder")
    remind_at = int(time.time()) + seconds
    try:
        add_reminder(message.from_user.id, text, remind_at)
    except Exception as exc:
        log_error("reminder_add", str(exc))
    # The background loop delivers it; the task is a belt-and-braces
    # fallback in case the loop is not running in this process.
    asyncio.create_task(_sleep_then_send(message.bot, message.chat.id, f"⏰ {_t(lang, 'reminder')}: {text}", seconds))
    await message.answer(_t(lang, "reminder_set").format(seconds=seconds), reply_markup=back_kb(lang))


@router.callback_query(F.data == "stopwatch_stop")
async def cb_stopwatch_stop(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    data = await state.get_data()
    start = data.get("stopwatch_start")
    await state.clear()
    if not start:
        await callback.answer(_t(lang, "stopwatch_not_running"))
        return
    elapsed = time.time() - start
    await callback.answer()
    try:
        await callback.message.edit_text(
            _t(lang, "stopwatch_result").format(seconds=round(elapsed, 1)),
            reply_markup=back_kb(lang),
        )
    except Exception:
        await callback.message.answer(
            _t(lang, "stopwatch_result").format(seconds=round(elapsed, 1)),
            reply_markup=back_kb(lang),
        )


@router.message(DailyStates.waiting_todo)
async def msg_todo(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not message.text:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    try:
        add_todo(message.from_user.id, message.text.strip())
    except Exception as exc:
        log_error("todo_add", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return
    await message.answer(_t(lang, "saved"), reply_markup=back_kb(lang))


@router.message(DailyStates.waiting_note)
async def msg_note(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not message.text:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    try:
        add_note(message.from_user.id, message.text.strip())
    except Exception as exc:
        log_error("note_add", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return
    await message.answer(_t(lang, "saved"), reply_markup=back_kb(lang))


@router.message(DailyStates.waiting_hijri)
async def msg_hijri(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    try:
        year, month, day = (int(p) for p in (message.text or "").strip().split("-"))
        from hijri_converter import Gregorian
        hijri = Gregorian(year, month, day).to_hijri()
        text = f"🌙 {year}-{month:02d}-{day:02d} = {hijri.day}-{hijri.month}-{hijri.year} AH"
    except Exception as exc:
        log_error("hijri_convert", str(exc))
        text = _t(lang, "invalid_date")
    await message.answer(text, reply_markup=back_kb(lang))


@router.message(DailyStates.waiting_jalali)
async def msg_jalali(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    try:
        year, month, day = (int(p) for p in (message.text or "").strip().split("-"))
        import jdatetime
        jalali = jdatetime.date.fromgregorian(day=day, month=month, year=year)
        text = f"☀️ {year}-{month:02d}-{day:02d} = {jalali.year}/{jalali.month}/{jalali.day}"
    except Exception as exc:
        log_error("jalali_convert", str(exc))
        text = _t(lang, "invalid_date")
    await message.answer(text, reply_markup=back_kb(lang))
