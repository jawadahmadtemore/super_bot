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

# Cobalt API instances, tried in order.
# NOTE (2026): every public Cobalt instance that passes YouTube now
# usually requires a Cloudflare Turnstile challenge, which a server
# cannot solve — server-to-server calls often return
# "error.api.auth.turnstile.missing". They are still tried (policies
# change), but Cobalt is NOT relied on alone any more. Community
# instances with Turnstile disabled are tried first.
COBALT_INSTANCES = (
    "https://cobaltapi.kittycat.boo",
    "https://api.cobalt.liubquanti.click",
    "https://cobaltapi.squair.xyz",
    "https://api.cobalt.rpkiinval.id",
    "https://api.cobalt.tools",
)

# yt-dlp YouTube player clients, tried in order (March 2026 combos).
# "tv,web_embedded" with player_skip=webpage is currently the most
# reliable; the others are fallbacks when YouTube gates one client.
YT_PLAYER_CLIENT_SETS = (
    (["tv", "web_embedded"], ["webpage"]),
    (["android_vr", "tv_downgraded", "web"], []),
    (["android", "ios", "web"], []),
    (["mweb", "tv"], []),
)

# Piped (free YouTube frontend API) instances, for YouTube only.
PIPED_INSTANCES = (
    "https://pipedapi.kavin.rocks",
    "https://pipedapi.adminforge.de",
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
        if status in ("stream", "redirect", "tunnel") and data.get("url"):
            return data["url"]
        if status == "picker" and data.get("picker"):
            first = data["picker"][0]
            if isinstance(first, dict) and first.get("url"):
                return first["url"]
        err = data.get("error", {}) if isinstance(data.get("error"), dict) else {}
        last_error = (
            err.get("code")
            or data.get("text")
            or f"status={status}"
        )
        # Turnstile-protected instance: no point retrying it further,
        # but keep trying the other instances.
        if "turnstile" in str(last_error).lower():
            last_error = f"{base}: Turnstile challenge required (server cannot solve it)"
    raise RuntimeError(f"Cobalt could not get a download link ({last_error}).")


def _piped_download_url(url: str) -> str:
    """YouTube only: ask a Piped instance for a direct video URL."""
    import requests

    video_id = None
    u = (url or "").strip()
    if "youtu.be/" in u:
        video_id = u.split("youtu.be/", 1)[1].split("?")[0].split("/")[0]
    elif "v=" in u:
        video_id = urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get("v", [None])[0]
    if not video_id:
        raise RuntimeError("Piped: could not find a YouTube video ID in the link.")
    last_error = "no Piped instance answered"
    for base in PIPED_INSTANCES:
        try:
            resp = requests.get(f"{base.rstrip('/')}/streams/{video_id}", timeout=30)
            if resp.status_code != 200:
                last_error = f"{base}: HTTP {resp.status_code}"
                continue
            data = resp.json()
        except Exception as exc:
            last_error = f"{base}: {exc}"
            continue
        streams = data.get("videoStreams") or []
        # Prefer a muxed mp4 <= 720p (small enough for Telegram).
        best = None
        for s in streams:
            if not isinstance(s, dict) or not s.get("url"):
                continue
            if s.get("format") not in (None, "MPEG_4", "MP4"):
                continue
            q = str(s.get("quality") or "")
            if q in ("720p", "480p", "360p"):
                best = s["url"]
                if q == "720p":
                    break
        if best:
            return best
        if streams:
            return streams[0]["url"]
        last_error = "Piped: no video streams in the reply"
    raise RuntimeError(f"Piped could not get a download link ({last_error}).")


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
    last_exc: Exception | None = None
    for clients, skip in YT_PLAYER_CLIENT_SETS:
        opts: dict = {"quiet": True, "no_warnings": True, "skip_download": True,
                      "noplaylist": True,
                      "extractor_args": {"youtube": {"player_client": clients}}}
        if skip:
            opts["extractor_args"]["youtube"]["player_skip"] = skip
        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            break
        except Exception as exc:
            last_exc = exc
            info = None
            continue
    if not info:
        raise RuntimeError(
            f"Could not read that video. The site may block downloads "
            f"or the link may be private. ({last_exc})"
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
    # 1) Cobalt first — no cookies, no login (often Turnstile-blocked
    #    for servers in 2026, so it is only the first try, not the only one).
    cobalt_error = ""
    try:
        direct = _cobalt_download_url(url)
        path = _download_http(direct, out_dir, limit)
        return path, path.stem
    except Exception as cobalt_exc:
        cobalt_error = str(cobalt_exc)
    # 2) Piped (YouTube only) — a free frontend API with direct links.
    piped_error = ""
    if "youtube.com" in url.lower() or "youtu.be" in url.lower():
        try:
            direct = _piped_download_url(url)
            path = _download_http(direct, out_dir, limit)
            return path, path.stem
        except Exception as exc:
            piped_error = str(exc)
    # 3) yt-dlp, trying several YouTube player-client combos in turn.
    YoutubeDL = _check_ytdlp()
    last_exc: Exception | None = None
    info = None
    for clients, skip in YT_PLAYER_CLIENT_SETS:
        opts: dict = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "format": f"best[filesize<{limit}][ext=mp4]/best[filesize<{limit}]/best",
            "outtmpl": str(out_dir / "%(title).50s_%(id)s.%(ext)s"),
            "merge_output_format": "mp4",
            "extractor_args": {"youtube": {"player_client": clients}},
        }
        if skip:
            opts["extractor_args"]["youtube"]["player_skip"] = skip
        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            break
        except Exception as exc:
            last_exc = exc
            info = None
            continue
    if not info:
        raise RuntimeError(
            "Download failed. YouTube blocked every free method from this "
            "server (Cobalt: "
            f"{cobalt_error[:150]}; Piped: {piped_error[:150]}; yt-dlp: {last_exc}). "
            "The video may be private, age-restricted, or larger than 19 MB. "
            "Try a shorter public video, or try again later — YouTube's "
            "bot block on datacentre IPs is often temporary."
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
