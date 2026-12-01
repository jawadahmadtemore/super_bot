"""Social media download — YouTube, TikTok, Instagram, Facebook.

Two free, open-source ways, tried in order:
1. Cobalt API (https://api.cobalt.tools) — no cookies, no login.
   YouTube now blocks plain yt-dlp from datacentre IPs with
   "Sign in to confirm you're not a bot", so Cobalt is tried first.
2. yt-dlp with the Android/iOS player clients, which often bypass
   that YouTube bot check without cookies.

Honest limits, shown to the user by the handler:
- many sites (especially Instagram/Facebook) block bot downloads or
  require a login, so a download can fail even for a valid link;
- Telegram bots can only send files up to 20 MB, so videos larger
  than 19 MB are refused here instead of failing mid-upload.
"""
from __future__ import annotations

import json
import mimetypes
import urllib.parse
from pathlib import Path

# Cobalt API instances, tried in order (official first).
COBALT_INSTANCES = (
    "https://api.cobalt.tools",
    "https://co.wuk.sh",
    "https://cobalt.stream.gdn",
)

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


def _cobalt_download_url(url: str) -> str:
    """Ask a Cobalt instance for a direct download link. Raises on failure."""
    import requests

    payload = {
        "url": url,
        "downloadMode": "auto",
        "videoQuality": "720",
        "filenameStyle": "basic",
    }
    last_error = "no Cobalt instance answered"
    for base in COBALT_INSTANCES:
        try:
            resp = requests.post(
                base.rstrip("/") + "/",
                json=payload,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                timeout=30,
            )
            if resp.status_code != 200:
                last_error = f"{base} returned HTTP {resp.status_code}"
                continue
            data = resp.json()
        except Exception as exc:
            last_error = f"{base}: {exc}"
            continue
        status = data.get("status")
        if status in ("stream", "redirect") and data.get("url"):
            return data["url"]
        if status == "picker" and data.get("picker"):
            first = data["picker"][0]
            if isinstance(first, dict) and first.get("url"):
                return first["url"]
        last_error = data.get("text") or data.get("error", {}).get("code") or f"status={status}"
    raise RuntimeError(f"Cobalt could not get a download link ({last_error}).")


def _download_http(url: str, out_dir: Path, limit: int) -> Path:
    """Download a direct file URL with a size cap. Returns the saved path."""
    import requests

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, stream=True, timeout=120,
                        headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    total = int(resp.headers.get("Content-Length") or 0)
    if total > limit:
        raise RuntimeError(
            f"This video is larger than {limit // (1024 * 1024)} MB, so Telegram "
            "cannot send it (bot limit is 20 MB). Try a shorter video."
        )
    ctype = resp.headers.get("Content-Type", "")
    ext = mimetypes.guess_extension(ctype.split(";")[0].strip()) or ".mp4"
    if ext in (".jpe", ".jpeg"):
        ext = ".jpg"
    # Keep the name from the URL when it looks like a file name.
    name = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
    if "." not in name or len(name) > 60:
        name = "video" + ext
    elif not name.lower().endswith(ext):
        name = name.rsplit(".", 1)[0] + ext
    path = out_dir / name
    size = 0
    with open(path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if not chunk:
                continue
            size += len(chunk)
            if size > limit:
                f.close()
                path.unlink(missing_ok=True)
                raise RuntimeError(
                    "This video is larger than 19 MB, so Telegram cannot "
                    "send it (bot limit is 20 MB). Try a shorter video."
                )
            f.write(chunk)
    if size == 0:
        path.unlink(missing_ok=True)
        raise RuntimeError("Download failed: the file was empty.")
    return path


def get_video_info(url: str) -> dict:
    """Return title / uploader / duration / views for a video URL."""
    url = (url or "").strip()
    if not _valid_url(url, ALL_DOMAINS):
        raise ValueError(
            "Please send a valid YouTube, TikTok, Instagram or Facebook video link."
        )
    YoutubeDL = _check_ytdlp()
    # Android/iOS player clients often bypass YouTube's bot check
    # that blocks the default web client from datacentre IPs.
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True,
            "extractor_args": {"youtube": {"player_client": ["android", "ios", "web"]}}}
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
    limit = max(1, int(max_mb)) * 1024 * 1024
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # 1) Cobalt first — no cookies, no login, handles YouTube's bot check.
    try:
        direct = _cobalt_download_url(url)
        path = _download_http(direct, out_dir, limit)
        return path, path.stem
    except Exception as cobalt_exc:
        cobalt_error = str(cobalt_exc)
    # 2) yt-dlp fallback, with Android/iOS player clients.
    YoutubeDL = _check_ytdlp()
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "format": f"best[filesize<{limit}][ext=mp4]/best[filesize<{limit}]/best",
        "outtmpl": str(out_dir / "%(title).50s_%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "extractor_args": {"youtube": {"player_client": ["android", "ios", "web"]}},
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        raise RuntimeError(
            "Download failed. YouTube/Cobalt blocked this video "
            f"(Cobalt: {cobalt_error[:200]}; yt-dlp: {exc}). "
            "The video may be private, age-restricted, or larger than 19 MB. "
            "Try another link."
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
