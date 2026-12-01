"""Video tools — local processing with FFmpeg / ffprobe. No AI, no paid APIs.

FFmpeg is run with ``asyncio.create_subprocess_exec`` using argument lists
only — never ``shell=True`` and never user input interpolated into a shell
string. Every call has a timeout, validates its input, enforces the 20 MB
limit, and removes partial output on failure.

Termux: ``pkg install ffmpeg`` (provides both ``ffmpeg`` and ``ffprobe``).
"""
from __future__ import annotations

import asyncio
import json
import math
import re
import shutil
import tempfile
from pathlib import Path

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
SUPPORTED_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".3gp"}
_TIMEOUT = 600  # seconds — generous for slow phones; handlers add their own cap


def _check_input(path: Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.stat().st_size == 0:
        raise ValueError(f"File is empty: {p.name}")
    if p.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported video format: {p.suffix or '(none)'} "
                         f"(supported: {', '.join(sorted(SUPPORTED_EXTS))})")
    return p


def _prepare_output(output_path: Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _check_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed. On Termux run: pkg install ffmpeg")


async def _run_ffmpeg(args: list[str], output_path: Path | None = None) -> str:
    """Run ffmpeg with list args; on failure delete partial output and raise."""
    _check_ffmpeg()
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        if output_path and output_path.exists():
            output_path.unlink(missing_ok=True)
        raise RuntimeError("Video processing timed out (file may be too large for this phone).")
    if proc.returncode != 0:
        if output_path and output_path.exists():
            output_path.unlink(missing_ok=True)
        detail = (stderr or b"").decode(errors="replace").strip()[-500:]
        raise RuntimeError(f"ffmpeg failed: {detail or 'unknown error'}")
    return (stderr or b"").decode(errors="replace")


def _validate_time(value: float, name: str) -> float:
    v = float(value)
    if v < 0 or math.isnan(v) or math.isinf(v):
        raise ValueError(f"{name} must be a non-negative number of seconds.")
    return v


def _escape_drawtext(text: str) -> str:
    """Escape text for ffmpeg drawtext (no shell involved; this is filter syntax)."""
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "\\%")


async def compress_video(input_path: Path, output_path: Path, crf: int = 28) -> Path:
    """Re-encode with libx264 at ``crf`` (18=high quality … 32=small file)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if not 18 <= int(crf) <= 32:
        raise ValueError("crf must be between 18 and 32.")
    await _run_ffmpeg(["-i", str(inp), "-vcodec", "libx264", "-crf", str(int(crf)),
                       "-preset", "veryfast", "-acodec", "aac", str(out)], out)
    return out


async def cut_video(input_path: Path, output_path: Path,
                    start: float = 0.0, duration: float = 10.0) -> Path:
    """Cut a clip starting at ``start`` seconds, lasting ``duration`` seconds."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    start = _validate_time(start, "start")
    duration = _validate_time(duration, "duration")
    if duration == 0:
        raise ValueError("duration must be greater than 0.")
    await _run_ffmpeg(["-ss", str(start), "-i", str(inp), "-t", str(duration),
                       "-c", "copy", str(out)], out)
    return out


async def merge_videos(paths: list[Path], output_path: Path) -> Path:
    """Concatenate 2+ videos (same codec/container works best) via concat demuxer."""
    if len(paths) < 2:
        raise ValueError("Need at least 2 videos to merge.")
    checked = [_check_input(p) for p in paths]
    out = _prepare_output(output_path)
    # Concat list file: paths are written by us from validated Path objects;
    # single-quote escaping keeps a quote in a filename harmless.
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     dir=out.parent) as tmp:
        list_file = Path(tmp.name)
        for p in checked:
            safe = str(p).replace("'", "'\\''")
            tmp.write(f"file '{safe}'\n")
    try:
        await _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(list_file),
                           "-c", "copy", str(out)], out)
    finally:
        list_file.unlink(missing_ok=True)
    return out


