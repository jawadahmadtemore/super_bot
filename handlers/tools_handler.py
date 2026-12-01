"""Core tool dispatcher (tools 1-132, plus delegation for 133-210).

This is the ONLY router that registers ``tool:<id>`` callbacks.
Education/games (133-155), groups (156-171), daily (172-182),
security (183-192) and admin (193-210) are reached through their
exported ``handle_*_tool`` / ``run_choice_tool`` functions — never by a
second ``tool:<id>`` handler — so no callback is handled twice.

Flow for a file/text tool:
    tool:<id>  ->  banned / service-enabled checks, log_usage
               ->  choice tool? run it immediately
               ->  needs a parameter? ask for it (waiting_param)
               ->  ask for the file / text (waiting_input)
               ->  download (<= 20 MB Telegram limit), call the service,
                   send the result, delete temp files, clear state.

Assumed service signatures (services/*, as specified for Part C):
    image_service:  compress_image(src, dst, quality=70), resize_image(src, dst, w, h),
        crop_image(src, dst, box), rotate_image(src, dst, angle), flip_image(src, dst, mode),
        convert_to_bw(src, dst), blur_image(src, dst, radius), sharpen_image(src, dst),
        convert_image(src, dst, fmt), merge_images(paths, dst), split_image(src, out_dir),
        image_to_pdf(paths, dst), create_collage(paths, dst), adjust_colors(src, dst, b, c),
        add_text_to_image(src, dst, text), add_watermark(src, dst, text),
        image_info(src) -> str|dict, ocr_image(src) -> str, change_background(src, dst, color)
    video_service:  compress_video, cut_video(src, dst, start, end), merge_videos(paths, dst),
        convert_video(src, dst, fmt), video_to_gif(src, dst), extract_audio(src, dst),
        extract_frames(src, out_dir, count), rotate_video(src, dst, angle),
        change_volume(src, dst, factor), mute_video(src, dst), change_resolution(src, dst, res),
        change_speed(src, dst, factor), add_watermark_video(src, dst, text),
        add_text_to_video(src, dst, text), video_info(src) -> str|dict
    audio_service:  cut_audio(src, dst, start, end), merge_audio(paths, dst),
        convert_audio(src, dst, fmt), compress_audio(src, dst), change_volume(src, dst, factor),
        normalize_audio(src, dst), add_fade(src, dst, seconds), remove_silence(src, dst),
        audio_info(src) -> str|dict, split_audio(src, out_dir, parts)
    pdf_service:    images_to_pdf(paths, dst), merge_pdfs(paths, dst), split_pdf(src, out_dir),
        compress_pdf(src, dst), pdf_to_images(src, out_dir), extract_text_from_pdf(src) -> str,
        rotate_pdf(src, dst, angle), delete_pdf_pages(src, dst, pages), reorder_pdf(src, dst, order),
        add_watermark_pdf(src, dst, text), add_page_numbers(src, dst),
        pdf_info(src) -> str|dict, txt_to_pdf(src, dst), pdf_to_txt(src, dst),
        extract_pdf_pages(src, dst, pages)
    file_service:   create_zip(paths, dst), extract_zip(src, out_dir), merge_files(paths, dst),
        split_file(src, out_dir, parts=2), rename_file(src, new_name), copy_file(src, dst),
        file_size_info(src) -> str, create_text_file(text, dst), create_csv(text, dst),
        create_json(text, dst), create_xml(text, dst), file_hash(src) -> str,
        md5_hash(text) -> str, sha256_hash(text) -> str,
        base64_encode(text) -> str, base64_decode(text) -> str
    text_service:   word_count(text), char_count(text), reverse_text(text), to_upper(text),
        to_lower(text), clean_text(text), remove_duplicate_words(text), sort_text(text),
        split_text_lines(text), join_text_lines(text), unicode_convert(text),
        url_encode(text), url_decode(text), html_encode(text), html_decode(text),
        stylish_fonts(text), emoji_search(text), generate_password(length=12),
        random_name() -> str
    internet_service: ip_info(ip) -> str, public_ip() -> str, dns_lookup(domain) -> str,
        domain_info(domain) -> str, whois_lookup(domain) -> str, ping_host(host) -> str,
        http_status(url) -> str, http_headers(url) -> str, generate_qr(text, dst),
        read_qr(src) -> str, generate_barcode(text, dst), shorten_url(url) -> str,
        website_screenshot(url, dst), website_title(url) -> str,
        extract_links(url) -> str, speed_test() -> str
    calc_service:   calculate(expr) -> str, percentage(text) -> str, age_calculator(text) -> str,
        bmi_calculator(text) -> str, date_difference(text) -> str, time_calculator(text) -> str,
        days_calculator(text) -> str, unit_converter(text) -> str, weight_converter(text) -> str,
        length_converter(text) -> str, temperature_converter(text) -> str,
        volume_converter(text) -> str, area_calculator(text) -> str,
        interest_calculator(text) -> str, solve_equation(text) -> str
"""
import asyncio
import inspect
import shutil
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

