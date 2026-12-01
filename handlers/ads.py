"""Advertisement Management System (admin-only management).

Ads appear ONLY in the main menu, below the main-menu buttons, as a
separate message. They never appear before/during/after a service or
in any other menu.

Click honesty: Telegram URL buttons open the link directly and Telegram
does NOT tell the bot about that tap, so a direct URL-button click can
never be counted. The ad is therefore shown with a callback button
(labelled with the advertiser's button text); tapping it records ONE
counted click (deduped per user per ad per hour) and then reveals the
real URL button. Impressions are counted only when the ad message is
actually sent.
"""
import asyncio
import datetime
import html

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

from config import ADMIN_ID
from database import (
    create_ad, create_ad_payment, create_advertiser, delete_ad,
    delete_advertiser, expire_ads, get_ad, get_ad_revenue_stats,
    get_ad_setting, get_ad_settings, get_ad_stats, get_advertiser,
    get_advertiser_detail, get_language, get_next_ad_for_user,
    list_ad_payments, list_advertisers, list_ads, log_admin_action,
    record_ad_click, record_ad_view, set_ad_payment_status, set_ad_setting,
    set_ad_status, update_ad, update_advertiser, validate_ad_url,
)
from keyboards.main_menu import back_kb
from utils.i18n import get_text

router = Router()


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


def _esc(s) -> str:
    return html.escape(str(s or ""), quote=False)


def _ad_ctr(ad: dict) -> float:
    imp = int(ad.get("impressions") or 0)
    clk = int(ad.get("clicks") or 0)
    return round(100.0 * clk / imp, 2) if imp else 0.0


def _ad_line(ad: dict, lang: str) -> str:
    status = "✅" if ad.get("status") == "active" else "⏸️"
    return (
        f"{status} #{ad['id']} — {_esc(ad.get('title'))}\n"
        f"   {_t(lang, 'ad_impressions')}: {ad.get('impressions', 0)} · "
        f"{_t(lang, 'ad_clicks')}: {ad.get('clicks', 0)} · "
        f"CTR: {_ad_ctr(ad)}% · {_t(lang, 'ad_priority')}: {ad.get('priority', 0)} · "
        f"{_t(lang, 'ad_price')}: {ad.get('price', 0)}"
    )


def _ad_text(ad: dict, lang: str) -> str:
    """Exactly what users see (Sponsored label, title, description)."""
    parts = [
        f"📢 {_t(lang, 'ad_sponsored')}",
        "",
        f"<b>{_esc(ad.get('title'))}</b>",
    ]
    if ad.get("description"):
        parts.append(_esc(ad["description"]))
    return "\n".join(parts)


def _ad_kb(ad: dict, lang: str, reveal_url: bool = False) -> InlineKeyboardMarkup:
    """Before a click: the CTA button is a callback (countable).
    After a click: the real URL button is revealed."""
    if reveal_url:
        return InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=_esc(ad.get("button_text") or "🔗 Open"),
                                 url=ad["url"]),
        ]])
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=_esc(ad.get("button_text") or _t(lang, "ad_view")),
            callback_data=f"ad_click:{ad['id']}",
        ),
    ]])


