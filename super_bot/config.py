"""Configuration for the Telegram Super Bot.

All secrets come from the .env file (see .env.example).
No token or admin id is hard-coded here.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()

try:
    ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0") or "0")
except ValueError:
    ADMIN_ID = 0

# Telegram bots can download files up to 20 MB via the Bot API.
MAX_FILE_SIZE: int = 20 * 1024 * 1024
# Individual tool limits (kept below the Telegram limit where sensible).
MAX_IMAGE_SIZE: int = 20 * 1024 * 1024
MAX_VIDEO_SIZE: int = 20 * 1024 * 1024
MAX_AUDIO_SIZE: int = 20 * 1024 * 1024
MAX_PDF_SIZE: int = 20 * 1024 * 1024

TEMP_DIR: Path = BASE_DIR / "temp"
DB_PATH: Path = BASE_DIR / "bot.db"
BACKUP_DIR: Path = BASE_DIR / "backups"
LOG_DIR: Path = BASE_DIR / "logs"

for _d in (TEMP_DIR, BACKUP_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Rate limiting: max requests per user per window (see utils/helpers.py).
RATE_LIMIT: int = 20
RATE_WINDOW_SECONDS: int = 60

# Network timeouts (seconds) — never hang forever on an external request.
REQUEST_TIMEOUT: int = 15

__all__ = [
    "BASE_DIR",
    "BOT_TOKEN",
    "ADMIN_ID",
    "MAX_FILE_SIZE",
    "MAX_IMAGE_SIZE",
    "MAX_VIDEO_SIZE",
    "MAX_AUDIO_SIZE",
    "MAX_PDF_SIZE",
    "TEMP_DIR",
    "DB_PATH",
    "BACKUP_DIR",
    "LOG_DIR",
    "RATE_LIMIT",
    "RATE_WINDOW_SECONDS",
    "REQUEST_TIMEOUT",
]
