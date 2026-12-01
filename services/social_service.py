"""Social media download — YouTube, TikTok, Instagram, Facebook.

Uses yt-dlp (free, open-source), imported lazily so the bot starts
fine without it. Honest limits, shown to the user by the handler:
- many sites (especially Instagram/Facebook) block bot downloads or
  require a login, so a download can fail even for a valid link;
- Telegram bots can only send files up to 20 MB, so videos larger
  than 19 MB are refused here instead of failing mid-upload.
"""
from __future__ import annotations

from pathlib import Path

MAX_VIDEO_MB = 19
MAX_VIDEO_BYTES = MAX_VIDEO_MB * 1024 * 1024

SITE_DOMAINS = {
    "youtube": ("youtube.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "instagram": ("instagram.com",),
    "facebook": ("facebook.com", "fb.watch"),
}
ALL_DOMAINS = tuple(d for ds in SITE_DOMAINS.values() for d in ds)


def _check_ytdlp():
    try:
        from yt_dlp import YoutubeDL  # type: ignore[import-untyped]
    except ImportError:
        raise RuntimeError(
            "Video download needs the yt-dlp package. "
            "Install it with: pip install yt-dlp"
        )
    return YoutubeDL


def _valid_url(url: str, domains: tuple[str, ...]) -> bool:
    u = (url or "").strip().lower()
    return u.startswith("http") and any(d in u for d in domains)


def get_video_info(url: str) -> dict:
    """Return title / uploader / duration / views for a video URL."""
    url = (url or "").strip()
    if not _valid_url(url, ALL_DOMAINS):
        raise ValueError(
            "Please send a valid YouTube, TikTok, Instagram or Facebook video link."
        )
    YoutubeDL = _check_ytdlp()
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True}
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise RuntimeError(
            f"Could not read that video. The site may block downloads "
            f"or the link may be private. ({exc})"
        )
    if not info:
        raise RuntimeError("Could not read that video.")
    return {
        "title": info.get("title") or "Unknown title",
        "uploader": info.get("uploader") or info.get("channel") or "?",
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "webpage_url": info.get("webpage_url") or url,
    }


def download_video(url: str, out_dir: Path, max_mb: int = MAX_VIDEO_MB) -> tuple[Path, str]:
    """Download a video (<= max_mb, default 19 MB). Returns (path, title)."""
    url = (url or "").strip()
    if not _valid_url(url, ALL_DOMAINS):
        raise ValueError(
            "Please send a valid YouTube, TikTok, Instagram or Facebook video link."
        )
    YoutubeDL = _check_ytdlp()
    limit = max(1, int(max_mb)) * 1024 * 1024
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "format": f"best[filesize<{limit}][ext=mp4]/best[filesize<{limit}]/best",
        "outtmpl": str(out_dir / "%(title).50s_%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        raise RuntimeError(
            "Download failed. The site may block bot downloads, the video "
            "may be private, or it may be larger than 19 MB. "
            f"({exc})"
        )
    if not info:
        raise RuntimeError("Download failed: no video was saved.")
    title = info.get("title") or "video"
    # Find the file yt-dlp just wrote (newest file in out_dir).
    files = sorted(out_dir.iterdir(), key=lambda p: p.stat().st_mtime,
                   reverse=True)
    if not files:
        raise RuntimeError("Download failed: no video file was created.")
    path = files[0]
    if path.stat().st_size > limit:
        path.unlink(missing_ok=True)
        raise RuntimeError(
            f"This video is larger than {max_mb} MB, so Telegram cannot "
            "send it (bot limit is 20 MB). Try a shorter video."
        )
    return path, title


__all__ = [
    "MAX_VIDEO_MB", "SITE_DOMAINS", "ALL_DOMAINS",
    "get_video_info", "download_video",
]