def _ads_menu_kb(lang: str) -> InlineKeyboardMarkup:
    b = lambda key, cb: InlineKeyboardButton(text=_t(lang, key), callback_data=cb)
    rows = [
        [b("ad_menu_add", "ads:add"), b("ad_menu_all", "ads:list")],
        [b("ad_menu_active", "ads:active"), b("ad_menu_inactive", "ads:inactive")],
        [b("ad_menu_edit", "ads:edit"), b("ad_menu_delete", "ads:delete")],
        [b("ad_menu_activate", "ads:activate"), b("ad_menu_deactivate", "ads:deactivate")],
        [b("ad_menu_preview", "ads:preview"), b("ad_menu_stats", "ads:stats")],
        [b("ad_menu_settings", "ads:settings"), b("ad_menu_revenue", "ads:revenue")],
        [b("ad_menu_advertisers", "ads:advertisers"), b("ad_menu_payments", "ads:payments")],
        [InlineKeyboardButton(text=_t(lang, "back"), callback_data="tool:193")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def show_main_menu_ad(target: Message, user_id: int, lang: str) -> bool:
    """Show ONE ad below the main menu. Returns True if one was sent.
    Call only from main-menu entry points. Impression is recorded only
    after the message is actually sent."""
    try:
        await asyncio.to_thread(expire_ads)
        ad = await asyncio.to_thread(get_next_ad_for_user, user_id)
    except Exception:
        return False
    if not ad:
        return False
    try:
        await target.answer(_ad_text(ad, lang), reply_markup=_ad_kb(ad, lang))
    except Exception:
        return False
    try:
        await asyncio.to_thread(record_ad_view, int(ad["id"]), int(user_id))
    except Exception:
        pass
    return True


# ---------------------------------------------------------------- display: click
@router.callback_query(F.data.startswith("ad_click:"))
async def cb_ad_click(callback: CallbackQuery) -> None:
    lang = _lang(callback.from_user.id)
    try:
        ad_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer()
        return
    ad = await asyncio.to_thread(get_ad, ad_id)
    if not ad:
        await callback.answer(_t(lang, "ad_not_found"), show_alert=True)
        return
    counted = await asyncio.to_thread(record_ad_click, ad_id, callback.from_user.id)
    await callback.answer(
        _t(lang, "ad_click_counted") if counted else _t(lang, "ad_click_already"),
        show_alert=False,
    )
    try:
        await callback.message.edit_reply_markup(reply_markup=_ad_kb(ad, lang, reveal_url=True))
    except Exception:
        pass


# ---------------------------------------------------------------- admin menu
@router.message(Command("ads"))
async def cmd_ads(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not _is_admin(message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return
    await message.answer(_t(lang, "ad_menu_title"), reply_markup=_ads_menu_kb(lang))


@router.callback_query(F.data == "ads_menu")
async def cb_ads_menu(callback: CallbackQuery) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    await callback.answer()
    try:
        await callback.message.edit_text(_t(lang, "ad_menu_title"),
                                         reply_markup=_ads_menu_kb(lang))
    except Exception:
        await callback.message.answer(_t(lang, "ad_menu_title"),
                                      reply_markup=_ads_menu_kb(lang))


@router.callback_query(F.data.startswith("ads:"))
async def cb_ads_section(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    section = callback.data.split(":", 1)[1]
    await callback.answer()
    msg = callback.message
    if section == "add":
        await state.clear()
        await state.set_state(AdWizard.title)
        await msg.answer(_t(lang, "ad_ask_title"), reply_markup=back_kb(lang))
    elif section in ("list", "active", "inactive"):
        status = {"list": None, "active": "active", "inactive": "inactive"}[section]
        ads = await asyncio.to_thread(list_ads, status)
        if not ads:
            await msg.answer(_t(lang, "ad_no_ads"), reply_markup=back_kb(lang))
            return
        lines = [_t(lang, "ad_menu_all")] + [_ad_line(a, lang) for a in ads[:20]]
        await msg.answer("\n\n".join(lines)[:3800], reply_markup=back_kb(lang))
    elif section in ("edit", "delete", "activate", "deactivate", "preview"):
        await state.clear()
        await state.update_data(ad_action=section)
        await state.set_state(AdAskId.waiting_id)
        await msg.answer(_t(lang, f"ad_ask_id_{section}"), reply_markup=back_kb(lang))
    elif section == "stats":
        await msg.answer(await asyncio.to_thread(_stats_text, lang),
                         reply_markup=back_kb(lang))
    elif section == "settings":
        await msg.answer(await asyncio.to_thread(_settings_text, lang),
                         reply_markup=_settings_kb(lang))
    elif section == "revenue":
        await msg.answer(await asyncio.to_thread(_revenue_text, lang),
                         reply_markup=back_kb(lang))
    elif section == "advertisers":
        await msg.answer(await asyncio.to_thread(_advertisers_text, lang),
                         reply_markup=_advertisers_kb(lang))
    elif section == "payments":
        await msg.answer(await asyncio.to_thread(_payments_text, lang),
                         reply_markup=_payments_kb(lang))


def _stats_text(lang: str) -> str:
    s = get_ad_stats()
    lines = [
        f"📊 {_t(lang, 'ad_stats_title')}",
        f"{_t(lang, 'ad_total')}: {s['total']} · "
        f"{_t(lang, 'ad_active')}: {s['active']} · "
        f"{_t(lang, 'ad_inactive')}: {s['inactive']}",
        f"{_t(lang, 'ad_impressions')}: {s['total_impressions']} "
        f"({_t(lang, 'ad_unique')}: {s['unique_impressions']})",
        f"{_t(lang, 'ad_clicks')}: {s['total_clicks']} · CTR: {s['ctr']}%",
        f"{_t(lang, 'ad_daily')}: {s['daily_impressions']} 👁 / {s['daily_clicks']} 🖱",
        f"{_t(lang, 'ad_monthly')}: {s['monthly_impressions']} 👁 / {s['monthly_clicks']} 🖱",
        "",
        f"{_t(lang, 'ad_performance')}:",
    ]
    for a in s["per_ad"][:10]:
        lines.append(f"• #{a['id']} {_esc(a['title'])} — "
                     f"{a['impressions']} 👁, {a['clicks']} 🖱, CTR {a['ctr']}%")
    return "\n".join(lines)


def _settings_text(lang: str) -> str:
    s = get_ad_settings()
    lines = [f"⚙️ {_t(lang, 'ad_settings_title')}"]
    for key in ("ads_enabled", "max_ads_per_user_per_day", "rotation",
                "default_duration_days", "max_daily_impressions",
                "max_total_impressions", "auto_expire", "display_mode"):
        lines.append(f"• {key}: {s.get(key, '?')}")
    lines.append("")
    lines.append(_t(lang, "ad_settings_hint"))
    return "\n".join(lines)


def _settings_kb(lang: str) -> InlineKeyboardMarkup:
    rows = []
    for key in ("ads_enabled", "max_ads_per_user_per_day", "rotation",
                "default_duration_days", "max_daily_impressions",
                "max_total_impressions", "auto_expire", "display_mode"):
        rows.append([InlineKeyboardButton(text=key, callback_data=f"ads_set:{key}")])
    rows.append([InlineKeyboardButton(text=_t(lang, "back"), callback_data="ads_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _revenue_text(lang: str) -> str:
    r = get_ad_revenue_stats()
    lines = [
        f"💰 {_t(lang, 'ad_revenue_title')}",
        f"{_t(lang, 'ad_total_revenue')}: {r['total_revenue']}",
        f"{_t(lang, 'ad_today_revenue')}: {r['today_revenue']}",
        f"{_t(lang, 'ad_monthly_revenue')}: {r['monthly_revenue']}",
        f"{_t(lang, 'ad_pending_payments')}: {r['pending']} ({r['pending_count']})",
        f"{_t(lang, 'ad_completed_payments')}: {r['completed']} ({r['completed_count']})",
        "",
        f"{_t(lang, 'ad_payment_history')}:",
    ]
    for p in r["history"]:
        lines.append(f"• #{p['id']} {p['amount']} {p.get('method', '')} — "
                     f"{p['status']} · {p.get('payment_date', '')} · {p.get('reference', '')}")
    if not r["history"]:
        lines.append(_t(lang, "no_data"))
    return "\n".join(lines)


def _advertisers_text(lang: str) -> str:
    advs = list_advertisers()
    lines = [f"👥 {_t(lang, 'ad_advertisers_title')}"]
    for a in advs[:20]:
        lines.append(f"• #{a['id']} {_esc(a['name'])} — "
                     f"{_t(lang, 'ad_balance')}: {a.get('balance', 0)} · "
                     f"{_esc(a.get('contact', ''))} {a.get('phone', '')}")
    if not advs:
        lines.append(_t(lang, "no_data"))
    return "\n".join(lines)


def _advertisers_kb(lang: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=_t(lang, "ad_adv_add"), callback_data="adv:add"),
         InlineKeyboardButton(text=_t(lang, "ad_adv_list"), callback_data="adv:list")],
    ]
    for a in list_advertisers()[:10]:
        rows.append([InlineKeyboardButton(
            text=f"#{a['id']} {_esc(a['name'])}", callback_data=f"adv:detail:{a['id']}")])
    rows.append([InlineKeyboardButton(text=_t(lang, "back"), callback_data="ads_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _payments_text(lang: str) -> str:
    pays = list_ad_payments(limit=10)
    lines = [f"💳 {_t(lang, 'ad_payments_title')}"]
    for p in pays:
        lines.append(f"• #{p['id']} {p['amount']} {p.get('method', '')} — "
                     f"{p['status']} · {p.get('payment_date', '')}")
    if not pays:
        lines.append(_t(lang, "no_data"))
    lines.append("")
    lines.append(_t(lang, "ad_payments_hint"))
    return "\n".join(lines)


def _payments_kb(lang: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=_t(lang, "ad_pay_add"), callback_data="pay:add"),
         InlineKeyboardButton(text=_t(lang, "ad_pay_list"), callback_data="pay:list")],
    ]
    for p in list_ad_payments(status="pending", limit=5):
        rows.append([InlineKeyboardButton(
            text=f"#{p['id']} {p['amount']} — {_t(lang, 'ad_pay_confirm')}",
            callback_data=f"pay:confirm:{p['id']}")])
        rows.append([InlineKeyboardButton(
            text=f"#{p['id']} — {_t(lang, 'ad_pay_reject')}",
            callback_data=f"pay:reject:{p['id']}")])
    rows.append([InlineKeyboardButton(text=_t(lang, "back"), callback_data="ads_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------------------------------------------------------- FSM states
class AdWizard(StatesGroup):
    title = State()
    description = State()
    button_text = State()
    url = State()
    start_date = State()
    end_date = State()
    daily_limit = State()
    total_limit = State()
    priority = State()
    price = State()
    status = State()


class AdAskId(StatesGroup):
    waiting_id = State()


class AdEditValue(StatesGroup):
    waiting_value = State()


class AdSettingsValue(StatesGroup):
    waiting_value = State()


class AdvWizard(StatesGroup):
    name = State()
    contact = State()
    phone = State()
    email = State()


class AdvEditValue(StatesGroup):
    waiting_value = State()


class PayWizard(StatesGroup):
    ad_id = State()
    amount = State()
    method = State()
    reference = State()
    date = State()


def _parse_int(text, default=None):
    s = (text or "").strip().lower()
    if s in ("", "-", "skip", "none", "0") and default is None:
        return None
    try:
        return int(float(s))
    except Exception:
        return "invalid"


def _parse_float(text, default=0.0):
    try:
        return float((text or "").strip())
    except Exception:
        return "invalid"


def _parse_date_input(text):
    s = (text or "").strip().lower()
    if s in ("", "-", "skip", "none"):
        return None
    if s in ("today", "now"):
        return datetime.date.today().isoformat()
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%d").date().isoformat()
    except Exception:
        return "invalid"


def _wizard_summary(data: dict, lang: str) -> str:
    lines = [f"📢 {_t(lang, 'ad_confirm_title')}"]
    for key, label in (("title", "ad_title"), ("description", "ad_description"),
                       ("button_text", "ad_button_text"), ("url", "ad_url"),
                       ("start_date", "ad_start_date"), ("end_date", "ad_end_date"),
                       ("daily_limit", "ad_daily_limit"),
                       ("total_limit", "ad_total_limit"),
                       ("priority", "ad_priority"), ("price", "ad_price"),
                       ("status", "ad_status")):
        lines.append(f"• {_t(lang, label)}: {_esc(data.get(key) if data.get(key) is not None else '—')}")
    return "\n".join(lines)


def _confirm_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=_t(lang, "ad_confirm"), callback_data="ad_confirm"),
        InlineKeyboardButton(text=_t(lang, "ad_edit_restart"), callback_data="ad_edit_restart"),
        InlineKeyboardButton(text=_t(lang, "ad_cancel"), callback_data="ad_cancel"),
    ]])


async def _deny_if_not_admin(message: Message, lang: str) -> bool:
    if not _is_admin(message.from_user.id):
        await message.answer(_t(lang, "admin_only"))
        return True
    return False


# --- Add wizard: one handler per step, in order ---
@router.message(AdWizard.title)
async def w_title(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    if not (message.text or "").strip():
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(title=message.text.strip())
    await state.set_state(AdWizard.description)
    await message.answer(_t(lang, "ad_ask_description"))


@router.message(AdWizard.description)
async def w_description(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(description=(message.text or "").strip())
    await state.set_state(AdWizard.button_text)
    await message.answer(_t(lang, "ad_ask_button_text"))


@router.message(AdWizard.button_text)
async def w_button_text(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(button_text=(message.text or "").strip() or "🔗 Open")
    await state.set_state(AdWizard.url)
    await message.answer(_t(lang, "ad_ask_url"))


@router.message(AdWizard.url)
async def w_url(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    url = (message.text or "").strip()
    if not validate_ad_url(url):
        await message.answer(_t(lang, "ad_invalid_url"))
        return
    await state.update_data(url=url)
    await state.set_state(AdWizard.start_date)
    await message.answer(_t(lang, "ad_ask_start_date"))


@router.message(AdWizard.start_date)
async def w_start_date(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    d = _parse_date_input(message.text)
    if d == "invalid":
        await message.answer(_t(lang, "ad_invalid_date"))
        return
    await state.update_data(start_date=d)
    await state.set_state(AdWizard.end_date)
    await message.answer(_t(lang, "ad_ask_end_date"))


@router.message(AdWizard.end_date)
async def w_end_date(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    d = _parse_date_input(message.text)
    if d == "invalid":
        await message.answer(_t(lang, "ad_invalid_date"))
        return
    data = await state.get_data()
    if d and data.get("start_date") and d < data["start_date"]:
        await message.answer(_t(lang, "ad_invalid_date"))
        return
    await state.update_data(end_date=d)
    await state.set_state(AdWizard.daily_limit)
    await message.answer(_t(lang, "ad_ask_daily_limit"))


@router.message(AdWizard.daily_limit)
async def w_daily_limit(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    v = _parse_int(message.text, default=None)
    if v == "invalid" or (isinstance(v, int) and v < 0):
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(daily_limit=v)
    await state.set_state(AdWizard.total_limit)
    await message.answer(_t(lang, "ad_ask_total_limit"))


@router.message(AdWizard.total_limit)
async def w_total_limit(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    v = _parse_int(message.text, default=None)
    if v == "invalid" or (isinstance(v, int) and v < 0):
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(total_limit=v)
    await state.set_state(AdWizard.priority)
    await message.answer(_t(lang, "ad_ask_priority"))


@router.message(AdWizard.priority)
async def w_priority(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    v = _parse_int(message.text, default=0)
    if v == "invalid":
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(priority=v or 0)
    await state.set_state(AdWizard.price)
    await message.answer(_t(lang, "ad_ask_price"))


@router.message(AdWizard.price)
async def w_price(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    v = _parse_float(message.text, default=0.0)
    if v == "invalid" or v < 0:
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(price=v)
    await state.set_state(AdWizard.status)
    await message.answer(_t(lang, "ad_ask_status"))


@router.message(AdWizard.status)
async def w_status(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    s = (message.text or "").strip().lower()
    status = "active" if s in ("active", "1", "yes", "on") else \
        "inactive" if s in ("inactive", "0", "no", "off") else None
    if status is None:
        await message.answer(_t(lang, "ad_ask_status"))
        return
    await state.update_data(status=status)
    data = await state.get_data()
    await message.answer(_wizard_summary(data, lang), reply_markup=_confirm_kb(lang))


@router.callback_query(F.data == "ad_confirm")
async def cb_ad_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    data = await state.get_data()
    await state.clear()
    try:
        ad_id = await asyncio.to_thread(
            create_ad, data.get("title"), data.get("description", ""),
            data.get("button_text", ""), data.get("url"),
            None, data.get("status", "active"), data.get("priority", 0),
            data.get("price", 0.0), data.get("daily_limit"),
            data.get("total_limit"), data.get("start_date"), data.get("end_date"))
    except Exception as exc:
        await callback.answer()
        await callback.message.answer(f"{_t(lang, 'error')}\n{exc}",
                                      reply_markup=back_kb(lang))
        return
    await asyncio.to_thread(log_admin_action, callback.from_user.id,
                            f"ad_created #{ad_id}: {data.get('title')}")
    await callback.answer()
    await callback.message.answer(_t(lang, "ad_created").format(id=ad_id),
                                  reply_markup=back_kb(lang))


@router.callback_query(F.data == "ad_edit_restart")
async def cb_ad_restart(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    await state.clear()
    await state.set_state(AdWizard.title)
    await callback.answer()
    await callback.message.answer(_t(lang, "ad_ask_title"), reply_markup=back_kb(lang))


@router.callback_query(F.data == "ad_cancel")
async def cb_ad_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    await state.clear()
    await callback.answer()
    await callback.message.answer(_t(lang, "cancelled"), reply_markup=back_kb(lang))


# --- Edit / delete / activate / deactivate / preview (by ID) ---
@router.message(AdAskId.waiting_id)
async def m_ad_ask_id(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    data = await state.get_data()
    action = data.get("ad_action", "preview")
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer(_t(lang, "invalid_input"))
        return
    ad_id = int(text)
    ad = await asyncio.to_thread(get_ad, ad_id)
    if not ad:
        await state.clear()
        await message.answer(_t(lang, "ad_not_found"), reply_markup=back_kb(lang))
        return
    if action == "preview":
        await state.clear()
        await message.answer(_ad_text(ad, lang), reply_markup=_ad_kb(ad, lang))
        return
    if action == "activate":
        await asyncio.to_thread(set_ad_status, ad_id, "active")
        await asyncio.to_thread(log_admin_action, message.from_user.id,
                                f"ad_activated #{ad_id}")
        await state.clear()
        warn = ""
        if ad.get("end_date") and str(ad["end_date"]) < datetime.date.today().isoformat():
            warn = "\n" + _t(lang, "ad_expired_warn")
        await message.answer(_t(lang, "ad_activated").format(id=ad_id) + warn,
                             reply_markup=back_kb(lang))
        return
    if action == "deactivate":
        await asyncio.to_thread(set_ad_status, ad_id, "inactive")
        await asyncio.to_thread(log_admin_action, message.from_user.id,
                                f"ad_deactivated #{ad_id}")
        await state.clear()
        await message.answer(_t(lang, "ad_deactivated").format(id=ad_id),
                             reply_markup=back_kb(lang))
        return
    if action == "delete":
        await state.update_data(ad_id=ad_id)
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=_t(lang, "ad_confirm"),
                                 callback_data=f"ad_del_yes:{ad_id}"),
            InlineKeyboardButton(text=_t(lang, "ad_cancel"),
                                 callback_data="ad_cancel"),
        ]])
        await message.answer(_t(lang, "ad_delete_confirm").format(id=ad_id, title=_esc(ad.get("title"))),
                             reply_markup=kb)
        return
    # edit: choose a field
    await state.update_data(ad_id=ad_id)
    await state.set_state(AdEditValue.waiting_value)
    fields = ("title", "description", "button_text", "url", "priority",
              "price", "daily_limit", "total_limit", "end_date")
    rows = [[InlineKeyboardButton(text=_t(lang, f"ad_{f}"),
                                  callback_data=f"ad_field:{f}")]
            for f in fields]
    await message.answer(_t(lang, "ad_choose_field"),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("ad_field:"))
async def cb_ad_field(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    field = callback.data.split(":", 1)[1]
    await state.update_data(edit_field=field)
    await callback.answer()
    await callback.message.answer(_t(lang, "ad_ask_new_value").format(field=field),
                                  reply_markup=back_kb(lang))


@router.message(AdEditValue.waiting_value)
async def m_ad_edit_value(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    data = await state.get_data()
    ad_id, field = data.get("ad_id"), data.get("edit_field")
    value = (message.text or "").strip()
    try:
        if field == "url" and not validate_ad_url(value):
            await message.answer(_t(lang, "ad_invalid_url"))
            return
        if field in ("priority", "daily_limit", "total_limit"):
            parsed = _parse_int(value, default=None)
            if parsed == "invalid":
                await message.answer(_t(lang, "invalid_input"))
                return
            value = parsed
        elif field == "price":
            parsed = _parse_float(value)
            if parsed == "invalid" or parsed < 0:
                await message.answer(_t(lang, "invalid_input"))
                return
            value = parsed
        elif field == "end_date":
            parsed = _parse_date_input(value)
            if parsed == "invalid":
                await message.answer(_t(lang, "ad_invalid_date"))
                return
            value = parsed
        ok = await asyncio.to_thread(update_ad, int(ad_id), **{field: value})
    except Exception as exc:
        await message.answer(f"{_t(lang, 'error')}\n{exc}", reply_markup=back_kb(lang))
        return
    await state.clear()
    await asyncio.to_thread(log_admin_action, message.from_user.id,
                            f"ad_edited #{ad_id} {field}={value}")
    await message.answer(_t(lang, "ad_updated").format(id=ad_id) if ok else _t(lang, "ad_not_found"),
                         reply_markup=back_kb(lang))


@router.callback_query(F.data.startswith("ad_del_yes:"))
async def cb_ad_delete_yes(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    ad_id = int(callback.data.split(":", 1)[1])
    await asyncio.to_thread(delete_ad, ad_id)
    await asyncio.to_thread(log_admin_action, callback.from_user.id,
                            f"ad_deleted #{ad_id}")
    await state.clear()
    await callback.answer()
    await callback.message.answer(_t(lang, "ad_deleted").format(id=ad_id),
                                  reply_markup=back_kb(lang))


# --- Settings editing ---
@router.callback_query(F.data.startswith("ads_set:"))
async def cb_ads_set(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    key = callback.data.split(":", 1)[1]
    await state.update_data(setting_key=key)
    await state.set_state(AdSettingsValue.waiting_value)
    await callback.answer()
    await callback.message.answer(
        _t(lang, "ad_setting_new_value").format(key=key,
            value=await asyncio.to_thread(get_ad_setting, key, "")),
        reply_markup=back_kb(lang))


@router.message(AdSettingsValue.waiting_value)
async def m_ads_set_value(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    data = await state.get_data()
    key = data.get("setting_key", "")
    value = (message.text or "").strip()
    if key in ("ads_enabled", "rotation", "auto_expire"):
        if value.lower() not in ("0", "1", "on", "off", "yes", "no", "true", "false"):
            await message.answer(_t(lang, "invalid_input"))
            return
        value = "1" if value.lower() in ("1", "on", "yes", "true") else "0"
    elif key in ("max_ads_per_user_per_day", "default_duration_days",
                 "max_daily_impressions", "max_total_impressions"):
        if not value.isdigit() or int(value) < 0:
            await message.answer(_t(lang, "invalid_input"))
            return
    elif key == "display_mode" and value not in ("rotate", "priority", "random"):
        await message.answer(_t(lang, "invalid_input"))
        return
    await asyncio.to_thread(set_ad_setting, key, value)
    await asyncio.to_thread(log_admin_action, message.from_user.id,
                            f"ad_setting {key}={value}")
    await state.clear()
    await message.answer(_t(lang, "saved"), reply_markup=back_kb(lang))


# ---------------------------------------------------------------- advertisers
@router.callback_query(F.data.startswith("adv:"))
async def cb_advertisers(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else "list"
    await callback.answer()
    if action == "add":
        await state.clear()
        await state.set_state(AdvWizard.name)
        await callback.message.answer(_t(lang, "ad_adv_ask_name"), reply_markup=back_kb(lang))
    elif action == "list":
        await callback.message.answer(await asyncio.to_thread(_advertisers_text, lang),
                                      reply_markup=_advertisers_kb(lang))
    elif action == "detail" and len(parts) > 2:
        detail = await asyncio.to_thread(get_advertiser_detail, int(parts[2]))
        if not detail:
            await callback.message.answer(_t(lang, "ad_adv_not_found"), reply_markup=back_kb(lang))
            return
        a = detail["advertiser"]
        lines = [
            f"👤 #{a['id']} {_esc(a['name'])}",
            f"{_t(lang, 'ad_adv_contact')}: {_esc(a.get('contact', ''))}",
            f"{_t(lang, 'ad_adv_phone')}: {_esc(a.get('phone', ''))}",
            f"{_t(lang, 'ad_adv_email')}: {_esc(a.get('email', ''))}",
            f"{_t(lang, 'ad_balance')}: {a.get('balance', 0)}",
            "",
            f"{_t(lang, 'ad_adv_campaigns')}:",
        ]
        for ad in detail["campaigns"][:10]:
            lines.append(f"• #{ad['id']} {_esc(ad.get('title'))} ({ad.get('status')})")
        lines.append("")
        lines.append(f"{_t(lang, 'ad_payment_history')}:")
        for p in detail["payments"][:5]:
            lines.append(f"• #{p['id']} {p['amount']} — {p['status']}")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=_t(lang, "ad_adv_edit"),
                                  callback_data=f"adv:edit:{a['id']}"),
             InlineKeyboardButton(text=_t(lang, "ad_adv_delete"),
                                  callback_data=f"adv:del:{a['id']}")],
            [InlineKeyboardButton(text=_t(lang, "back"), callback_data="ads:advertisers")],
        ])
        await callback.message.answer("\n".join(lines), reply_markup=kb)
    elif action == "edit" and len(parts) > 2:
        await state.clear()
        await state.update_data(adv_id=int(parts[2]), adv_field="name")
        await state.set_state(AdvEditValue.waiting_value)
        await callback.message.answer(_t(lang, "ad_adv_ask_new_name"), reply_markup=back_kb(lang))
    elif action == "del" and len(parts) > 2:
        adv_id = int(parts[2])
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=_t(lang, "ad_confirm"),
                                 callback_data=f"adv:delyes:{adv_id}"),
            InlineKeyboardButton(text=_t(lang, "ad_cancel"), callback_data="ad_cancel"),
        ]])
        await callback.message.answer(_t(lang, "ad_adv_delete_confirm").format(id=adv_id),
                                      reply_markup=kb)


@router.callback_query(F.data.startswith("adv:delyes:"))
async def cb_adv_delete_yes(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    adv_id = int(callback.data.split(":")[2])
    await asyncio.to_thread(delete_advertiser, adv_id)
    await asyncio.to_thread(log_admin_action, callback.from_user.id,
                            f"advertiser_deleted #{adv_id}")
    await state.clear()
    await callback.answer()
    await callback.message.answer(_t(lang, "ad_adv_deleted").format(id=adv_id),
                                  reply_markup=back_kb(lang))


@router.message(AdvWizard.name)
async def adv_name(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    if not (message.text or "").strip():
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(name=message.text.strip())
    await state.set_state(AdvWizard.contact)
    await message.answer(_t(lang, "ad_adv_ask_contact"))


@router.message(AdvWizard.contact)
async def adv_contact(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(contact=(message.text or "").strip())
    await state.set_state(AdvWizard.phone)
    await message.answer(_t(lang, "ad_adv_ask_phone"))


@router.message(AdvWizard.phone)
async def adv_phone(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(phone=(message.text or "").strip())
    await state.set_state(AdvWizard.email)
    await message.answer(_t(lang, "ad_adv_ask_email"))


@router.message(AdvWizard.email)
async def adv_email(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    data = await state.get_data()
    await state.clear()
    adv_id = await asyncio.to_thread(
        create_advertiser, data.get("name"), data.get("contact", ""),
        data.get("phone", ""), (message.text or "").strip())
    await asyncio.to_thread(log_admin_action, message.from_user.id,
                            f"advertiser_created #{adv_id}")
    await message.answer(_t(lang, "ad_adv_created").format(id=adv_id),
                         reply_markup=back_kb(lang))


@router.message(AdvEditValue.waiting_value)
async def adv_edit_value(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    data = await state.get_data()
    await state.clear()
    await asyncio.to_thread(update_advertiser, int(data.get("adv_id")),
                            name=(message.text or "").strip())
    await message.answer(_t(lang, "saved"), reply_markup=back_kb(lang))


# ---------------------------------------------------------------- payments
@router.callback_query(F.data.startswith("pay:"))
async def cb_payments(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    if not _is_admin(callback.from_user.id):
        await callback.answer(_t(lang, "admin_only"), show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else "list"
    await callback.answer()
    if action == "add":
        await state.clear()
        await state.set_state(PayWizard.ad_id)
        await callback.message.answer(_t(lang, "ad_pay_ask_ad_id"), reply_markup=back_kb(lang))
    elif action == "list":
        await callback.message.answer(await asyncio.to_thread(_payments_text, lang),
                                      reply_markup=_payments_kb(lang))
    elif action in ("confirm", "reject") and len(parts) > 2:
        pay_id = int(parts[2])
        status = "completed" if action == "confirm" else "rejected"
        ok = await asyncio.to_thread(set_ad_payment_status, pay_id, status)
        await asyncio.to_thread(log_admin_action, callback.from_user.id,
                                f"payment_{status} #{pay_id}")
        key = "ad_pay_confirmed" if status == "completed" else "ad_pay_rejected"
        await callback.message.answer(
            _t(lang, key).format(id=pay_id) if ok else _t(lang, "ad_pay_not_found"),
            reply_markup=back_kb(lang))


@router.message(PayWizard.ad_id)
async def pay_ad_id(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer(_t(lang, "invalid_input"))
        return
    ad = await asyncio.to_thread(get_ad, int(text))
    if not ad:
        await message.answer(_t(lang, "ad_not_found"))
        return
    await state.update_data(ad_id=int(text), advertiser_id=ad.get("advertiser_id"))
    await state.set_state(PayWizard.amount)
    await message.answer(_t(lang, "ad_pay_ask_amount"))


@router.message(PayWizard.amount)
async def pay_amount(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    v = _parse_float(message.text)
    if v == "invalid" or v <= 0:
        await message.answer(_t(lang, "invalid_input"))
        return
    await state.update_data(amount=v)
    await state.set_state(PayWizard.method)
    await message.answer(_t(lang, "ad_pay_ask_method"))


@router.message(PayWizard.method)
async def pay_method(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(method=(message.text or "").strip())
    await state.set_state(PayWizard.reference)
    await message.answer(_t(lang, "ad_pay_ask_reference"))


@router.message(PayWizard.reference)
async def pay_reference(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    await state.update_data(reference=(message.text or "").strip())
    await state.set_state(PayWizard.date)
    await message.answer(_t(lang, "ad_pay_ask_date"))


@router.message(PayWizard.date)
async def pay_date(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id)
    if await _deny_if_not_admin(message, lang):
        return
    d = _parse_date_input(message.text)
    if d == "invalid":
        await message.answer(_t(lang, "ad_invalid_date"))
        return
    data = await state.get_data()
    await state.clear()
    # Payment is only "pending" here: money is NOT claimed until an
    # admin confirms it with pay:confirm.
    pay_id = await asyncio.to_thread(
        create_ad_payment, data.get("ad_id"), data.get("advertiser_id"),
        data.get("amount"), data.get("method", ""), data.get("reference", ""),
        d or datetime.date.today().isoformat(), "pending")
    await asyncio.to_thread(log_admin_action, message.from_user.id,
                            f"payment_created #{pay_id} amount={data.get('amount')}")
    await message.answer(_t(lang, "ad_pay_created").format(id=pay_id),
                         reply_markup=back_kb(lang))
