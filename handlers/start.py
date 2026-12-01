"""Start / help / cancel handlers.

Registers the user in SQLite, offers language selection (Pashto / Dari /
English) to new users, and shows the main menu.
"""
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import ADMIN_ID  # noqa: F401  (re-exported for admin checks elsewhere)
from database import get_language, set_language, upsert_user
from keyboards.main_menu import language_kb, main_menu_kb
from utils.i18n import get_text

router = Router()


def _t(lang: str, key: str) -> str:
    """Localised text with a safe fallback to the key itself."""
    try:
        text = get_text(lang, key)
    except Exception:
        text = None
    if not text:
        try:
            text = get_text(key, lang)  # type: ignore[arg-type]
        except Exception:
            text = None
    return text or key


def _lang(user_id: int) -> str:
    try:
        lang = get_language(user_id)
    except Exception:
        lang = None
    return lang or "en"


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    if user is None:
        return
    # Language known before registration? If the user has never chosen one,
    # show the language picker first; otherwise go straight to the menu.
    try:
        known_lang = get_language(user.id)
    except Exception:
        known_lang = None
    try:
        upsert_user(user.id, user.username, user.first_name)
    except Exception:
        pass
    if not known_lang:
        await message.answer(
            "Please choose your language / مهرباني وکړئ خپله ژبه وټاکئ / "
            "لطفاً زبان خود را انتخاب کنید:",
            reply_markup=language_kb(),
        )
        return
    lang = known_lang
    try:
        welcome = _t(lang, "welcome").format(name=user.first_name or user.username or "")
    except Exception:
        welcome = _t(lang, "welcome")
    await message.answer(
        welcome,
        reply_markup=main_menu_kb(lang),
    )
    # Ads appear ONLY below the main menu, never before/during a service.
    try:
        from handlers.ads import show_main_menu_ad
        await show_main_menu_ad(message, user.id, lang)
    except Exception:
        pass


@router.callback_query(F.data.startswith("lang:"))
async def cb_language(callback: CallbackQuery, state: FSMContext) -> None:
    """lang:<code> — save the choice and show the main menu."""
    await state.clear()
    code = callback.data.split(":", 1)[1] if callback.data else "en"
    if code not in ("ps", "fa", "en"):
        code = "en"
    user = callback.from_user
    try:
        upsert_user(user.id, user.username, user.first_name)
        set_language(user.id, code)
    except Exception:
        pass
    await callback.answer()
    try:
        welcome = _t(code, "welcome").format(
            name=(user.first_name or user.username or "")
        )
    except Exception:
        welcome = _t(code, "welcome")
    try:
        await callback.message.edit_text(
            welcome,
            reply_markup=main_menu_kb(code),
        )
    except Exception:
        await callback.message.answer(
            welcome,
            reply_markup=main_menu_kb(code),
        )
    try:
        from handlers.ads import show_main_menu_ad
        await show_main_menu_ad(callback.message, user.id, code)
    except Exception:
        pass


@router.message(Command("language"))
async def cmd_language(message: Message) -> None:
    await message.answer(
        "Please choose your language / مهرباني وکړئ خپله ژبه وټاکئ / "
        "لطفاً زبان خود را انتخاب کنید:",
        reply_markup=language_kb(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await message.answer(
        _t(lang, "help_text"),
        reply_markup=main_menu_kb(lang),
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await message.answer(_t(lang, "cancelled"), reply_markup=main_menu_kb(lang))


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await message.answer(_t(lang, "main_menu"), reply_markup=main_menu_kb(lang))
    try:
        from handlers.ads import show_main_menu_ad
        await show_main_menu_ad(message, message.from_user.id, lang)
    except Exception:
        pass
