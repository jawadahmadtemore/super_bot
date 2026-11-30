"""Education (133-144) and entertainment (145-155) choice tools.

This module owns ``run_choice_tool(tool_id, message, lang)`` — the single
entry point used by handlers.tools_handler for every ``kind == "choice"``
tool in this range.  It returns True when the tool was handled here, so
tools_handler can fall back to its own dispatcher for other choice tools.
No ``tool:<id>`` callback is registered here, which avoids duplicate
handling with tools_handler (the only router that registers it).

Quiz tools (139/152) use a small FSM: 5 questions, one inline-keyboard
question at a time, score at the end.
"""
import random

import aiohttp
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import get_language, log_usage
from keyboards.main_menu import back_kb, main_menu_kb
from services import edu_data
from utils.i18n import get_text

router = Router()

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


def _data(name: str, fallback):
    """edu_data attribute with a built-in fallback so the tool still works."""
    return getattr(edu_data, name, None) or fallback


JOKES = _data("JOKES", [
    "Why did the scarecrow win an award? Because he was outstanding in his field!",
    "Why don't scientists trust atoms? Because they make up everything!",
    "I told my computer I needed a break, and now it won't stop sending me KitKat ads.",
    "Why did the math book look sad? It had too many problems.",
])
RIDDLES = _data("RIDDLES", [
    ("I speak without a mouth and hear without ears. What am I?", "An echo."),
    ("The more of me you take, the more you leave behind. What am I?", "Footsteps."),
    ("What has keys but can't open a single lock?", "A piano."),
    ("What gets wetter the more it dries?", "A towel."),
])
TRUTH = _data("TRUTH_QUESTIONS", [
    "What is the funniest thing you have ever done?",
    "What is a skill you wish you had?",
    "What is your favourite food and why?",
    "Have you ever told a white lie to a friend?",
])
DARE = _data("DARE_TASKS", [
    "Sing the chorus of your favourite song out loud.",
    "Do 10 jumping jacks right now.",
    "Speak in a funny voice for the next minute.",
    "Draw a cat using only emojis in your next message.",
])
EMOJIS = ["😀", "😂", "🥰", "😎", "🤔", "🎉", "🔥", "🌙", "⭐", "🍕", "⚽", "🎵"]


class QuizStates(StatesGroup):
    answering = State()


# ---------------------------------------------------------------- quiz

def _quiz_questions(tool_id: int):
    if tool_id == 139:  # exam questions
        pool = _data("EXAM_QUESTIONS", None) or _data("QUIZ_QUESTIONS", [])
    elif tool_id == 141:  # general knowledge
        pool = _data("GK_QUESTIONS", None) or _data("QUIZ_QUESTIONS", [])
    else:  # 140 / 152 quiz games
        pool = _data("QUIZ_QUESTIONS", [])
    if not pool:
        pool = [
            {"question": "What is 7 x 8?", "options": ["54", "56", "48", "64"], "answer": 1},
            {"question": "What is the capital of France?", "options": ["London", "Berlin", "Paris", "Madrid"], "answer": 2},
            {"question": "Which planet is known as the Red Planet?", "options": ["Venus", "Mars", "Jupiter", "Saturn"], "answer": 1},
            {"question": "What is 15 + 27?", "options": ["40", "41", "42", "43"], "answer": 2},
            {"question": "How many days are in a leap year?", "options": ["365", "366", "364", "367"], "answer": 1},
        ]
    questions = list(pool)
    random.shuffle(questions)
    return questions[:5]


def _quiz_kb(q_index: int, options) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=opt, callback_data=f"quiz:{q_index}:{i}")]
        for i, opt in enumerate(options)
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def _ask_question(message_or_cb, state: FSMContext, lang: str) -> None:
    data = await state.get_data()
    questions = data["quiz_questions"]
    index = data["quiz_index"]
    q = questions[index]
    text = f"❓ {index + 1}/5: {q['question']}"
    kb = _quiz_kb(index, q["options"])
    if isinstance(message_or_cb, CallbackQuery):
        await message_or_cb.message.edit_text(text, reply_markup=kb)
    else:
        await message_or_cb.answer(text, reply_markup=kb)


async def _start_quiz(message: Message, state: FSMContext, lang: str, tool_id: int) -> None:
    questions = _quiz_questions(tool_id)
    await state.set_state(QuizStates.answering)
    await state.update_data(quiz_questions=questions, quiz_index=0, quiz_score=0, quiz_tool=tool_id)
    await _ask_question(message, state, lang)


@router.callback_query(QuizStates.answering, F.data.startswith("quiz:"))
async def cb_quiz_answer(callback: CallbackQuery, state: FSMContext) -> None:
    lang = _lang(callback.from_user.id)
    data = await state.get_data()
    questions = data.get("quiz_questions") or []
    index = data.get("quiz_index", 0)
    try:
        _, _, chosen = callback.data.split(":")
        chosen = int(chosen)
    except Exception:
        await callback.answer()
        return
    if index >= len(questions):
        await state.clear()
        return
    q = questions[index]
    score = data.get("quiz_score", 0)
    if chosen == q.get("answer"):
        score += 1
        await callback.answer("✅ Correct!")
    else:
        correct = q["options"][q["answer"]] if q.get("answer") is not None else "?"
        await callback.answer(f"❌ Correct answer: {correct}", show_alert=False)
    index += 1
    await state.update_data(quiz_index=index, quiz_score=score)
    if index >= len(questions):
        await state.clear()
        await callback.message.edit_text(
            _t(lang, "quiz_done").format(score=score, total=len(questions)),
            reply_markup=back_kb(lang),
        )
        return
    await _ask_question(callback, state, lang)