from config import MAX_FILE_SIZE
from database import get_language, is_banned, is_service_enabled, log_error, log_usage
from handlers.admin import handle_admin_tool
from handlers.daily import handle_daily_tool
from handlers.games import run_choice_tool
from handlers.groups import handle_group_tool
from handlers.security import handle_security_tool
from keyboards.main_menu import back_kb, category_kb, main_menu_kb
from services import (
    audio_service, calc_service, file_service, image_service,
    internet_service, pdf_service, social_service, text_service, video_service,
)
from tools import TOOLS, get_tool
from utils.i18n import get_text

router = Router()

TEMP_DIR = Path(__file__).resolve().parent.parent / "temp"
TELEGRAM_LIMIT = 20 * 1024 * 1024  # Telegram bot file limit

# Tools that collect several files before processing (user sends files,
# then /done). 13 merge images, 15 image->PDF, 25 merge videos,
# 41 merge audio, 53 merge PDFs, 67 create ZIP, 69 merge files.
MERGE_TOOLS = {13, 15, 25, 41, 53, 67, 69}

# Tools that need a parameter before the file/text is asked for.
# value: English prompt shown when no locale key exists.
PARAM_PROMPTS = {
    2: "Send the new size, e.g. 800x600",
    3: "Send the crop box as x,y,width,height — e.g. 0,0,800,600",
    4: "Send the rotation angle in degrees — e.g. 90",
    7: "Send the blur radius — e.g. 5",
    17: "Send brightness,contrast — e.g. 1.2,1.1",
    18: "Send the text to add to the image",
    19: "Send the watermark text",
    22: "Send a background colour — e.g. white or #FFFFFF",
    24: "Send the cut range in seconds — e.g. 0-10",
    29: "Send how many screenshots — e.g. 3",
    30: "Send the rotation angle — e.g. 90",
    34: "Send the new resolution — e.g. 1280x720",
    35: "Send the slow-motion factor — e.g. 0.5",
    36: "Send the fast-motion factor — e.g. 2",
    37: "Send the watermark text",
    38: "Send the text to add to the video",
    40: "Send the cut range in seconds — e.g. 0-30",
    48: "Send the fade length in seconds — e.g. 3",
    51: "Send how many parts to split into — e.g. 3",
    58: "Send the rotation angle — e.g. 90",
    59: "Send the page numbers to delete — e.g. 1,3",
    60: "Send the new page order — e.g. 3,1,2",
    61: "Send the watermark text",
    66: "Send the pages to extract — e.g. 1-3",
    71: "Send the new file name — e.g. report.pdf",
}


class ToolStates(StatesGroup):
    waiting_param = State()
    waiting_input = State()


# ---------------------------------------------------------------- helpers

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


def _tool_field(tool, name: str, default=None):
    if tool is None:
        return default
    if isinstance(tool, dict):
        return tool.get(name, default)
    return getattr(tool, name, default)


def _tool_category(tool_id: int, tool) -> str:
    cat = _tool_field(tool, "category")
    if cat:
        return str(cat)
    # List (not a dict) — "audio" covers two ranges (40-51 and 211-213).
    for slug, (lo, hi) in [
        ("image", (1, 22)), ("video", (23, 39)), ("audio", (40, 51)),
        ("pdf", (52, 66)), ("file", (67, 82)), ("text", (83, 101)),
        ("internet", (102, 117)), ("calculator", (118, 132)),
        ("education", (133, 144)), ("entertainment", (145, 155)),
        ("group", (156, 171)), ("daily", (172, 182)), ("security", (183, 192)),
        ("admin", (193, 210)), ("audio", (211, 213)), ("social", (214, 218)),
    ]:
        if lo <= tool_id <= hi:
            return slug
    return "text"