async def convert_video_mp4(input_path: Path, output_path: Path) -> Path:
    """Convert any supported video to MP4 (H.264 + AAC)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".mp4":
        out = out.with_suffix(".mp4")
    await _run_ffmpeg(["-i", str(inp), "-vcodec", "libx264", "-preset", "veryfast",
                       "-acodec", "aac", str(out)], out)
    return out


async def video_to_gif(input_path: Path, output_path: Path,
                       start: float = 0.0, duration: float = 3.0, width: int = 320) -> Path:
    """Convert the first ``duration`` seconds (from ``start``) to a GIF."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".gif":
        out = out.with_suffix(".gif")
    if not 10 <= int(width) <= 640:
        raise ValueError("width must be between 10 and 640.")
    start = _validate_time(start, "start")
    duration = _validate_time(duration, "duration")
    if duration == 0:
        raise ValueError("duration must be greater than 0.")
    vf = f"fps=10,scale={int(width)}:-1:flags=lanczos"
    await _run_ffmpeg(["-ss", str(start), "-i", str(inp), "-t", str(duration),
                       "-vf", vf, str(out)], out)
    return out


async def extract_mp3(input_path: Path, output_path: Path) -> Path:
    """Extract the audio track as MP3 (no re-encode if already MP3, else encode)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".mp3":
        out = out.with_suffix(".mp3")
    await _run_ffmpeg(["-i", str(inp), "-vn", "-acodec", "libmp3lame",
                       "-q:a", "4", str(out)], out)
    return out


async def extract_screenshots(input_path: Path, out_dir: Path, count: int = 3) -> list[Path]:
    """Grab ``count`` evenly spaced frames as JPGs. Returns the frame paths."""
    inp = _check_input(input_path)
    if not 1 <= int(count) <= 10:
        raise ValueError("count must be between 1 and 10.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = await video_info(inp)
    duration = float(info.get("duration") or 0)
    if duration <= 0:
        raise ValueError("Could not determine video duration.")
    outs: list[Path] = []
    for i in range(int(count)):
        ts = duration * (i + 1) / (int(count) + 1)
        dest = out_dir / f"frame_{i + 1}.jpg"
        await _run_ffmpeg(["-ss", f"{ts:.2f}", "-i", str(inp), "-frames:v", "1",
                           "-q:v", "3", str(dest)], dest)
        outs.append(dest)
    return outs


async def rotate_video(input_path: Path, output_path: Path, deg: int = 90) -> Path:
    """Rotate by 90, 180 or 270 degrees clockwise."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    transpose = {90: "transpose=1", 180: "transpose=1,transpose=1",
                 270: "transpose=2"}
    if int(deg) not in transpose:
        raise ValueError("deg must be 90, 180 or 270.")
    await _run_ffmpeg(["-i", str(inp), "-vf", transpose[int(deg)],
                       "-c:a", "copy", str(out)], out)
    return out


async def change_volume(input_path: Path, output_path: Path, factor: float = 1.5) -> Path:
    """Scale audio volume by ``factor`` (0.5 = half, 2.0 = double)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    f = float(factor)
    if not 0.0 <= f <= 5.0:
        raise ValueError("factor must be between 0 and 5.")
    await _run_ffmpeg(["-i", str(inp), "-af", f"volume={f}",
                       "-c:v", "copy", str(out)], out)
    return out


async def mute_video(input_path: Path, output_path: Path) -> Path:
    """Remove the audio track, keeping the video unchanged."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    await _run_ffmpeg(["-i", str(inp), "-an", "-c:v", "copy", str(out)], out)
    return out


async def change_resolution(input_path: Path, output_path: Path, w: int, h: int) -> Path:
    """Scale video to ``w``x``h`` (use -1 for one side to keep aspect ratio)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if (int(w) not in (-1,) and not 16 <= int(w) <= 3840) or \
       (int(h) not in (-1,) and not 16 <= int(h) <= 3840):
        raise ValueError("Width/height must be -1 (auto) or between 16 and 3840.")
    await _run_ffmpeg(["-i", str(inp), "-vf", f"scale={int(w)}:{int(h)}",
                       "-c:a", "copy", str(out)], out)
    return out


async def slow_motion(input_path: Path, output_path: Path, factor: float = 0.5) -> Path:
    """Slow down video+audio. ``factor`` 0.5 = half speed (range 0.25–1.0)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    f = float(factor)
    if not 0.25 <= f < 1.0:
        raise ValueError("factor must be between 0.25 and 0.99 for slow motion.")
    vf = f"setpts={1 / f}*PTS"
    af = f"atempo={f}"
    await _run_ffmpeg(["-i", str(inp), "-vf", vf, "-af", af, str(out)], out)
    return out


