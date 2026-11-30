"""Telegram group management (tools 156-171).

Works only in groups / supergroups.  The group-facing message handlers
(welcome, goodbye, auto-reply, word filter, link blocking, anti-spam)
live on this router; the per-tool entry points are the exported
``handle_group_tool`` / ``handle_group_input`` functions, called by
handlers.tools_handler (the only router that registers ``tool:<id>``),
so no callback is handled twice.
"""
import re
import time
from collections import defaultdict

from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database import get_group_setting, get_language, log_error, set_group_setting
from keyboards.main_menu import back_kb
from utils.i18n import get_text

router = Router()

# Flood tracking: chat_id -> user_id -> list of message timestamps.
_flood: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
# Users already warned in this chat, to avoid warning spam.
_warned: set[tuple[int, int]] = set()

GROUP_TOOL_IDS = set(range(156, 172))


class GroupStates(StatesGroup):
    waiting_welcome = State()
    waiting_rules = State()
    waiting_reply_trigger = State()
    waiting_filter_word = State()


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


def _setting(chat_id: int, key: str, default: str = "") -> str:
    try:
        value = get_group_setting(chat_id, key)
    except Exception:
        value = None
    return value if value not in (None, "") else default


def _is_group(message: Message) -> bool:
    return message.chat.type in ("group", "supergroup")


async def _is_admin(message: Message, user_id: int) -> bool:
    try:
        member = await message.bot.get_chat_member(message.chat.id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)
    except Exception:
        return False


async def _is_bot_admin(message: Message) -> bool:
    try:
        me = await message.bot.get_me()
        return await _is_admin(message, me.id)
    except Exception:
        return False


# ------------------------------------------------------------ tool entry points

