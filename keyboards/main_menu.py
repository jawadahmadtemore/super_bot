"""Keyboards: main reply menu, category sub-menus, back / language.

Interface contract with tools.py:
``tools.TOOLS`` is ``dict[int, dict]`` (id 1-210 -> tool dict with
``id``, ``cat``, ``key``, ``name_en``/``name_ps``/``name_fa``, ``kind``,
``prompt_*``), plus helpers ``tools_by_cat(cat)`` and ``tool_name(tool, lang)``.
Category keys are SINGULAR (``image``, ``video``, ``file``, ``text``,
``entertainment`` …) — see ``_CAT_ALIASES``: plural keys are accepted too
and normalised. Labels here match ``tools.CATEGORIES`` exactly so the
menu handler can match button text against either source.
If ``tools`` cannot be imported yet, category menus still render with
just the Back / Main buttons instead of crashing.
"""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from utils.i18n import get_text

# Singular category keys, matching tools.py. (key, emoji, en, ps, fa)
CATEGORIES: list[tuple[str, str, str, str, str]] = [
    ("image", "🖼", "Image Tools", "د انځور وسایل", "ابزارهای تصویر"),
    ("video", "🎬", "Video Tools", "د ویډیو وسایل", "ابزارهای ویدیو"),
    ("audio", "🎵", "Audio Tools", "د غږ وسایل", "ابزارهای صوتی"),
    ("pdf", "📕", "PDF Tools", "د PDF وسایل", "ابزارهای PDF"),
    ("file", "📂", "File Tools", "د فایل وسایل", "ابزارهای فایل"),
    ("text", "📝", "Text Tools", "د متن وسایل", "ابزارهای متن"),
    ("internet", "🌐", "Internet Tools", "د انټرنیټ وسایل", "ابزارهای اینترنت"),
    ("calculator", "🔢", "Calculator", "حساب کوونکی", "ماشین حساب"),
    ("education", "📚", "Education", "زده کړه", "آموزش"),
    ("entertainment", "🎮", "Entertainment", "ساتیري", "سرگرمی"),
    ("groups", "👥", "Group Management", "د ګروپ مدیریت", "مدیریت گروه"),
    ("daily", "⏰", "Daily Tools", "ورځني وسایل", "ابزارهای روزانه"),
    ("security", "🔐", "Security Tools", "امنیتي وسایل", "ابزارهای امنیتی"),
    ("social", "📥", "Social Media Download", "د سوشل میډیا ډاونلوډ", "دانلود شبکه‌های اجتماعی"),
    ("admin", "⚙️", "Admin Panel", "د مدیر پینل", "پنل مدیریت"),
]

# Plural / alternate spellings -> the singular key tools.py uses.
_CAT_ALIASES = {
    "images": "image", "videos": "video", "files": "file",
    "texts": "text", "games": "entertainment", "game": "entertainment",
    "group": "groups", "calculators": "calculator",
}


def normalise_category(category: str) -> str:
    return _CAT_ALIASES.get((category or "").strip().lower(),
                            (category or "").strip().lower())

_LANG_INDEX = {"en": 2, "ps": 3, "fa": 4}


def category_label(key: str, lang: str = "en") -> str:
    for cat in CATEGORIES:
        if cat[0] == key:
            return f"{cat[1]} {cat[_LANG_INDEX.get(lang, 2)]}"
    return key


def category_key_from_text(text: str) -> str | None:
    """Map a pressed reply-keyboard button back to its category key."""
    text = (text or "").strip()
    for cat in CATEGORIES:
        if text in (f"{cat[1]} {cat[2]}", f"{cat[1]} {cat[3]}",
                    f"{cat[1]} {cat[4]}", cat[2], cat[3], cat[4]):
            return cat[0]
    return None


def main_menu_kb(lang: str = "en") -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    for i in range(0, len(CATEGORIES), 2):
        rows.append([KeyboardButton(text=category_label(c[0], lang))
                     for c in CATEGORIES[i:i + 2]])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def _normalise_tool(item) -> tuple[str, str] | None:
    if isinstance(item, dict):
        tool_id = str(item.get("id") or item.get("tool_id") or item.get("key") or "")
        name = str(item.get("name") or item.get("title") or item.get("label") or tool_id)
    elif isinstance(item, (tuple, list)) and len(item) >= 2:
        tool_id, name = str(item[0]), str(item[1])
    elif isinstance(item, str):
        tool_id = name = item
    else:
        return None
    if not tool_id:
        return None
    return tool_id, name


def _load_tools_for(category: str, lang: str = "en") -> list[tuple[str, str]]:
    """Return [(tool_id, localised name)] for a category (either key form)."""
    cat = normalise_category(category)
    try:
        import tools as tools_mod
    except Exception:
        return []
    # Preferred interface: tools.tools_by_cat(cat) + tools.tool_name(tool, lang)
    try:
        if hasattr(tools_mod, "tools_by_cat"):
            items = tools_mod.tools_by_cat(cat)
            out: list[tuple[str, str]] = []
            for t in items or []:
                if isinstance(t, dict):
                    name = t.get(f"name_{lang}") or t.get("name_en") or str(t.get("key", t.get("id", "")))
                    out.append((str(t.get("id", t.get("key", ""))), str(name)))
            if out:
                return out
    except Exception:
        pass
    # Fallback: TOOLS as dict[category, list] (older/alternate shape).
    try:
        raw = tools_mod.TOOLS.get(cat, []) if isinstance(tools_mod.TOOLS, dict) else []
        tools: list[tuple[str, str]] = []
        for item in raw or []:
            norm = _normalise_tool(item)
            if norm:
                tools.append(norm)
        return tools
    except Exception:
        return []


def category_kb(category: str, lang: str = "en") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for tool_id, name in _load_tools_for(category, lang):
        # Telegram callback_data is limited to 64 bytes.
        cb = f"tool:{tool_id}"[:64]
        builder.button(text=name, callback_data=cb)
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(text=get_text(lang, "back"), callback_data="back_main"),
        InlineKeyboardButton(text=get_text(lang, "main"), callback_data="back_main"),
    )
    return builder.as_markup()


def back_kb(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=get_text(lang, "back"), callback_data="back_main"),
        InlineKeyboardButton(text=get_text(lang, "main"), callback_data="back_main"),
    ]])


def language_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🇦🇫 پښتو", callback_data="lang:ps"),
            InlineKeyboardButton(text="🇦🇫 دری", callback_data="lang:fa"),
        ],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")],
    ])


__all__ = [
    "CATEGORIES", "category_label", "category_key_from_text",
    "normalise_category",
    "main_menu_kb", "category_kb", "back_kb", "language_kb",
]