async def fast_motion(input_path: Path, output_path: Path, factor: float = 2.0) -> Path:
    """Speed up video+audio. ``factor`` 2.0 = double speed (range 1.0–4.0)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    f = float(factor)
    if not 1.0 < f <= 4.0:
        raise ValueError("factor must be between 1.01 and 4.0 for fast motion.")
    # atempo only accepts 0.5–2.0 per filter; chain it for factors above 2.
    tempos = []
    remaining = f
    while remaining > 2.0:
        tempos.append("atempo=2.0")
        remaining /= 2.0
    tempos.append(f"atempo={remaining:.3f}")
    await _run_ffmpeg(["-i", str(inp), "-vf", f"setpts={1 / f}*PTS",
                       "-af", ",".join(tempos), str(out)], out)
    return out


async def add_watermark_video(input_path: Path, output_path: Path, text: str) -> Path:
    """Burn semi-transparent ``text`` into the bottom-right corner."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if not text or not text.strip():
        raise ValueError("Watermark text must not be empty.")
    vf = (f"drawtext=text='{_escape_drawtext(text)}':fontsize=24:"
          "fontcolor=white@0.6:x=w-tw-10:y=h-th-10")
    await _run_ffmpeg(["-i", str(inp), "-vf", vf, "-c:a", "copy", str(out)], out)
    return out


async def add_text_video(input_path: Path, output_path: Path, text: str) -> Path:
    """Burn centred ``text`` near the top of the video."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if not text or not text.strip():
        raise ValueError("Text must not be empty.")
    vf = (f"drawtext=text='{_escape_drawtext(text)}':fontsize=32:"
          "fontcolor=white:box=1:boxcolor=black@0.5:boxborderw=8:"
          "x=(w-text_w)/2:y=20")
    await _run_ffmpeg(["-i", str(inp), "-vf", vf, "-c:a", "copy", str(out)], out)
    return out


async def video_info(input_path: Path) -> dict:
    """Return duration, resolution, codec, fps and file size (ffprobe JSON).

    Falls back to parsing ``ffmpeg -i`` output if ffprobe is unavailable.
    """
    inp = _check_input(input_path)
    size = inp.stat().st_size
    if shutil.which("ffprobe"):
        proc = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_format", "-show_streams", str(inp),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=60)
        try:
            data = json.loads(stdout.decode() or "{}")
        except json.JSONDecodeError:
            data = {}
        video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
        audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
        fmt = data.get("format", {})
        fps = 0.0
        try:
            num, den = video.get("avg_frame_rate", "0/0").split("/")
            fps = round(int(num) / int(den), 2) if int(den) else 0.0
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        return {
            "duration": round(float(fmt.get("duration") or 0), 2),
            "width": int(video.get("width") or 0),
            "height": int(video.get("height") or 0),
            "video_codec": video.get("codec_name", "unknown"),
            "audio_codec": audio.get("codec_name") or "none",
            "fps": fps,
            "size_bytes": size,
            "size_kb": round(size / 1024, 1),
        }
    # Fallback: parse `ffmpeg -i` (it prints info to stderr and exits non-zero).
    _check_ffmpeg()
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-i", str(inp),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
    text = (stderr or b"").decode(errors="replace")
    duration = 0.0
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    if m:
        duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    width = height = 0
    m = re.search(r"Video: [^,]+, [^,]+, (\d+)x(\d+)", text)
    if m:
        width, height = int(m[1]), int(m[2])
    return {"duration": round(duration, 2), "width": width, "height": height,
            "video_codec": "unknown", "audio_codec": "unknown", "fps": 0.0,
            "size_bytes": size, "size_kb": round(size / 1024, 1)}


__all__ = [
    "MAX_FILE_SIZE", "compress_video", "cut_video", "merge_videos",
    "convert_video_mp4", "video_to_gif", "extract_mp3", "extract_screenshots",
    "rotate_video", "change_volume", "mute_video", "change_resolution",
    "slow_motion", "fast_motion", "add_watermark_video", "add_text_video", "video_info",
]


# Aliases used by handlers.
extract_audio = extract_mp3
extract_frames = extract_screenshots


async def convert_video(input_path: Path, output_path: Path, fmt: str = "mp4") -> Path:
    return await convert_video_mp4(input_path, output_path)


async def change_speed(input_path: Path, output_path: Path, factor: float = 1.0) -> Path:
    f = float(factor)
    if f < 1:
        return await slow_motion(input_path, output_path, f)
    return await fast_motion(input_path, output_path, f)
