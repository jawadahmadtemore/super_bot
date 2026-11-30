"""Logging setup: console + rotating file log in logs/bot.log."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import LOG_DIR

_LOGGER: logging.Logger | None = None


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / "bot.log"

    logger = logging.getLogger("super_bot")
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logger.addHandler(console)

    try:
        file_handler = RotatingFileHandler(
            log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        logger.warning("Could not open log file %s; console only.", log_file)

    # Keep aiogram's own chatter at INFO, not DEBUG.
    logging.getLogger("aiogram").setLevel(logging.INFO)

    _LOGGER = logger
    return logger
