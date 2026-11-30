"""Text tools service — pure Python, no network, no external libraries.

Every function is synchronous and returns a plain string (or a dict/list
where noted), so handlers can call them directly and format the result.
"""
from __future__ import annotations

import html
import random
import re
import secrets
import string
import unicodedata
import urllib.parse

# ------------------------------------------------------------------ counters
def word_count(text: str) -> int:
    return len(text.split())


def char_count(text: str) -> int:
    return len(text)


def char_count_no_spaces(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def line_count(text: str) -> int:
    return len(text.splitlines()) if text.strip() else 0


def sentence_count(text: str) -> int:
    return len([s for s in re.split(r"[.!?]+", text) if s.strip()])


# ------------------------------------------------------------- transforms
def reverse_text(text: str) -> str:
    return text[::-1]


def to_upper(text: str) -> str:
    return text.upper()


def to_lower(text: str) -> str:
    return text.lower()


def to_title(text: str) -> str:
    return text.title()


def clean_text(text: str) -> str:
    """Collapse repeated whitespace, strip blank lines, trim each line."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def remove_duplicates(text: str) -> str:
    """Remove duplicate words, keeping the first occurrence and order."""
    seen: set[str] = set()
    out: list[str] = []
    for word in text.split():
        key = word.lower()
        if key not in seen:
            seen.add(key)
            out.append(word)
    return " ".join(out)


def sort_text(text: str, reverse: bool = False) -> str:
    """Sort lines alphabetically (case-insensitive)."""
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(sorted(lines, key=str.lower, reverse=reverse))


def split_lines(text: str, words_per_line: int = 5) -> str:
    """Re-wrap text so each line holds at most ``words_per_line`` words."""
    if words_per_line < 1:
        raise ValueError("Words per line must be at least 1.")
    words = text.split()
    return "\n".join(" ".join(words[i:i + words_per_line])
                     for i in range(0, len(words), words_per_line))


def join_lines(text: str, separator: str = " ") -> str:
    return separator.join(line.strip() for line in text.splitlines() if line.strip())


# ------------------------------------------------------------------ encodings
def unicode_convert(text: str) -> str:
    """Show each character as U+XXXX plus its name, and \\uXXXX escapes."""
    parts = []
    for ch in text:
        try:
            name = unicodedata.name(ch)
        except ValueError:
            name = "(no name)"
        parts.append(f"{ch}  U+{ord(ch):04X}  {name}")
    escapes = "".join(f"\\u{ord(ch):04x}" for ch in text)
    return "\n".join(parts) + f"\n\nEscaped: {escapes}"


def url_encode(text: str) -> str:
    return urllib.parse.quote(text, safe="")


def url_decode(text: str) -> str:
    return urllib.parse.unquote_plus(text)


def html_encode(text: str) -> str:
    return html.escape(text)


def html_decode(text: str) -> str:
    return html.unescape(text)


# ------------------------------------------------------------- stylish fonts
# Small map of plain ASCII letters -> styled alphabets (no external libs).
_STYLES = {
    "bold": "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    "italic": "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍",
    "bold_italic": "𝒂𝒃𝒄𝒅𝒆𝒇𝒈𝒉𝒊𝒋𝒌𝒍𝒎𝒏𝒐𝒑𝒒𝒓𝒔𝒕𝒖𝒗𝒘𝒙𝒚𝒛𝑨𝑩𝑪𝑫𝑬𝑭𝑮𝑯𝑰𝑱𝑲𝑳𝑴𝑵𝑶𝑷𝑸𝑹𝑺𝑻𝑼𝑽𝑾𝑿𝒀𝒁",
    "script": "𝒶𝒷𝒸𝒹ℯ𝒻ℊ𝒽𝒾𝒿𝓀𝓁𝓂𝓃ℴ𝓅𝓆𝓇𝓈𝓉𝓊𝓋𝓌𝓍𝓎𝓏𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵",
    "monospace": "𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    "circled": "ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ",
    "small_caps": "ᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "upside_down": "ɐqɔpǝɟɓɥıɾʞlɯuodbɹsʇnʌʍxʎz∀ᗺƆᗡƎℲ⅁HIᐞꓘ⅂WNOԀΌᴚS⊥∩ΛMX⅄Z",
}
_PLAIN = string.ascii_lowercase + string.ascii_uppercase + string.digits


def _apply_style(text: str, styled_alphabet: str) -> str:
    table = {}
    for plain_ch, styled_ch in zip(_PLAIN, styled_alphabet):
        table[plain_ch] = styled_ch
    return "".join(table.get(ch, ch) for ch in text)


def stylish_fonts(text: str) -> dict[str, str]:
    """Return {style_name: styled text} for each available style."""
    out = {}
    for name, alphabet in _STYLES.items():
        if name == "upside_down":
            out[name] = _apply_style(text, alphabet)[::-1]
        else:
            out[name] = _apply_style(text, alphabet)
    return out


# -------------------------------------------------------------------- emoji
_EMOJI_INDEX: dict[str, list[str]] = {
    "happy": ["😀", "😄", "😁", "😊", "😂", "🤣", "😃"],
    "love": ["❤️", "💕", "😍", "🥰", "💖", "💘", "😘"],
    "sad": ["😢", "😭", "😔", "😞", "😟", "🥺"],
    "angry": ["😠", "😡", "🤬", "😤"],
    "food": ["🍕", "🍔", "🍟", "🌮", "🍣", "🍩", "🍰", "🍎"],
    "animal": ["🐶", "🐱", "🦁", "🐘", "🐼", "🦊", "🐸", "🐵"],
    "sport": ["⚽", "🏀", "🏈", "🎾", "🏊", "🚴", "🏋️"],
    "nature": ["🌸", "🌻", "🌲", "🌊", "☀️", "🌙", "⭐", "🌈"],
    "party": ["🎉", "🎊", "🥳", "🎂", "🎁", "🎈"],
    "money": ["💰", "💵", "💳", "🤑"],
    "music": ["🎵", "🎶", "🎧", "🎤", "🎸"],
    "travel": ["✈️", "🚗", "🚢", "🏖️", "🗺️"],
    "school": ["📚", "✏️", "🎓", "📝"],
    "phone": ["📱", "💻", "⌚", "📷"],
    "health": ["💪", "🏥", "🩺", "💊"],
    "weather": ["☀️", "🌧️", "❄️", "⛈️", "🌤️"],
    "fire": ["🔥", "💥", "✨"],
    "ok": ["👍", "👏", "🙏", "👌", "✅"],
}


def emoji_search(query: str) -> list[str]:
    """Local keyword -> emoji list. Falls back to a fuzzy substring match."""
    q = query.strip().lower()
    if q in _EMOJI_INDEX:
        return _EMOJI_INDEX[q]
    found: list[str] = []
    for key, emojis in _EMOJI_INDEX.items():
        if q in key or key in q:
            found.extend(emojis)
    return found or ["😀", "😊", "🎉", "❤️", "👍"]


def random_emoji() -> str:
    all_emoji = [e for group in _EMOJI_INDEX.values() for e in group]
    return random.choice(all_emoji)


# ------------------------------------------------------- password / names
def password_generator(length: int = 16, symbols: bool = True) -> str:
    """Cryptographically secure password (secrets module)."""
    if length < 4 or length > 128:
        raise ValueError("Password length must be 4-128.")
    alphabet = string.ascii_letters + string.digits
    if symbols:
        alphabet += "!@#$%^&*()-_=+"
    # Guarantee at least one of each class.
    pwd = [secrets.choice(string.ascii_lowercase),
           secrets.choice(string.ascii_uppercase),
           secrets.choice(string.digits)]
    if symbols:
        pwd.append(secrets.choice("!@#$%^&*()-_=+"))
    pwd += [secrets.choice(alphabet) for _ in range(length - len(pwd))]
    secrets.SystemRandom().shuffle(pwd)
    return "".join(pwd)


_BOY_NAMES = ["Ahmad", "Ali", "Omar", "Bilal", "Hamza", "Yusuf", "Khalid", "Hassan",
              "Ibrahim", "Mustafa", "Tariq", "Farid", "Naseer", "Zahir", "Rahim"]
_GIRL_NAMES = ["Aisha", "Fatima", "Maryam", "Zahra", "Layla", "Sara", "Noor", "Hana",
               "Amina", "Khadija", "Safia", "Nadia", "Rania", "Lina", "Mina"]


def random_name_generator(gender: str | None = None) -> str:
    """Random first name. gender: 'boy' | 'girl' | None (either)."""
    g = (gender or "").strip().lower()
    if g in ("boy", "male", "m"):
        return random.choice(_BOY_NAMES)
    if g in ("girl", "female", "f"):
        return random.choice(_GIRL_NAMES)
    return random.choice(_BOY_NAMES + _GIRL_NAMES)


# Aliases used by handlers (same functions, handler-friendly names).
generate_password = password_generator
random_name = random_name_generator
remove_duplicate_words = remove_duplicates
split_text_lines = split_lines
join_text_lines = join_lines