async def _svc(module, name: str, *args, **kwargs):
    func = getattr(module, name, None)
    if func is None:
        raise AttributeError(f"{module.__name__}.{name} is not implemented")
    result = func(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


def _out_path(user_id: int, tool_id: int, suffix: str) -> Path:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_DIR / f"{user_id}_{tool_id}_out{suffix}"


def _parse_range(text: str):
    """'0-10' or '1,3' -> (start, end) floats/ints; returns None on failure."""
    text = (text or "").strip().replace(" ", "")
    if "-" in text:
        a, b = text.split("-", 1)
        try:
            return float(a), float(b)
        except ValueError:
            return None
    return None


def _parse_ints(text: str):
    try:
        return [int(p) for p in (text or "").replace(" ", "").split(",") if p]
    except ValueError:
        return None


def _parse_size(text: str):
    try:
        w, h = (text or "").lower().replace(" ", "").split("x")
        return int(w), int(h)
    except Exception:
        return None


async def _download_input(message: Message, tool_id: int) -> Path | None:
    """Download the user's photo/document to temp/. Returns None + a reply
    if there is no file or it exceeds the Telegram limit."""
    lang = _lang(message.from_user.id) if message.from_user else "en"
    file_obj = None
    filename = "input"
    if message.photo:
        file_obj = message.photo[-1]
        filename = f"photo_{message.photo[-1].file_unique_id}.jpg"
    elif message.document:
        file_obj = message.document
        filename = message.document.file_name or "file"
    elif message.video:
        file_obj = message.video
        filename = message.video.file_name or "video.mp4"
    elif message.audio:
        file_obj = message.audio
        filename = message.audio.file_name or "audio.mp3"
    elif message.voice:
        file_obj = message.voice
        filename = "voice.ogg"
    if file_obj is None:
        return None
    size = getattr(file_obj, "file_size", None)
    limit = min(MAX_FILE_SIZE, TELEGRAM_LIMIT) if MAX_FILE_SIZE else TELEGRAM_LIMIT
    if size and size > limit:
        await message.answer(_t(lang, "file_too_large"), reply_markup=back_kb(lang))
        return None
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    dest = TEMP_DIR / f"{message.from_user.id}_{tool_id}_in_{Path(filename).name}"
    await message.bot.download(file_obj, destination=dest)
    return dest


async def _send_result(message: Message, result, lang: str, reply_to=None) -> None:
    """Send a service result: a file path, a list of paths, a dict, or text."""
    target = reply_to or message
    if result is None:
        await target.answer(_t(lang, "done"), reply_markup=back_kb(lang))
        return
    if isinstance(result, (list, tuple)):
        for item in result:
            await _send_result(message, item, lang, reply_to=target)
        await target.answer(_t(lang, "done"), reply_markup=back_kb(lang))
        return
    if isinstance(result, dict):
        if "path" in result:
            await _send_result(message, result["path"], lang, reply_to=target)
            return
        text = result.get("text") or result.get("info") or str(result)
        await target.answer(str(text), reply_markup=back_kb(lang))
        return
    if isinstance(result, Path):
        result = str(result)
    if isinstance(result, str) and Path(result).exists() and Path(result).is_file():
        path = Path(result)
        try:
            if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                await target.answer_photo(FSInputFile(path), reply_markup=back_kb(lang))
            else:
                await target.answer_document(FSInputFile(path), reply_markup=back_kb(lang))
        finally:
            path.unlink(missing_ok=True)
        return
    await target.answer(str(result), reply_markup=back_kb(lang))


def _cleanup(paths) -> None:
    for p in paths:
        try:
            if p and Path(p).exists():
                Path(p).unlink()
        except Exception:
            pass


# ---------------------------------------------------------------- tool entry

@router.callback_query(F.data.startswith("tool:"))
async def cb_tool(callback: CallbackQuery, state: FSMContext) -> None:
    """tool:<id> — the single dispatcher for every tool button."""
    try:
        tool_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer()
        return
    user = callback.from_user
    lang = _lang(user.id)
    message = callback.message
    await callback.answer()

    # Banned users cannot use any tool.
    try:
        if is_banned(user.id):
            await message.answer(_t(lang, "banned"), reply_markup=main_menu_kb(lang))
            return
    except Exception:
        pass
    # Disabled services (admin toggle, tool 204).
    try:
        if not is_service_enabled(tool_id):
            await message.answer(_t(lang, "service_disabled"), reply_markup=back_kb(lang))
            return
    except Exception:
        pass
    try:
        log_usage(user.id, tool_id)
    except Exception:
        pass

    try:
        tool = get_tool(tool_id)
    except Exception:
        tool = None
    if tool is None and isinstance(TOOLS, dict):
        tool = TOOLS.get(tool_id)
    kind = str(_tool_field(tool, "kind", "") or "").lower()
    prompt = _tool_field(tool, "prompt") or _tool_field(tool, "description") or ""

    # Delegated ranges — handled by their own modules, not here.
    if 133 <= tool_id <= 155:
        await run_choice_tool(tool_id, message, lang, state)
        return
    if 156 <= tool_id <= 171:
        await handle_group_tool(tool_id, message, lang, state)
        return
    if 172 <= tool_id <= 182:
        await handle_daily_tool(tool_id, message, lang, state)
        return
    if 183 <= tool_id <= 192:
        await handle_security_tool(tool_id, message, lang, state)
        return
    if 193 <= tool_id <= 210:
        await handle_admin_tool(tool_id, message, lang, state, user_id=user.id)
        return

    # Other choice tools (no input needed): public IP, speed test,
    # password / random-name generators.
    if kind == "choice":
        if await _run_core_choice(tool_id, message, lang):
            return

    await state.update_data(tool_id=tool_id)
    if tool_id in PARAM_PROMPTS:
        await state.set_state(ToolStates.waiting_param)
        text = _t(lang, f"param_{tool_id}")
        if text == f"param_{tool_id}":
            text = PARAM_PROMPTS[tool_id]
        await message.answer(text, reply_markup=back_kb(lang))
        return
    await state.set_state(ToolStates.waiting_input)
    needs_file = 1 <= tool_id <= 66 or tool_id in (68, 70, 72, 73, 78, 111)
    await message.answer(
        prompt or _t(lang, "send_file" if needs_file else "send_text"),
        reply_markup=back_kb(lang),
    )


async def _run_core_choice(tool_id: int, message: Message, lang: str) -> bool:
    """Choice tools outside 133-155. Returns True if handled."""
    try:
        if tool_id == 100:  # Password generator
            await message.answer(f"🔑 `{text_service.generate_password(12)}`", reply_markup=back_kb(lang), parse_mode="Markdown")
            return True
        if tool_id == 101:  # Random name generator
            await message.answer(f"🎲 {text_service.random_name()}", reply_markup=back_kb(lang))
            return True
        if tool_id == 103:  # Public IP checker
            await message.answer(f"🌐 {_t(lang, 'your_ip')}: `{await internet_service.public_ip()}`", reply_markup=back_kb(lang), parse_mode="Markdown")
            return True
        if tool_id == 117:  # Internet speed test (needs internet)
            progress = await message.answer(_t(lang, "processing"))
            try:
                result = await internet_service.speed_test()
                await progress.edit_text(str(result), reply_markup=back_kb(lang))
            except Exception as exc:
                log_error("speed_test", str(exc))
                await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
            return True
    except Exception as exc:
        log_error(f"tool_{tool_id}", str(exc))
        await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return True
    return False


@router.message(ToolStates.waiting_param)
async def msg_tool_param(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if not message.text:
        await message.answer(_t(lang, "invalid_input"), reply_markup=back_kb(lang))
        return
    await state.update_data(tool_param=message.text.strip())
    await state.set_state(ToolStates.waiting_input)
    data = await state.get_data()
    tool_id = data.get("tool_id", 0)
    category = _tool_category(tool_id, None)
    await message.answer(
        _t(lang, "send_file" if category in ("image", "video", "audio", "pdf") else "send_text"),
        reply_markup=back_kb(lang),
    )


@router.message(Command("done"), ToolStates.waiting_input)
async def cmd_done_merge(message: Message, state: FSMContext) -> None:
    """Finish a multi-file tool (merge / ZIP / image-to-PDF)."""
    data = await state.get_data()
    tool_id = data.get("tool_id", 0)
    files = data.get("merge_files") or []
    lang = _lang(message.from_user.id) if message.from_user else "en"
    if tool_id not in MERGE_TOOLS or len(files) < 2:
        await message.answer(_t(lang, "send_more_files"), reply_markup=back_kb(lang))
        return
    await state.clear()
    progress = await message.answer(_t(lang, "processing"))
    try:
        result = await _process_merge(tool_id, files, message.from_user.id, data.get("tool_param"))
        await progress.delete()
        await _send_result(message, result, lang)
    except Exception as exc:
        log_error(f"tool_{tool_id}", str(exc))
        try:
            await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
    finally:
        _cleanup(files)


async def _process_merge(tool_id: int, files, user_id: int, param):
    if tool_id == 13:
        return await _svc(image_service, "merge_images", files, _out_path(user_id, tool_id, ".jpg"))
    if tool_id == 15:
        return await _svc(image_service, "image_to_pdf", files, _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 25:
        return await _svc(video_service, "merge_videos", files, _out_path(user_id, tool_id, ".mp4"))
    if tool_id == 41:
        return await _svc(audio_service, "merge_audio", files, _out_path(user_id, tool_id, ".mp3"))
    if tool_id == 53:
        return await _svc(pdf_service, "merge_pdfs", files, _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 67:
        return await _svc(file_service, "create_zip", files, _out_path(user_id, tool_id, ".zip"))
    if tool_id == 69:
        return await _svc(file_service, "merge_files", files, _out_path(user_id, tool_id, ".bin"))
    raise ValueError(f"merge tool {tool_id} not implemented")


@router.message(ToolStates.waiting_input)
async def msg_tool_input(message: Message, state: FSMContext) -> None:
    """waiting_input — dispatch by tool id to the real service function."""
    data = await state.get_data()
    tool_id = data.get("tool_id", 0)
    param = data.get("tool_param")
    lang = _lang(message.from_user.id) if message.from_user else "en"
    user_id = message.from_user.id if message.from_user else 0

    # Multi-file tools collect files until /done.
    if tool_id in MERGE_TOOLS and (message.photo or message.document or message.video or message.audio):
        path = await _download_input(message, tool_id)
        if path is None:
            return  # _download_input already replied (e.g. too large)
        files = list(data.get("merge_files") or [])
        files.append(str(path))
        await state.update_data(merge_files=files)
        await message.answer(
            _t(lang, "file_added").format(count=len(files)), reply_markup=back_kb(lang)
        )
        return

    # Text-only tools (83-101, 118-132, most of 67-82 / 102-117).
    needs_file = 1 <= tool_id <= 66 or tool_id in (68, 70, 72, 73, 78, 111)
    if not needs_file:
        if not message.text and not message.document:
            await message.answer(_t(lang, "send_text"), reply_markup=back_kb(lang))
            return
        await state.clear()
        progress = await message.answer(_t(lang, "processing"))
        try:
            if 211 <= tool_id <= 218:
                # TTS / social tools send voice/video themselves.
                await _handle_new_tool(tool_id, message, lang, user_id)
                await progress.delete()
                return
            result = await _dispatch_text_tool(tool_id, message, param, user_id)
            await progress.delete()
            await _send_result(message, result, lang)
        except Exception as exc:
            log_error(f"tool_{tool_id}", str(exc))
            try:
                await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
            except Exception:
                await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
        return

    # File tools.
    if not (message.photo or message.document or message.video or message.audio or message.voice):
        await message.answer(_t(lang, "send_file"), reply_markup=back_kb(lang))
        return
    await state.clear()
    progress = await message.answer(_t(lang, "processing"))
    in_path = None
    try:
        in_path = await _download_input(message, tool_id)
        if in_path is None:
            await progress.delete()
            return
        result = await _dispatch_file_tool(tool_id, in_path, param, user_id)
        await progress.delete()
        await _send_result(message, result, lang)
    except Exception as exc:
        log_error(f"tool_{tool_id}", str(exc))
        try:
            await progress.edit_text(_t(lang, "error"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "error"), reply_markup=back_kb(lang))
    finally:
        if in_path:
            _cleanup([in_path])


# ---------------------------------------------------------------- new tools (211-218)

_TTS_LANG = {211: "ps", 212: "fa", 213: "en"}
_SOCIAL_SITES = {
    214: ("YouTube", ("youtube.com", "youtu.be")),
    215: ("TikTok", ("tiktok.com",)),
    216: ("Instagram", ("instagram.com",)),
    217: ("Facebook", ("facebook.com", "fb.watch")),
}


def _fmt_duration(seconds) -> str:
    try:
        s = int(seconds or 0)
        return f"{s // 60}:{s % 60:02d}"
    except Exception:
        return "?"


async def _handle_new_tool(tool_id: int, message: Message, lang: str, user_id: int) -> None:
    """Tools 211-218: text-to-speech (211-213) and social download (214-218).
    These send voice/video directly instead of returning a result."""
    text = (message.text or "").strip()
    if 211 <= tool_id <= 213:
        code = _TTS_LANG[tool_id]
        out = _out_path(user_id, tool_id, ".mp3")
        try:
            path, used, fell_back = await asyncio.to_thread(
                audio_service.text_to_speech, text, code, out)
        except RuntimeError as exc:
            if "gtts" in str(exc):
                await message.answer(_t(lang, "tts_not_installed"), reply_markup=back_kb(lang))
            else:
                await message.answer(f"{_t(lang, 'error')}\n{str(exc)[:300]}", reply_markup=back_kb(lang))
            return
        try:
            await message.answer_voice(FSInputFile(path), reply_markup=back_kb(lang))
            if fell_back:
                await message.answer(_t(lang, "tts_fallback"), reply_markup=back_kb(lang))
        finally:
            Path(path).unlink(missing_ok=True)
        return

    # 214-218: social media.
    url = text
    if not url.lower().startswith("http"):
        await message.answer(_t(lang, "social_invalid_url"), reply_markup=back_kb(lang))
        return
    if tool_id == 218:
        try:
            info = await asyncio.to_thread(social_service.get_video_info, url)
        except (ValueError, RuntimeError) as exc:
            await message.answer(f"{_t(lang, 'social_failed')}\n{str(exc)[:300]}", reply_markup=back_kb(lang))
            return
        await message.answer(
            _t(lang, "social_info").format(
                title=info.get("title") or "?",
                uploader=info.get("uploader") or "?",
                duration=_fmt_duration(info.get("duration")),
                views=info.get("view_count") if info.get("view_count") is not None else "?",
            ),
            reply_markup=back_kb(lang),
        )
        return
    site, domains = _SOCIAL_SITES[tool_id]
    if not any(d in url.lower() for d in domains):
        await message.answer(_t(lang, "social_wrong_site").format(site=site),
                             reply_markup=back_kb(lang))
        return
    out_dir = TEMP_DIR / f"dl_{user_id}_{tool_id}"
    try:
        path, title = await asyncio.to_thread(
            social_service.download_video, url, out_dir)
    except (ValueError, RuntimeError) as exc:
        await message.answer(f"{_t(lang, 'social_failed')}\n{str(exc)[:300]}", reply_markup=back_kb(lang))
        return
    try:
        await message.answer_video(
            FSInputFile(path), caption=str(title)[:200], reply_markup=back_kb(lang))
    finally:
        _cleanup([path])
        try:
            out_dir.rmdir()
        except Exception:
            pass


# ---------------------------------------------------------------- dispatch

async def _dispatch_text_tool(tool_id: int, message: Message, param, user_id: int):
    text = (message.text or "").strip()
    if 83 <= tool_id <= 101:
        return await _text_tool(tool_id, text, param)
    if 102 <= tool_id <= 117:
        return await _internet_tool(tool_id, text, message, param, user_id)
    if 118 <= tool_id <= 132:
        return await _calc_tool(tool_id, text)
    if 67 <= tool_id <= 82:
        return await _file_text_tool(tool_id, text, message, param, user_id)
    raise ValueError(f"tool {tool_id} not implemented")


async def _text_tool(tool_id: int, text: str, param):
    m = text_service
    if tool_id == 83:
        return await _svc(m, "word_count", text)
    if tool_id == 84:
        return await _svc(m, "char_count", text)
    if tool_id == 85:
        return await _svc(m, "reverse_text", text)
    if tool_id == 86:
        return await _svc(m, "to_upper", text)
    if tool_id == 87:
        return await _svc(m, "to_lower", text)
    if tool_id == 88:
        return await _svc(m, "clean_text", text)
    if tool_id == 89:
        return await _svc(m, "remove_duplicate_words", text)
    if tool_id == 90:
        return await _svc(m, "sort_text", text)
    if tool_id == 91:
        return await _svc(m, "split_text_lines", text)
    if tool_id == 92:
        return await _svc(m, "join_text_lines", text)
    if tool_id == 93:
        return await _svc(m, "unicode_convert", text)
    if tool_id == 94:
        return await _svc(m, "url_encode", text)
    if tool_id == 95:
        return await _svc(m, "url_decode", text)
    if tool_id == 96:
        return await _svc(m, "html_encode", text)
    if tool_id == 97:
        return await _svc(m, "html_decode", text)
    if tool_id == 98:
        return await _svc(m, "stylish_fonts", text)
    if tool_id == 99:
        return await _svc(m, "emoji_search", text)
    if tool_id == 100:
        length = int(text) if text.isdigit() else 12
        return await _svc(m, "generate_password", length)
    if tool_id == 101:
        return await _svc(m, "random_name")
    raise ValueError(f"text tool {tool_id} not implemented")


async def _internet_tool(tool_id: int, text: str, message: Message, param, user_id: int):
    m = internet_service
    if tool_id == 102:
        return await _svc(m, "ip_info", text)
    if tool_id == 104:
        return await _svc(m, "dns_lookup", text)
    if tool_id == 105:
        return await _svc(m, "domain_info", text)
    if tool_id == 106:
        return await _svc(m, "whois_lookup", text)
    if tool_id == 107:
        return await _svc(m, "ping_host", text)
    if tool_id == 108:
        return await _svc(m, "http_status", text)
    if tool_id == 109:
        return await _svc(m, "http_headers", text)
    if tool_id == 110:
        return await _svc(m, "generate_qr", text, _out_path(user_id, tool_id, ".png"))
    if tool_id == 112:
        return await _svc(m, "generate_barcode", text, _out_path(user_id, tool_id, ".png"))
    if tool_id == 113:
        return await _svc(m, "shorten_url", text)
    if tool_id == 114:
        return await _svc(m, "website_screenshot", text, _out_path(user_id, tool_id, ".png"))
    if tool_id == 115:
        return await _svc(m, "website_title", text)
    if tool_id == 116:
        return await _svc(m, "extract_links", text)
    raise ValueError(f"internet tool {tool_id} not implemented")


async def _calc_tool(tool_id: int, text: str):
    m = calc_service
    mapping = {
        118: "calculate", 119: "percentage_text", 120: "age_calculator", 121: "bmi_calculator",
        122: "date_difference", 123: "time_calculator", 124: "days_calculator",
        125: "unit_converter", 126: "weight_converter", 127: "length_converter",
        128: "temperature_converter", 129: "volume_converter", 130: "area_calculator",
        131: "interest_calculator", 132: "solve_equation",
    }
    func = mapping.get(tool_id)
    if not func:
        raise ValueError(f"calculator tool {tool_id} not implemented")
    return await _svc(m, func, text)


async def _file_text_tool(tool_id: int, text: str, message: Message, param, user_id: int):
    m = file_service
    if tool_id in (74, 75, 76, 77):
        func = {74: "create_text_file", 75: "create_csv", 76: "create_json", 77: "create_xml"}[tool_id]
        suffix = {74: ".txt", 75: ".csv", 76: ".json", 77: ".xml"}[tool_id]
        return await _svc(m, func, text, _out_path(user_id, tool_id, suffix))
    if tool_id == 79:
        return await _svc(m, "md5_hash", text)
    if tool_id == 80:
        return await _svc(m, "sha256_hash", text)
    if tool_id == 81:
        return await _svc(m, "base64_encode", text)
    if tool_id == 82:
        return await _svc(m, "base64_decode", text)
    raise ValueError(f"file tool {tool_id} not implemented")


async def _dispatch_file_tool(tool_id: int, in_path: Path, param, user_id: int):
    if 1 <= tool_id <= 22:
        return await _image_tool(tool_id, in_path, param, user_id)
    if 23 <= tool_id <= 39:
        return await _video_tool(tool_id, in_path, param, user_id)
    if 40 <= tool_id <= 51:
        return await _audio_tool(tool_id, in_path, param, user_id)
    if 52 <= tool_id <= 66:
        return await _pdf_tool(tool_id, in_path, param, user_id)
    if 67 <= tool_id <= 82:
        return await _file_tool(tool_id, in_path, param, user_id)
    if tool_id == 111:  # QR code reader (image input, internet range)
        return await _svc(internet_service, "read_qr", in_path)
    raise ValueError(f"file tool {tool_id} not implemented")


async def _image_tool(tool_id: int, src: Path, param, user_id: int):
    m = image_service
    if tool_id == 1:
        return await _svc(m, "compress_image", src, _out_path(user_id, tool_id, ".jpg"), 70)
    if tool_id == 2:
        size = _parse_size(param or "")
        if not size:
            raise ValueError("bad size, use WIDTHxHEIGHT e.g. 800x600")
        return await _svc(m, "resize_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), *size)
    if tool_id == 3:
        box = _parse_ints(param or "")
        if not box or len(box) != 4:
            raise ValueError("bad crop box, use x,y,width,height")
        return await _svc(m, "crop_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), tuple(box))
    if tool_id == 4:
        return await _svc(m, "rotate_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), int(param or 90))
    if tool_id == 5:
        return await _svc(m, "flip_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), "horizontal")
    if tool_id == 6:
        return await _svc(m, "convert_to_bw", src, _out_path(user_id, tool_id, ".jpg"))
    if tool_id == 7:
        return await _svc(m, "blur_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), float(param or 5))
    if tool_id == 8:
        return await _svc(m, "sharpen_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"))
    if tool_id in (9, 10, 11, 12):
        fmt = {9: "jpg", 10: "png", 11: "webp", 12: "gif"}[tool_id]
        return await _svc(m, "convert_image", src, _out_path(user_id, tool_id, f".{fmt}"), fmt)
    if tool_id == 14:
        out_dir = TEMP_DIR / f"split_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "split_image", src, out_dir)
    if tool_id == 16:
        return await _svc(m, "create_collage", [src], _out_path(user_id, tool_id, ".jpg"))
    if tool_id == 17:
        parts = (param or "1.2,1.1").split(",")
        return await _svc(m, "adjust_colors", src, _out_path(user_id, tool_id, src.suffix or ".jpg"),
                    float(parts[0]), float(parts[1]) if len(parts) > 1 else 1.0)
    if tool_id == 18:
        return await _svc(m, "add_text_to_image", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), param or "")
    if tool_id == 19:
        return await _svc(m, "add_watermark", src, _out_path(user_id, tool_id, src.suffix or ".jpg"), param or "")
    if tool_id == 20:
        return await _svc(m, "image_info", src)
    if tool_id == 21:
        return await _svc(m, "ocr_image", src)
    if tool_id == 22:
        return await _svc(m, "change_background", src, _out_path(user_id, tool_id, ".png"), param or "white")
    raise ValueError(f"image tool {tool_id} not implemented")


async def _video_tool(tool_id: int, src: Path, param, user_id: int):
    m = video_service
    if tool_id == 23:
        return await _svc(m, "compress_video", src, _out_path(user_id, tool_id, ".mp4"))
    if tool_id == 24:
        rng = _parse_range(param or "")
        if not rng:
            raise ValueError("bad range, use start-end e.g. 0-10")
        return await _svc(m, "cut_video", src, _out_path(user_id, tool_id, ".mp4"), rng[0], max(0.1, rng[1] - rng[0]))
    if tool_id == 26:
        return await _svc(m, "convert_video", src, _out_path(user_id, tool_id, ".mp4"), "mp4")
    if tool_id == 27:
        return await _svc(m, "video_to_gif", src, _out_path(user_id, tool_id, ".gif"))
    if tool_id == 28:
        return await _svc(m, "extract_audio", src, _out_path(user_id, tool_id, ".mp3"))
    if tool_id == 29:
        out_dir = TEMP_DIR / f"frames_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "extract_frames", src, out_dir, int(param or 3))
    if tool_id == 30:
        return await _svc(m, "rotate_video", src, _out_path(user_id, tool_id, ".mp4"), int(param or 90))
    if tool_id == 31:
        return await _svc(m, "change_volume", src, _out_path(user_id, tool_id, ".mp4"), 1.5)
    if tool_id == 32:
        return await _svc(m, "change_volume", src, _out_path(user_id, tool_id, ".mp4"), 0.5)
    if tool_id == 33:
        return await _svc(m, "mute_video", src, _out_path(user_id, tool_id, ".mp4"))
    if tool_id == 34:
        _sz = _parse_size(param or "1280x720") or (1280, 720)
        return await _svc(m, "change_resolution", src, _out_path(user_id, tool_id, ".mp4"), _sz[0], _sz[1])
    if tool_id == 35:
        return await _svc(m, "change_speed", src, _out_path(user_id, tool_id, ".mp4"), float(param or 0.5))
    if tool_id == 36:
        return await _svc(m, "change_speed", src, _out_path(user_id, tool_id, ".mp4"), float(param or 2))
    if tool_id == 37:
        return await _svc(m, "add_watermark_video", src, _out_path(user_id, tool_id, ".mp4"), param or "")
    if tool_id == 38:
        return await _svc(m, "add_text_to_video", src, _out_path(user_id, tool_id, ".mp4"), param or "")
    if tool_id == 39:
        return await _svc(m, "video_info", src)
    raise ValueError(f"video tool {tool_id} not implemented")


async def _audio_tool(tool_id: int, src: Path, param, user_id: int):
    m = audio_service
    if tool_id == 40:
        rng = _parse_range(param or "")
        if not rng:
            raise ValueError("bad range, use start-end e.g. 0-30")
        return await _svc(m, "cut_audio", src, _out_path(user_id, tool_id, ".mp3"), rng[0], max(0.1, rng[1] - rng[0]))
    if tool_id == 42:
        return await _svc(m, "convert_audio", src, _out_path(user_id, tool_id, ".wav"), "wav")
    if tool_id == 43:
        return await _svc(m, "convert_audio", src, _out_path(user_id, tool_id, ".mp3"), "mp3")
    if tool_id == 44:
        return await _svc(m, "compress_audio", src, _out_path(user_id, tool_id, ".mp3"))
    if tool_id == 45:
        return await _svc(m, "change_volume", src, _out_path(user_id, tool_id, ".mp3"), 1.5)
    if tool_id == 46:
        return await _svc(m, "change_volume", src, _out_path(user_id, tool_id, ".mp3"), 0.5)
    if tool_id == 47:
        return await _svc(m, "normalize_audio", src, _out_path(user_id, tool_id, ".mp3"))
    if tool_id == 48:
        return await _svc(m, "add_fade", src, _out_path(user_id, tool_id, ".mp3"), float(param or 3))
    if tool_id == 49:
        return await _svc(m, "remove_silence", src, _out_path(user_id, tool_id, ".mp3"))
    if tool_id == 50:
        return await _svc(m, "audio_info", src)
    if tool_id == 51:
        out_dir = TEMP_DIR / f"audio_split_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "split_audio", src, out_dir, int(param or 2))
    raise ValueError(f"audio tool {tool_id} not implemented")


async def _pdf_tool(tool_id: int, src: Path, param, user_id: int):
    m = pdf_service
    if tool_id == 52:
        return await _svc(m, "images_to_pdf", [src], _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 54:
        out_dir = TEMP_DIR / f"pdf_split_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "split_pdf", src, out_dir)
    if tool_id == 55:
        return await _svc(m, "compress_pdf", src, _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 56:
        out_dir = TEMP_DIR / f"pdf_imgs_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "pdf_to_images", src, out_dir)
    if tool_id == 57:
        return await _svc(m, "extract_text_from_pdf", src)
    if tool_id == 58:
        return await _svc(m, "rotate_pdf", src, _out_path(user_id, tool_id, ".pdf"), int(param or 90))
    if tool_id == 59:
        pages = _parse_ints(param or "")
        if not pages:
            raise ValueError("bad pages, use e.g. 1,3")
        return await _svc(m, "delete_pdf_pages", src, _out_path(user_id, tool_id, ".pdf"), pages)
    if tool_id == 60:
        order = _parse_ints(param or "")
        if not order:
            raise ValueError("bad order, use e.g. 3,1,2")
        return await _svc(m, "reorder_pdf", src, _out_path(user_id, tool_id, ".pdf"), order)
    if tool_id == 61:
        return await _svc(m, "add_watermark_pdf", src, _out_path(user_id, tool_id, ".pdf"), param or "")
    if tool_id == 62:
        return await _svc(m, "add_page_numbers", src, _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 63:
        return await _svc(m, "pdf_info", src)
    if tool_id == 64:
        return await _svc(m, "txt_to_pdf", src, _out_path(user_id, tool_id, ".pdf"))
    if tool_id == 65:
        return await _svc(m, "pdf_to_txt", src, _out_path(user_id, tool_id, ".txt"))
    if tool_id == 66:
        rng = _parse_range(param or "")
        pages = list(range(int(rng[0]), int(rng[1]) + 1)) if rng else _parse_ints(param or "")
        if not pages:
            raise ValueError("bad pages, use e.g. 1-3")
        return await _svc(m, "extract_pdf_pages", src, _out_path(user_id, tool_id, ".pdf"), pages)
    raise ValueError(f"pdf tool {tool_id} not implemented")


async def _file_tool(tool_id: int, src: Path, param, user_id: int):
    m = file_service
    if tool_id == 68:
        out_dir = TEMP_DIR / f"unzip_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "extract_zip", src, out_dir)
    if tool_id == 70:
        out_dir = TEMP_DIR / f"split_{user_id}_{tool_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        return await _svc(m, "split_file", src, 1.0, out_dir)
    if tool_id == 71:
        return await _svc(m, "rename_file", src, param or src.name)
    if tool_id == 72:
        return await _svc(m, "copy_file", src, TEMP_DIR)
    if tool_id == 73:
        return await _svc(m, "file_size_info", src)
    if tool_id == 78:
        return await _svc(m, "file_hash", src)
    raise ValueError(f"file tool {tool_id} not implemented")


# Backwards-compatible alias: main.py may import the dispatcher this way.
tool_router = router
