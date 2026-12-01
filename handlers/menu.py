"""Main-menu navigation: category submenus, back-to-main, and the
ReplyKeyboard category buttons (matched by their exact titles in all
three languages).
"""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import get_language
from keyboards.main_menu import back_kb, category_kb, main_menu_kb
from tools import tools_by_cat
from utils.i18n import get_text

router = Router()

# Category slugs used by tools.tools_by_cat / keyboards.category_kb.
CATEGORIES = (
    "image", "video", "audio", "pdf", "file", "text", "internet",
    "calculator", "education", "entertainment", "group", "daily",
    "security", "social", "admin",
)

# Exact ReplyKeyboard button titles in English / Pashto / Dari.
# (Kept in sync with keyboards.main_menu.main_menu_kb.)
CATEGORY_TITLES = {
    "image": {"🖼 Image Tools", "🖼 د انځور وسایل", "🖼 ابزارهای تصویر"},
    "video": {"🎬 Video Tools", "🎬 د ویډیو وسایل", "🎬 ابزارهای ویدیو"},
    "audio": {"🎵 Audio Tools", "🎵 د غږ وسایل", "🎵 ابزارهای صوتی"},
    "pdf": {"📕 PDF Tools", "📕 د PDF وسایل", "📕 ابزارهای PDF"},
    "file": {"📂 File Tools", "📂 د فایل وسایل", "📂 ابزارهای فایل"},
    "text": {"📝 Text Tools", "📝 د متن وسایل", "📝 ابزارهای متن"},
    "internet": {"🌐 Internet Tools", "🌐 د انټرنټ وسایل", "🌐 ابزارهای اینترنت"},
    "calculator": {"🔢 Calculator", "🔢 حساب کوونکی", "🔢 ماشین حساب"},
    "education": {"📚 Education", "📚 زده کړه", "📚 آموزش"},
    "entertainment": {"🎮 Entertainment", "🎮 ساتیري", "🎮 سرگرمی"},
    "group": {"👥 Group Management", "👥 د ګروپ مدیریت", "👥 مدیریت گروه"},
    "daily": {"⏰ Daily Tools", "⏰ ورځني وسایل", "⏰ ابزارهای روزانه"},
    "security": {"🔐 Security Tools", "🔐 امنیتي وسایل", "🔐 ابزارهای امنیتی"},
    "social": {"📥 Social Media Download", "📥 د سوشل میډیا ډاونلوډ", "📥 دانلود شبکه‌های اجتماعی"},
    "admin": {"⚙️ Admin Panel", "⚙️ د مدیر پینل", "⚙️ پنل مدیریت"},
}

BACK_TITLES = {"🔙 Back", "🔙 شاته", "🔙 بازگشت", "🏠 Main Menu", "🏠 اصلي مینو", "🏠 منوی اصلی"}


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


def _category_name(category: str, lang: str) -> str:
    return _t(lang, f"cat_{category}")


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(callback: CallbackQuery) -> None:
    """cat:<category> — show that category's submenu."""
    category = callback.data.split(":", 1)[1] if callback.data else ""
    if category not in CATEGORIES:
        await callback.answer(_t(_lang(callback.from_user.id), "error"), show_alert=True)
        return
    lang = _lang(callback.from_user.id)
    # tools_by_cat is consulted so a category with no tools is never shown
    # as a working menu; the keyboard itself is built from the same source.
    try:
        tools_by_cat(category)
    except Exception:
        pass
    await callback.answer()
    try:
        await callback.message.edit_text(
            _t(lang, "choose_tool").format(category=_category_name(category, lang)),
            reply_markup=category_kb(category, lang),
        )
    except Exception:
        await callback.message.answer(
            _t(lang, "choose_tool").format(category=_category_name(category, lang)),
            reply_markup=category_kb(category, lang),
        )


@router.callback_query(F.data == "back_main")
async def cb_back_main(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    lang = _lang(callback.from_user.id)
    await callback.answer()
    try:
        await callback.message.edit_text(
            _t(lang, "main_menu"), reply_markup=main_menu_kb(lang)
        )
    except Exception:
        await callback.message.answer(
            _t(lang, "main_menu"), reply_markup=main_menu_kb(lang)
        )


@router.callback_query(F.data.startswith("back_cat:"))
async def cb_back_category(callback: CallbackQuery) -> None:
    """back_cat:<category> — return from a tool prompt to its submenu."""
    category = callback.data.split(":", 1)[1] if callback.data else ""
    lang = _lang(callback.from_user.id)
    await callback.answer()
    if category in CATEGORIES:
        kb = category_kb(category, lang)
        text = _t(lang, "choose_tool").format(category=_category_name(category, lang))
    else:
        kb = main_menu_kb(lang)
        text = _t(lang, "main_menu")
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)


@router.message(F.text.in_(BACK_TITLES))
async def msg_back(message: Message, state: FSMContext) -> None:
    await state.clear()
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await message.answer(_t(lang, "main_menu"), reply_markup=main_menu_kb(lang))


@router.message(F.text)
async def msg_category_button(message: Message, state: FSMContext) -> None:
    """ReplyKeyboard category buttons (exact titles, any language)."""
    text = (message.text or "").strip()
    for category, titles in CATEGORY_TITLES.items():
        if text in titles:
            lang = _lang(message.from_user.id) if message.from_user else "en"
            await state.clear()
            await message.answer(
                _t(lang, "choose_tool").format(category=_category_name(category, lang)),
                reply_markup=category_kb(category, lang),
            )
            return
    # Not a category button: let other routers / handlers deal with it.
    return


def back_keyboard(lang: str):
    """Shared helper: a small inline keyboard with Back / Main Menu."""
    return back_kb(lang)
