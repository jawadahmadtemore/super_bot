"""Small helpers: safe filenames, sizes, temp cleanup, rate limiting."""
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Optional

from config import TEMP_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")

_rate_lock = threading.Lock()
_rate_store: dict[int, list[float]] = {}


def safe_filename(name: str, default: str = "file") -> str:
    """Strip directories / traversal and unsafe chars from a filename."""
    base = Path(str(name)).name.strip()
    base = base.replace("..", "")
    base = _UNSAFE.sub("_", base).strip("._")
    if not base:
        base = default
    return base[:100]


def human_size(n: int) -> str:
    n = int(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} GB"


def ensure_temp() -> Path:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_DIR


def cleanup_temp(path: str | Path) -> None:
    """Delete a temp file/dir, but only if it lives inside TEMP_DIR."""
    try:
        p = Path(path)
        resolved = p.resolve()
        temp_root = TEMP_DIR.resolve()
        if resolved != temp_root and temp_root not in resolved.parents:
            return  # refuse to delete anything outside temp/
        if resolved.is_dir():
            shutil.rmtree(resolved, ignore_errors=True)
        elif resolved.exists():
            resolved.unlink(missing_ok=True)
    except OSError:
        pass


def cleanup_old_temp(max_age_seconds: int = 3600) -> int:
    """Delete temp files older than max_age_seconds. Returns count removed."""
    ensure_temp()
    now = time.time()
    removed = 0
    for item in TEMP_DIR.iterdir():
        try:
            if now - item.stat().st_mtime > max_age_seconds:
                cleanup_temp(item)
                removed += 1
        except OSError:
            continue
    return removed


def allow(user_id: int, limit: int = 20, window: int = 60) -> bool:
    """Simple per-user rate limit: at most `limit` calls per `window` seconds."""
    now = time.time()
    with _rate_lock:
        stamps = [t for t in _rate_store.get(user_id, []) if now - t < window]
        if len(stamps) >= limit:
            _rate_store[user_id] = stamps
            return False
        stamps.append(now)
        _rate_store[user_id] = stamps
        return True


def parse_int(text: str, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(str(text).strip())
    except (ValueError, TypeError):
        return default


def parse_float(text: str, default: Optional[float] = None) -> Optional[float]:
    try:
        return float(str(text).strip().replace(",", "."))
    except (ValueError, TypeError):
        return default


def parse_args(text: str) -> list[str]:
    """Split a message into whitespace-separated arguments (after the command)."""
    parts = str(text or "").strip().split()
    return parts[1:] if parts and parts[0].startswith("/") else parts


__all__ = [
    "safe_filename", "human_size", "ensure_temp", "cleanup_temp",
    "cleanup_old_temp", "allow", "parse_int", "parse_float", "parse_args",
]