# ---------------------------------------------------------------- education

class DictStates(StatesGroup):
    waiting_word = State()
    waiting_surah = State()


@router.message(DictStates.waiting_word)
async def msg_dictionary_word(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    word = (message.text or "").strip().split()[0] if message.text else ""
    await state.clear()
    if not word:
        await message.answer(_t(lang, "invalid_input"), reply_markup=main_menu_kb(lang))
        return
    progress = await message.answer(_t(lang, "processing"))
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}") as r:
                if r.status != 200:
                    raise ValueError(f"HTTP {r.status}")
                data = await r.json()
        entry = data[0]
        meanings = []
        phonetic = entry.get("phonetic") or ""
        for m in entry.get("meanings", [])[:3]:
            for d in m.get("definitions", [])[:2]:
                meanings.append(f"• ({m.get('partOfSpeech', '')}) {d.get('definition', '')}")
        text = f"📖 *{entry.get('word', word)}*\n"
        if phonetic:
            text += f"🔊 Pronunciation: {phonetic}\n"
        text += "\n".join(meanings) or _t(lang, "not_found")
        await progress.edit_text(text, reply_markup=back_kb(lang), parse_mode="Markdown")
    except Exception as exc:
        from database import log_error
        log_error("dictionary", str(exc))
        try:
            await progress.edit_text(_t(lang, "not_found"), reply_markup=back_kb(lang))
        except Exception:
            await message.answer(_t(lang, "not_found"), reply_markup=back_kb(lang))


@router.message(DictStates.waiting_surah)
async def msg_surah_number(message: Message, state: FSMContext) -> None:
    lang = _lang(message.from_user.id) if message.from_user else "en"
    await state.clear()
    try:
        number = int((message.text or "").strip())
        if not 1 <= number <= 114:
            raise ValueError
    except Exception:
        await message.answer(_t(lang, "invalid_input"), reply_markup=main_menu_kb(lang))
        return
    progress = await message.answer(_t(lang, "processing"))
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.get(f"https://api.alquran.cloud/v1/surah/{number}") as r:
                if r.status != 200:
                    raise ValueError(f"HTTP {r.status}")
                data = await r.json()
        surah = data["data"]
        text = (
            f"📖 {surah.get('englishName', '')} ({surah.get('name', '')})\n"
            f"Number: {surah.get('number')} • Ayahs: {surah.get('numberOfAyahs')} • "
            f"Revelation: {surah.get('revelationType', '')}\n\n"
            f"{surah.get('englishNameTranslation', '')}"
        )
        await progress.edit_text(text, reply_markup=back_kb(lang))
    except Exception as exc:
        from database import log_error
        log_error("quran", str(exc))
        surahs = _data("QURAN_SURAHS", [])
        fallback = ""
        if surahs and number - 1 < len(surahs):
            s = surahs[number - 1]
            fallback = f"📖 {s}" if isinstance(s, str) else f"📖 {s.get('name', s)}"
        try:
            await progress.edit_text(
                fallback or _t(lang, "error"), reply_markup=back_kb(lang)
            )
        except Exception:
            await message.answer(fallback or _t(lang, "error"), reply_markup=back_kb(lang))


# ---------------------------------------------------------------- choice dispatcher

