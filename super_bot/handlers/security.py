"""Security tools (183-192).

All local except the URL safety check (tool 187), which uses the free
URLhaus API (no key). That dependency is stated to the user in the
result / prompt text — the check is not presented as offline.
Entry points ``handle_security_tool`` / the SecurityStates message
handlers are called from handlers.tools_handler; no ``tool:<id>``
callback is registered here.
"""
import hashlib
import math
import mimetypes
import secrets
import string
import uuid
from pathlib import Path

import aiohttp
from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from config import MAX_FILE_SIZE
from database import get_language, log_error

TEMP_DIR = Path(__file__).resolve().parent.parent / "temp"
from keyboards.main_menu import back_kb
from services.text_service import generate_password as _gen_password
from utils.i18n import get_text

router = Router()


class SecurityStates(StatesGroup):
    waiting_password_check = State()   # 184: password text to check
    waiting_file_hash = State()        # 186: a file to hash
    waiting_url = State()              # 187: URL to check (URLhaus)
    waiting_qr_text = State()          # 185: text for a QR code
    waiting_extension = State()        # 191/192: filename to inspect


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


def password_strength(password: str) -> str:
    """Entropy + rule checks. Returns a multi-line human-readable report."""
    length = len(password)
    pool = 0
    if any(c.islower() for c in password):
        pool += 26
    if any(c.isupper() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(c in string.punctuation for c in password):
        pool += 32
    entropy = length * math.log2(pool) if pool else 0.0
    checks = [
        ("Length ≥ 12", length >= 12),
        ("Lowercase letter", any(c.islower() for c in password)),
        ("Uppercase letter", any(c.isupper() for c in password)),
        ("Digit", any(c.isdigit() for c in password)),
        ("Symbol", any(c in string.punctuation for c in password)),
    ]
    if entropy < 28:
        verdict = "🔴 Very weak"
    elif entropy < 50:
        verdict = "🟠 Weak"
    elif entropy < 80:
        verdict = "🟡 Good"
    else:
        verdict = "🟢 Strong"
    lines = [verdict, f"Entropy: ~{entropy:.0f} bits", ""]
    lines += [f"{'✅' if ok else '❌'} {label}" for label, ok in checks]
    return "\n".join(lines)


async def handle_security_tool(tool_id: int, message: Message, lang: str, state: FSMContext) -> bool:
    """Run a security tool (183-192). Returns True if handled."""
    if tool_id == 183:  # Strong password generator
        try:
            password = _gen_password(20)
        except Exception:
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
            password = "".join(secrets.choice(alphabet) for _ in range(20))
        await message.answer(f"🔑 `{password}`", reply_markup=back_kb(lang), parse_mode="Markdown")
        return True
    if tool_id == 184:  # Password strength checker
        await state.set_state(SecurityStates.waiting_password_check)
        await message.answer(_t(lang, "send_password_check"), reply_markup=back_kb(lang))
        return True
    if tool_id == 185:  # QR security utility — generate a QR for given text
        await state.set_state(SecurityStates.waiting_qr_text)
        await message.answer(_t(lang, "send_qr_text"), reply_markup=back_kb(lang))
        return True
    if tool_id == 186:  # File hash checker
        await state.set_state(SecurityStates.waiting_file_hash)
        await message.answer(_t(lang, "send_file_hash"), reply_markup=back_kb(lang))
        return True
    if tool_id == 187:  # URL safety checker (free URLhaus API, needs internet)
        await state.set_state(SecurityStates.waiting_url)
        await message.answer(_t(lang, "send_url_check"), reply_markup=back_kb(lang))
        return True
    if tool_id == 188:  # Virus scanning — free sources only, honest limits
        await message.answer(_t(lang, "virus_scan_info"), reply_markup=back_kb(lang))
        return True
    if tool_id == 189:  # Random token generator
        await message.answer(f"🔐 `{secrets.token_urlsafe(24)}`", reply_markup=back_kb(lang), parse_mode="Markdown")
        return True
    if tool_id == 190:  # UUID generator
        await message.answer(f"🆔 `{uuid.uuid4()}`", reply_markup=back_kb(lang), parse_mode="Markdown")
        return True
    if tool_id in (191, 192):  # File extension / MIME type checker
        await state.set_state(SecurityStates.waiting_extension)
        await message.answer(_t(lang, "send_filename"), reply_markup=back_kb(lang))
        return True
    return False


@router.message(SecurityStates.waiting_password_check)
async def msg_password_check(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not message.text:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    await message.answer(password_strength(message.text.strip()), reply_markup=back_kb(lang))
    # Never leave the checked password in the chat history longer than
    # needed: best effort delete of the user's message.
    try:
        await message.delete()
    except Exception:
        pass


@router.message(SecurityStates.waiting_qr_text)
async def msg_qr_text(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    if not message.text:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    progress = await message.answer(_t(lang, "processing"))
    try:
        from services.internet_service import generate_qr
        out = generate_qr(message.text.strip(), str(Path(TEMP_DIR) / f"qr_{message.from_user.id}.png"))
        from aiogram.types import FSInputFile
        await progress.delete()
        await message.answer_photo(FSInputFile(out), reply_markup=back_kb(lang))
        Path(out).unlink(missing_ok=True)
    except Exception as exc:
        log_error("qr_security", str(exc))
        try:
            await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))


@router.message(SecurityStates.waiting_file_hash)
async def msg_file_hash(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not message.document:
        await message.answer(_t(lang, "send_file"), reply_markup=back_kb(lang))
        return
    await state.clear()
    doc = message.document
    if doc.file_size and doc.file_size > MAX_FILE_SIZE:
        await message.answer(_t(lang, "file_too_large"), reply_markup=back_kb(lang))
        return
    progress = await message.answer(_t(lang, "processing"))
    path = Path(TEMP_DIR) / f"hash_{message.from_user.id}_{doc.file_name or 'file'}"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        await message.bot.download(doc, destination=path)
        data = path.read_bytes()
        text = (
            f"🔐 {_t(lang, 'file_hash_result')}\n\n"
            f"MD5: `{hashlib.md5(data).hexdigest()}`\n"
            f"SHA-256: `{hashlib.sha256(data).hexdigest()}`\n"
            f"SHA-1: `{hashlib.sha1(data).hexdigest()}`"
        )
        await progress.edit_text(text, reply_markup=back_kb(lang), parse_mode="Markdown")
    except Exception as exc:
        log_error("file_hash", str(exc))
        try:
            await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
    finally:
        path.unlink(missing_ok=True)


@router.message(SecurityStates.waiting_url)
async def msg_url_check(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    url = (message.text or "").strip()
    await state.clear()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    progress = await message.answer(_t(lang, "processing"))
    try:
        # URLhaus (abuse.ch) — free, no API key. POST, 10 s timeout.
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.post("https://urlhaus-api.abuse.ch/v1/url/", data={"url": url}) as r:
                data = await r.json()
        status = (data.get("query_status") or "").lower()
        if status == "ok":
            threat = data.get("threat") or "malware"
            text = f"🔴 {_t(lang, 'url_unsafe')}\nURL: {url}\nThreat: {threat}"
        elif status == "no_results":
            text = f"🟢 {_t(lang, 'url_clean')}\nURL: {url}\n({_t(lang, 'urlhaus_note')})"
        else:
            text = _t(lang, "url_check_unknown")
        await progress.edit_text(text, reply_markup=back_kb(lang))
    except Exception as exc:
        log_error("url_check", str(exc))
        try:
            await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))


@router.message(SecurityStates.waiting_extension)
async def msg_extension(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    name = (message.text or "").strip()
    if not name:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    suffix = Path(name).suffix.lower() or "(none)"
    mime, _enc = mimetypes.guess_type(name)
    await message.answer(
        f"📄 {_t(lang, 'file_check_result')}\n\n"
        f"Name: {name}\nExtension: {suffix}\nMIME type: {mime or 'unknown'}",
        reply_markup=back_kb(lang),
    )