async def handle_group_tool(tool_id: int, message: Message, lang: str, state: FSMContext) -> bool:
    """Run a group tool (156-171). ``message`` is the chat message to reply
    to. Returns True if handled. Most of these only make sense in a group;
    in a private chat the user gets an explanation instead."""
    if not _is_group(message):
        await message.answer(_t(lang, "group_only"), reply_markup=back_kb(lang))
        return True
    chat_id = message.chat.id

    if tool_id == 156:  # Welcome messages — view / set
        current = _setting(chat_id, "welcome", _t(lang, "welcome_default"))
        await state.set_state(GroupStates.waiting_welcome)
        await message.answer(
            f"{_t(lang, 'current_welcome')}\n{current}\n\n{_t(lang, 'send_new_welcome')}",
            reply_markup=back_kb(lang),
        )
        return True
    if tool_id == 157:  # Goodbye messages
        current = _setting(chat_id, "goodbye", _t(lang, "goodbye_default"))
        await state.set_state(GroupStates.waiting_welcome)
        await state.update_data(goodbye=True)
        await message.answer(
            f"{_t(lang, 'current_goodbye')}\n{current}\n\n{_t(lang, 'send_new_goodbye')}",
            reply_markup=back_kb(lang),
        )
        return True
    if tool_id == 158:  # Automatic replies — set a trigger -> reply pair
        await state.set_state(GroupStates.waiting_reply_trigger)
        await message.answer(_t(lang, "send_reply_trigger"), reply_markup=back_kb(lang))
        return True
    if tool_id == 159:  # Anti-spam info / toggle
        enabled = _setting(chat_id, "antispam", "on") == "on"
        set_group_setting(chat_id, "antispam", "off" if enabled else "on")
        await message.answer(
            _t(lang, "antispam_off" if enabled else "antispam_on"), reply_markup=back_kb(lang)
        )
        return True
    if tool_id == 160:  # Block links toggle
        enabled = _setting(chat_id, "block_links", "off") == "on"
        set_group_setting(chat_id, "block_links", "off" if enabled else "on")
        await message.answer(
            _t(lang, "block_links_off" if enabled else "block_links_on"), reply_markup=back_kb(lang)
        )
        return True
    if tool_id in (161, 162, 163, 166, 168):  # ban/unban/delete/pin/restrict
        await message.answer(_t(lang, "use_group_command"), reply_markup=back_kb(lang))
        return True
    if tool_id == 164:  # Member counter
        try:
            count = await message.bot.get_chat_member_count(chat_id)
            await message.answer(_t(lang, "member_count").format(count=count), reply_markup=back_kb(lang))
        except Exception as exc:
            log_error("group_members", str(exc))
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return True
    if tool_id == 165:  # Group rules
        rules = _setting(chat_id, "rules", _t(lang, "no_rules"))
        await state.set_state(GroupStates.waiting_rules)
        await message.answer(
            f"{_t(lang, 'current_rules')}\n{rules}\n\n{_t(lang, 'send_new_rules')}",
            reply_markup=back_kb(lang),
        )
        return True
    if tool_id == 167:  # Word filter — add a word
        await state.set_state(GroupStates.waiting_filter_word)
        await message.answer(_t(lang, "send_filter_word"), reply_markup=back_kb(lang))
        return True
    if tool_id == 169:  # Admin management — list admins
        try:
            admins = await message.bot.get_chat_administrators(chat_id)
            names = [a.user.first_name for a in admins]
            await message.answer(
                _t(lang, "group_admins") + "\n• " + "\n• ".join(names), reply_markup=back_kb(lang)
            )
        except Exception as exc:
            log_error("group_admins", str(exc))
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return True
    if tool_id == 170:  # Complaint system
        await message.answer(_t(lang, "complaint_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 171:  # Notification system toggle
        enabled = _setting(chat_id, "notifications", "on") == "on"
        set_group_setting(chat_id, "notifications", "off" if enabled else "on")
        await message.answer(
            _t(lang, "notifications_off" if enabled else "notifications_on"),
            reply_markup=back_kb(lang),
        )
        return True
    return False


@router.message(GroupStates.waiting_welcome)
async def msg_set_welcome(message: Message, state: FSMContext) -> None:
    if not _is_group(message) or not message.text:
        await state.clear()
        return
    data = await state.get_data()
    key = "goodbye" if data.get("goodbye") else "welcome"
    try:
        set_group_setting(message.chat.id, key, message.text)
    except Exception as exc:
        log_error("group_setting", str(exc))
    await state.clear()
    await message.answer(_t(_lang(message.from_user.id), "saved"), reply_markup=back_kb(_lang(message.from_user.id)))


@router.message(GroupStates.waiting_rules)
async def msg_set_rules(message: Message, state: FSMContext) -> None:
    if not _is_group(message) or not message.text:
        await state.clear()
        return
    try:
        set_group_setting(message.chat.id, "rules", message.text)
    except Exception as exc:
        log_error("group_setting", str(exc))
    await state.clear()
    await message.answer(_t(_lang(message.from_user.id), "saved"))


@router.message(GroupStates.waiting_filter_word)
async def msg_add_filter_word(message: Message, state: FSMContext) -> None:
    if not _is_group(message) or not message.text:
        await state.clear()
        return
    word = message.text.strip().lower()
    existing = _setting(message.chat.id, "filter_words", "")
    words = {w for w in existing.split(",") if w}
    words.add(word)
    try:
        set_group_setting(message.chat.id, "filter_words", ",".join(sorted(words)))
    except Exception as exc:
        log_error("group_setting", str(exc))
    await state.clear()
    await message.answer(_t(_lang(message.from_user.id), "saved"))


@router.message(GroupStates.waiting_reply_trigger)
async def msg_reply_trigger(message: Message, state: FSMContext) -> None:
    """First message = trigger word; the next message is the reply text."""
    if not _is_group(message) or not message.text:
        await state.clear()
        return
    data = await state.get_data()
    if not data.get("reply_trigger"):
        await state.update_data(reply_trigger=message.text.strip().lower())
        await message.answer(_t(_lang(message.from_user.id), "send_reply_text"))
        return
    trigger = data["reply_trigger"]
    existing = _setting(message.chat.id, "auto_replies", "")
    pairs = dict(
        p.split("=", 1) for p in existing.split("\n") if "=" in p
    ) if existing else {}
    pairs[trigger] = message.text
    try:
        set_group_setting(
            message.chat.id, "auto_replies",
            "\n".join(f"{k}={v}" for k, v in pairs.items()),
        )
    except Exception as exc:
        log_error("group_setting", str(exc))
    await state.clear()
    await message.answer(_t(_lang(message.from_user.id), "saved"))


# ------------------------------------------------------------ group commands

@router.message(Command("ban"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_ban(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    if not await _is_bot_admin(message):
        await message.answer(_t(lang, "bot_not_admin"))
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if target is None:
        await message.answer(_t(lang, "reply_to_ban"))
        return
    try:
        await message.bot.ban_chat_member(message.chat.id, target.id)
        await message.answer(_t(lang, "user_banned").format(name=target.first_name))
    except Exception as exc:
        log_error("group_ban", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("unban"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_unban(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(_t(lang, "send_user_id"))
        return
    try:
        await message.bot.unban_chat_member(message.chat.id, int(parts[1]))
        await message.answer(_t(lang, "user_unbanned"))
    except Exception as exc:
        log_error("group_unban", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("delete"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_delete(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if message.reply_to_message is None:
        await message.answer(_t(lang, "reply_to_delete"))
        return
    try:
        await message.bot.delete_message(message.chat.id, message.reply_to_message.message_id)
        await message.delete()
    except Exception as exc:
        log_error("group_delete", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("pin"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_pin(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    if message.reply_to_message is None:
        await message.answer(_t(lang, "reply_to_pin"))
        return
    try:
        await message.bot.pin_chat_message(message.chat.id, message.reply_to_message.message_id)
        await message.answer(_t(lang, "pinned"))
    except Exception as exc:
        log_error("group_pin", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("rules"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_rules(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    rules = _setting(message.chat.id, "rules", _t(lang, "no_rules"))
    await message.answer(f"📜 {_t(lang, 'group_rules')}\n\n{rules}")


@router.message(Command("members"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_members(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    try:
        count = await message.bot.get_chat_member_count(message.chat.id)
        await message.answer(_t(lang, "member_count").format(count=count))
    except Exception as exc:
        log_error("group_members", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("restrict"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_restrict(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    if message.reply_to_message is None:
        await message.answer(_t(lang, "reply_to_restrict"))
        return
    try:
        from aiogram.types import ChatPermissions
        await message.bot.restrict_chat_member(
            message.chat.id, message.reply_to_message.from_user.id,
            permissions=ChatPermissions(can_send_messages=False),
        )
        await message.answer(_t(lang, "user_restricted"))
    except Exception as exc:
        log_error("group_restrict", str(exc))
        await message.answer(_t(lang, "error"))


@router.message(Command("setwelcome"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_setwelcome(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    await state.set_state(GroupStates.waiting_welcome)
    await message.answer(_t(lang, "send_new_welcome"))


@router.message(Command("setrules"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_setrules(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not await _is_admin(message, message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    await state.set_state(GroupStates.waiting_rules)
    await message.answer(_t(lang, "send_new_rules"))


# ------------------------------------------------------------ group events

@router.message(F.chat.type.in_({"group", "supergroup"}), F.new_chat_members)
async def on_new_members(message: Message) -> None:
    """Welcome new members (156) and restrict brand-new members if enabled (168)."""
    template = _setting(message.chat.id, "welcome", "")
    for member in message.new_chat_members:
        if member.is_bot:
            continue
        if template:
            text = template.replace("{name}", member.first_name).replace("{username}", f"@{member.username}" if member.username else member.first_name)
            try:
                await message.answer(text)
            except Exception:
                pass
        if _setting(message.chat.id, "restrict_new", "off") == "on":
            try:
                from aiogram.types import ChatPermissions
                await message.bot.restrict_chat_member(
                    message.chat.id, member.id,
                    permissions=ChatPermissions(can_send_messages=False),
                )
            except Exception:
                pass


@router.message(F.chat.type.in_({"group", "supergroup"}), F.left_chat_member)
async def on_left_member(message: Message) -> None:
    """Goodbye message (157)."""
    template = _setting(message.chat.id, "goodbye", "")
    member = message.left_chat_member
    if template and member and not member.is_bot:
        text = template.replace("{name}", member.first_name)
        try:
            await message.answer(text)
        except Exception:
            pass


@router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def on_group_text(message: Message) -> None:
    """Word filter (167), link blocking (160), auto-replies (158),
    anti-spam flood control (159). Runs last among group handlers."""
    if message.from_user is None or message.from_user.is_bot or not message.text:
        return
    chat_id = message.chat.id
    user_id = message.from_user.id
    text = message.text
    lowered = text.lower()

    # Word filter: delete offending messages.
    filter_words = [w for w in _setting(chat_id, "filter_words", "").split(",") if w]
    if any(w in lowered for w in filter_words):
        try:
            await message.delete()
        except Exception:
            pass
        return

    # Block links.
    if _setting(chat_id, "block_links", "off") == "on":
        if re.search(r"https?://|t\.me/|www\.", lowered):
            try:
                await message.delete()
            except Exception:
                pass
            return

    # Anti-spam: more than 5 messages in 10 seconds -> warn, then restrict.
    if _setting(chat_id, "antispam", "on") == "on":
        now = time.time()
        stamps = [t for t in _flood[chat_id][user_id] if now - t < 10]
        stamps.append(now)
        _flood[chat_id][user_id] = stamps
        if len(stamps) > 5:
            _flood[chat_id][user_id] = []
            key = (chat_id, user_id)
            try:
                if key not in _warned:
                    _warned.add(key)
                    await message.answer(_t(_lang(user_id), "spam_warning"))
                else:
                    _warned.discard(key)
                    from aiogram.types import ChatPermissions
                    await message.bot.restrict_chat_member(
                        chat_id, user_id,
                        permissions=ChatPermissions(can_send_messages=False),
                    )
            except Exception:
                pass
            return

    # Auto-replies (exact trigger match, case-insensitive).
    replies_raw = _setting(chat_id, "auto_replies", "")
    if replies_raw:
        pairs = dict(p.split("=", 1) for p in replies_raw.split("\n") if "=" in p)
        reply = pairs.get(lowered.strip())
        if reply:
            try:
                await message.answer(reply)
            except Exception:
                pass
