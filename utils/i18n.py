"""Multilingual strings (en / ps / fa).

The real translations live in locales/{en,ps,fa}.json and are loaded
here at import time. The small hardcoded TEXTS below are only a
fallback so the bot still starts if a locale file is missing.
"""
from __future__ import annotations

import json
from pathlib import Path

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": "👋 Welcome, {name}!\n\nI am the All-in-One Super Bot with 218+ free tools: images, videos, audio, PDF, files, text, internet, calculators, education, games, group tools, daily tools, social media download and security.\n\nChoose a category from the menu below, or pick your language first.",
        "main_menu": "🏠 Main menu — choose a category:",
        "choose_lang": "🌐 Choose your language:",
        "language_set": "✅ Language set to English.",
        "back": "⬅️ Back",
        "main": "🏠 Main Menu",
        "processing": "⏳ Processing, please wait...",
        "done": "✅ Done!",
        "error": "❌ An error occurred. Please try again.",
        "invalid_input": "⚠️ Invalid input. Please check the instructions and try again.",
        "send_file": "📎 Please send the file.",
        "send_text": "✏️ Please send the text.",
        "admin_only": "⛔ This section is for admins only.",
        "banned": "🚫 You are banned from using this bot.",
        "choose_tool": "🔧 Choose a tool:",
        "cancelled": "❌ Cancelled. Back to the main menu.",
    },
    "ps": {
        "welcome": "👋 ښه راغلاست، {name}!\n\nزه د ټولو کارونو سوپر بوټ یم چې له ۲۱۸ څخه ډېر وړیا وسایل لري: انځورونه، ویډیوګانې، غږ، PDF، فایلونه، متن، انټرنیټ، حسابوونکي، زده کړه، لوبې، ډلې، ورځني وسایل، د سوشل میډیا ډاونلوډ او امنیت.\n\nله لاندې مینو څخه یوه برخه وټاکئ، یا لومړی خپله ژبه وټاکئ.",
        "main_menu": "🏠 اصلي مینو — یوه برخه وټاکئ:",
        "choose_lang": "🌐 خپله ژبه وټاکئ:",
        "language_set": "✅ ژبه په پښتو وټاکل شوه.",
        "back": "⬅️ بېرته",
        "main": "🏠 اصلي مینو",
        "processing": "⏳ پروسس کېږي، مهرباني وکړئ انتظار وکړئ...",
        "done": "✅ بشپړ شو!",
        "error": "❌ یوه تېروتنه وشوه. مهرباني وکړئ بیا هڅه وکړئ.",
        "invalid_input": "⚠️ ناسم معلومات. مهرباني وکړئ لارښوونې وګورئ او بیا هڅه وکړئ.",
        "send_file": "📎 مهرباني وکړئ فایل واستوئ.",
        "send_text": "✏️ مهرباني وکړئ متن واستوئ.",
        "admin_only": "⛔ دا برخه یوازې د مدیرانو لپاره ده.",
        "banned": "🚫 تاسو له دې بوټ څخه منع شوي یاست.",
        "choose_tool": "🔧 یو وسیله وټاکئ:",
        "cancelled": "❌ لغوه شو. اصلي مینو ته بېرته لاړئ.",
    },
    "fa": {
        "welcome": "👋 خوش آمدید، {name}!\n\nمن سوپر ربات همه‌کاره هستم با بیش از ۲۱۸ ابزار رایگان: تصویر، ویدیو، صدا، PDF، فایل، متن، اینترنت، ماشین‌حساب، آموزش، بازی، ابزار گروه، ابزار روزانه، دانلود شبکه‌های اجتماعی و امنیت.\n\nاز منوی زیر یک دسته را انتخاب کنید، یا ابتدا زبان خود را انتخاب کنید.",
        "main_menu": "🏠 منوی اصلی — یک دسته را انتخاب کنید:",
        "choose_lang": "🌐 زبان خود را انتخاب کنید:",
        "language_set": "✅ زبان به دری تنظیم شد.",
        "back": "⬅️ بازگشت",
        "main": "🏠 منوی اصلی",
        "processing": "⏳ در حال پردازش، لطفاً صبر کنید...",
        "done": "✅ انجام شد!",
        "error": "❌ خطایی رخ داد. لطفاً دوباره تلاش کنید.",
        "invalid_input": "⚠️ ورودی نامعتبر است. لطفاً دستورالعمل را بررسی کنید و دوباره تلاش کنید.",
        "send_file": "📎 لطفاً فایل را ارسال کنید.",
        "send_text": "✏️ لطفاً متن را ارسال کنید.",
        "admin_only": "⛔ این بخش فقط برای مدیران است.",
        "banned": "🚫 شما از استفاده از این ربات محروم شده‌اید.",
        "choose_tool": "🔧 یک ابزار را انتخاب کنید:",
        "cancelled": "❌ لغو شد. بازگشت به منوی اصلی.",
    },
}

# Load the full translations from locales/*.json (they hold 120+ keys;
# the hardcoded dict above only has the 16 core ones). JSON wins on
# conflict, so a missing/corrupt JSON file never breaks startup.
for _lang in ("en", "ps", "fa"):
    try:
        _path = Path(__file__).resolve().parent.parent / "locales" / f"{_lang}.json"
        if _path.is_file():
            _data = json.loads(_path.read_text(encoding="utf-8"))
            if isinstance(_data, dict):
                TEXTS.setdefault(_lang, {}).update(
                    {str(k): str(v) for k, v in _data.items()}
                )
    except Exception:
        pass


def get_text(lang: str, key: str, **kw) -> str:
    """Return the translated string for `key`, formatted with **kw."""
    lang = lang if lang in TEXTS else "en"
    template = TEXTS.get(lang, {}).get(key) or TEXTS["en"].get(key) or key
    try:
        return template.format(**kw)
    except (KeyError, IndexError, ValueError):
        return template


__all__ = ["TEXTS", "get_text"]