async def run_choice_tool(tool_id: int, message: Message, lang: str, state: FSMContext) -> bool:
    """Run a choice tool (133-155) immediately. Returns True if handled.

    ``message`` is the Message to reply to (from the tool:<id> callback the
    caller passes ``callback.message``). Usage is logged by the caller.
    """
    if tool_id == 133:  # English vocabulary
        vocab = _data("VOCABULARY", []) or _data("DAILY_VOCAB", [])
        if not vocab:
            vocab = ["Serendipity — finding something good without looking for it.",
                     "Ephemeral — lasting for a very short time.",
                     "Resilient — able to recover quickly from difficulties."]
        await message.answer("📚 " + "\n• ".join(vocab[:5]), reply_markup=back_kb(lang))
        return True
    if tool_id == 134:  # Dictionary — needs a word first
        await state.set_state(DictStates.waiting_word)
        await message.answer(_t(lang, "send_word"), reply_markup=back_kb(lang))
        return True
    if tool_id == 135:  # Pronunciation (dictionary phonetics, text form)
        await state.set_state(DictStates.waiting_word)
        await message.answer(
            _t(lang, "send_word_pronunciation"), reply_markup=back_kb(lang)
        )
        return True
    if tool_id == 136:  # Daily vocabulary
        vocab = _data("DAILY_VOCAB", []) or _data("VOCABULARY", [])
        word = random.choice(vocab) if vocab else "Perseverance — continued effort despite difficulty."
        await message.answer(f"📚 {_t(lang, 'daily_vocab')}\n\n• {word}", reply_markup=back_kb(lang))
        return True
    if tool_id == 137:  # Math formulas
        formulas = _data("MATH_FORMULAS", []) or [
            "Area of circle: π × r²", "Pythagoras: a² + b² = c²",
            "Quadratic: x = (−b ± √(b²−4ac)) / 2a",
            "Area of triangle: ½ × base × height",
        ]
        await message.answer("📐 " + "\n• ".join(formulas), reply_markup=back_kb(lang))
        return True
    if tool_id == 138:  # Multiplication tables
        rows = [f"{n} × {i} = {n * i}" for i in range(1, 11)]
        n = random.randint(2, 9)
        rows = [f"{n} × {i} = {n * i}" for i in range(1, 11)]
        await message.answer(f"✖️ {_t(lang, 'multiplication_table')} {n}:\n" + "\n".join(rows),
                             reply_markup=back_kb(lang))
        return True
    if tool_id in (139, 140, 141, 152):  # exam / quiz / GK / quiz game
        await _start_quiz(message, state, lang, tool_id)
        return True
    if tool_id == 142:  # Quran surahs
        surahs = _data("QURAN_SURAHS", [])
        if surahs:
            names = [s if isinstance(s, str) else s.get("name", str(s)) for s in surahs[:114]]
            text = "📖 " + "\n".join(f"{i + 1}. {name}" for i, name in enumerate(names[:20]))
            text += f"\n\n{_t(lang, 'send_surah_number')}"
        else:
            text = f"📖 {_t(lang, 'send_surah_number')}"
        await state.set_state(DictStates.waiting_surah)
        await message.answer(text, reply_markup=back_kb(lang))
        return True
    if tool_id == 143:  # Hadith collection
        hadiths = _data("HADITHS", []) or [
            "“Actions are but by intentions.” — Sahih al-Bukhari 1",
            "“None of you truly believes until he loves for his brother what he loves for himself.” — Sahih al-Bukhari 13",
            "“The best among you are those who learn the Qur'an and teach it.” — Sahih al-Bukhari 5027",
        ]
        await message.answer("📜 " + random.choice(hadiths), reply_markup=back_kb(lang))
        return True
    if tool_id == 144:  # Study notes
        notes = _data("STUDY_NOTES", []) or [
            "Study in short focused sessions (25 min) with 5-minute breaks.",
            "Teach what you learn — explaining cements memory.",
            "Review notes the same day, then again after a week.",
        ]
        await message.answer("📝 " + "\n• ".join(notes), reply_markup=back_kb(lang))
        return True
    if tool_id == 145:  # Jokes
        await message.answer("😂 " + random.choice(JOKES), reply_markup=back_kb(lang))
        return True
    if tool_id == 146:  # Riddles
        q, a = random.choice(RIDDLES)
        await message.answer(f"🧩 {q}\n\n||{a}||", reply_markup=back_kb(lang), parse_mode="Markdown")
        return True
    if tool_id == 147:  # Coin flip
        await message.answer(f"🪙 {random.choice(['Heads', 'Tails'])}", reply_markup=back_kb(lang))
        return True
    if tool_id == 148:  # Dice
        await message.answer(f"🎲 {random.randint(1, 6)}", reply_markup=back_kb(lang))
        return True
    if tool_id == 149:  # Random number
        await message.answer(f"🔢 {random.randint(1, 100)}", reply_markup=back_kb(lang))
        return True
    if tool_id == 150:  # Random name picker
        names = _data("RANDOM_NAMES", []) or ["Ahmad", "Sara", "Omar", "Fatima", "Ali", "Maryam"]
        await message.answer(f"🎲 {random.choice(names)}", reply_markup=back_kb(lang))
        return True
    if tool_id == 151:  # Name competition
        names = _data("RANDOM_NAMES", []) or ["Ahmad", "Sara", "Omar", "Fatima", "Ali", "Maryam"]
        winner = random.choice(names)
        await message.answer(f"🏆 {_t(lang, 'winner')}: {winner}", reply_markup=back_kb(lang))
        return True
    if tool_id == 153:  # Question games
        questions = _data("QUESTION_GAMES", []) or [
            "If you could visit any country, where would you go?",
            "What superpower would you choose?",
            "What is your favourite childhood memory?",
        ]
        await message.answer("💬 " + random.choice(questions), reply_markup=back_kb(lang))
        return True
    if tool_id == 154:  # Truth or dare
        if random.random() < 0.5:
            await message.answer("✅ Truth: " + random.choice(TRUTH), reply_markup=back_kb(lang))
        else:
            await message.answer("🔥 Dare: " + random.choice(DARE), reply_markup=back_kb(lang))
        return True
    if tool_id == 155:  # Random emoji
        await message.answer(f"🎲 {random.choice(EMOJIS)}", reply_markup=back_kb(lang))
        return True
    return False
