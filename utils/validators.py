"""Input / file validation: sizes, extensions, safe paths.

Never execute a file uploaded by a user. These checks only decide
whether a file may be *processed* (read by Pillow / PyMuPDF / ffmpeg
as data), never run.
"""
from pathlib import Path

ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff"}
ALLOWED_VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".3gp"}
ALLOWED_AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"}
ALLOWED_PDF_EXT = {".pdf"}
ALLOWED_TEXT_EXT = {".txt", ".csv", ".json", ".xml", ".md"}
ALLOWED_ARCHIVE_EXT = {".zip"}

# Extensions that must never be accepted for processing.
BLOCKED_EXT = {
    ".exe", ".bat", ".sh", ".py", ".js", ".apk", ".com", ".scr",
    ".ps1", ".vbs", ".jar", ".msi", ".dll", ".so",
}


def _ext(path: str | Path) -> str:
    return Path(str(path)).suffix.lower()


def is_allowed_ext(path: str | Path, allowed: set[str]) -> bool:
    ext = _ext(path)
    return ext in allowed and ext not in BLOCKED_EXT


def allowed_image_ext(path: str | Path) -> bool:
    return is_allowed_ext(path, ALLOWED_IMAGE_EXT)


def allowed_video_ext(path: str | Path) -> bool:
    return is_allowed_ext(path, ALLOWED_VIDEO_EXT)


def allowed_audio_ext(path: str | Path) -> bool:
    return is_allowed_ext(path, ALLOWED_AUDIO_EXT)


def allowed_pdf(path: str | Path) -> bool:
    return is_allowed_ext(path, ALLOWED_PDF_EXT)


def validate_file_size(path: str | Path, max_bytes: int) -> bool:
    """True if the file exists and is within max_bytes."""
    try:
        return Path(path).is_file() and Path(path).stat().st_size <= max_bytes
    except OSError:
        return False


def is_safe_path(base: str | Path, path: str | Path) -> bool:
    """True if `path` resolves inside `base` (blocks ../ traversal)."""
    try:
        base_resolved = Path(base).resolve()
        target = (base_resolved / str(path)).resolve() \
            if not Path(path).is_absolute() else Path(path).resolve()
        return target == base_resolved or base_resolved in target.parents
    except (OSError, RuntimeError):
        return False


def is_safe_filename(name: str) -> bool:
    return bool(name) and "/" not in name and "\\" not in name and ".." not in name


__all__ = [
    "ALLOWED_IMAGE_EXT", "ALLOWED_VIDEO_EXT", "ALLOWED_AUDIO_EXT",
    "ALLOWED_PDF_EXT", "ALLOWED_TEXT_EXT", "ALLOWED_ARCHIVE_EXT",
    "BLOCKED_EXT", "is_allowed_ext", "allowed_image_ext",
    "allowed_video_ext", "allowed_audio_ext", "allowed_pdf",
    "validate_file_size", "is_safe_path", "is_safe_filename",
]
