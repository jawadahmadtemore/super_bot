"""Audio tools — local processing with FFmpeg. No AI, no paid APIs.

FFmpeg is run with ``asyncio.create_subprocess_exec`` using argument lists
only — never ``shell=True``. Every call has a timeout, validates its input,
enforces the 20 MB limit, and removes partial output on failure.

Termux: ``pkg install ffmpeg``.
"""
from __future__ import annotations

import asyncio
import json
import math
import shutil
from pathlib import Path

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
SUPPORTED_EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus", ".wma"}
_TIMEOUT = 600


def _check_input(path: Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.stat().st_size == 0:
        raise ValueError(f"File is empty: {p.name}")
    if p.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported audio format: {p.suffix or '(none)'} "
                         f"(supported: {', '.join(sorted(SUPPORTED_EXTS))})")
    return p


def _prepare_output(output_path: Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _check_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed. On Termux run: pkg install ffmpeg")


async def _run_ffmpeg(args: list[str], output_path: Path | None = None) -> None:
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
        raise RuntimeError("Audio processing timed out (file may be too large for this phone).")
    if proc.returncode != 0:
        if output_path and output_path.exists():
            output_path.unlink(missing_ok=True)
        detail = (stderr or b"").decode(errors="replace").strip()[-500:]
        raise RuntimeError(f"ffmpeg failed: {detail or 'unknown error'}")


def _validate_time(value: float, name: str) -> float:
    v = float(value)
    if v < 0 or math.isnan(v) or math.isinf(v):
        raise ValueError(f"{name} must be a non-negative number of seconds.")
    return v


async def cut_audio(input_path: Path, output_path: Path,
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


async def merge_audio(paths: list[Path], output_path: Path) -> Path:
    """Concatenate 2+ audio files into one (re-encoded to the output format)."""
    if len(paths) < 2:
        raise ValueError("Need at least 2 audio files to merge.")
    checked = [_check_input(p) for p in paths]
    out = _prepare_output(output_path)
    inputs: list[str] = []
    for p in checked:
        inputs += ["-i", str(p)]
    # concat filter: [0:a][1:a]...concat=n=N:v=0:a=1
    filter_graph = "".join(f"[{i}:a]" for i in range(len(checked))) + \
        f"concat=n={len(checked)}:v=0:a=1[out]"
    await _run_ffmpeg([*inputs, "-filter_complex", filter_graph,
                       "-map", "[out]", str(out)], out)
    return out


async def convert_mp3_wav(input_path: Path, output_path: Path) -> Path:
    """Convert MP3 (or any supported audio) to WAV (PCM 16-bit)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".wav":
        out = out.with_suffix(".wav")
    await _run_ffmpeg(["-i", str(inp), "-acodec", "pcm_s16le", str(out)], out)
    return out


async def convert_wav_mp3(input_path: Path, output_path: Path, bitrate: str = "192k") -> Path:
    """Convert WAV (or any supported audio) to MP3 at ``bitrate`` (e.g. '192k')."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".mp3":
        out = out.with_suffix(".mp3")
    await _run_ffmpeg(["-i", str(inp), "-acodec", "libmp3lame", "-b:a", bitrate,
                       str(out)], out)
    return out


async def compress_audio(input_path: Path, output_path: Path, bitrate: str = "64k") -> Path:
    """Re-encode audio at a lower bitrate (default 64k) to shrink the file."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if not isinstance(bitrate, str) or not bitrate.rstrip("k").isdigit():
        raise ValueError("bitrate must look like '64k', '128k' or '192k'.")
    await _run_ffmpeg(["-i", str(inp), "-b:a", bitrate, str(out)], out)
    return out


async def volume_change(input_path: Path, output_path: Path, factor: float = 1.5) -> Path:
    """Scale volume by ``factor`` (0.5 = half, 2.0 = double, range 0–5)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    f = float(factor)
    if not 0.0 <= f <= 5.0:
        raise ValueError("factor must be between 0 and 5.")
    await _run_ffmpeg(["-i", str(inp), "-af", f"volume={f}", str(out)], out)
    return out


async def normalize_audio(input_path: Path, output_path: Path) -> Path:
    """Normalize loudness to broadcast level with the loudnorm filter (2-pass)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    await _run_ffmpeg(["-i", str(inp), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                       str(out)], out)
    return out


async def add_fade(input_path: Path, output_path: Path,
                   fade_in: float = 2.0, fade_out: float = 2.0) -> Path:
    """Fade in over ``fade_in`` seconds and fade out over the last ``fade_out`` seconds."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    fade_in = _validate_time(fade_in, "fade_in")
    fade_out = _validate_time(fade_out, "fade_out")
    info = await audio_info(inp)
    duration = float(info.get("duration") or 0)
    if duration <= 0:
        raise ValueError("Could not determine audio duration.")
    if fade_in + fade_out >= duration:
        raise ValueError("fade_in + fade_out must be shorter than the audio duration.")
    af = (f"afade=t=in:st=0:d={fade_in},"
          f"afade=t=out:st={duration - fade_out:.2f}:d={fade_out}")
    await _run_ffmpeg(["-i", str(inp), "-af", af, str(out)], out)
    return out


async def remove_silence(input_path: Path, output_path: Path,
                         threshold: str = "-50dB") -> Path:
    """Remove silent parts (quieter than ``threshold``, e.g. '-50dB')."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    af = (f"silenceremove=start_periods=1:start_threshold={threshold}:"
          f"stop_periods=-1:stop_threshold={threshold}")
    await _run_ffmpeg(["-i", str(inp), "-af", af, str(out)], out)
    return out


async def audio_info(input_path: Path) -> dict:
    """Return duration, codec, sample rate, channels, bitrate and file size."""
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
        audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
        fmt = data.get("format", {})
        return {
            "duration": round(float(fmt.get("duration") or 0), 2),
            "codec": audio.get("codec_name", "unknown"),
            "sample_rate": int(audio.get("sample_rate") or 0),
            "channels": int(audio.get("channels") or 0),
            "bit_rate": int(fmt.get("bit_rate") or audio.get("bit_rate") or 0),
            "size_bytes": size,
            "size_kb": round(size / 1024, 1),
        }
    raise RuntimeError("ffprobe is not installed. On Termux run: pkg install ffmpeg")


async def split_audio(input_path: Path, out_dir: Path, parts: int = 2,
                      duration: float | None = None) -> list[Path]:
    """Split audio into ``parts`` equal pieces, or into chunks of ``duration`` seconds.

    Pass either ``parts`` (2–16) or ``duration`` (> 0). Returns the piece paths.
    """
    inp = _check_input(input_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if duration is not None:
        duration = _validate_time(duration, "duration")
        if duration == 0:
            raise ValueError("duration must be greater than 0.")
        info = await audio_info(inp)
        total = float(info.get("duration") or 0)
        if total <= 0:
            raise ValueError("Could not determine audio duration.")
        parts = max(1, math.ceil(total / duration))
        if parts > 32:
            raise ValueError("That duration would create more than 32 pieces; use a larger duration.")
        chunk = duration
    else:
        if not 2 <= int(parts) <= 16:
            raise ValueError("parts must be between 2 and 16.")
        info = await audio_info(inp)
        total = float(info.get("duration") or 0)
        if total <= 0:
            raise ValueError("Could not determine audio duration.")
        parts = int(parts)
        chunk = total / parts
    outs: list[Path] = []
    for i in range(parts):
        dest = out_dir / f"part_{i + 1}{inp.suffix or '.mp3'}"
        await _run_ffmpeg(["-ss", f"{i * chunk:.2f}", "-i", str(inp),
                           "-t", f"{chunk:.2f}", "-c", "copy", str(dest)], dest)
        outs.append(dest)
    return outs


# Real voices (Microsoft Edge TTS — free, no API key, no account).
# These are actual native voices, not a fallback accent:
# Pashto: ps-AF-LatifaNeural, Dari: fa-IR-DilaraNeural, English: en-US-AriaNeural.
_TTS_VOICES = {
    "ps": "ps-AF-LatifaNeural",
    "fa": "fa-IR-DilaraNeural",
    "en": "en-US-AriaNeural",
}


def text_to_speech(text: str, lang_code: str, out_path: Path) -> tuple[Path, str, bool]:
    """Read ``text`` aloud with a real native voice (Edge TTS, free).

    Returns (mp3_path, voice_lang_used, fell_back_to_english).
    Tries Edge TTS first (real Pashto/Dari/English voices), then gTTS
    as a fallback. Both are imported lazily, so the bot starts fine
    without either installed.
    """
    clean = (text or "").strip()
    if not clean:
        raise ValueError("No text to read aloud.")
    if len(clean) > 2000:
        raise ValueError("Text is too long for text-to-speech (max 2000 characters).")
    out = _prepare_output(Path(out_path))
    if out.suffix.lower() != ".mp3":
        out = out.with_suffix(".mp3")
    requested = (lang_code or "en").lower()
    # 1) Edge TTS — real native voice for the requested language.
    try:
        import edge_tts  # type: ignore[import-untyped]

        voice = _TTS_VOICES.get(requested, _TTS_VOICES["en"])

        async def _speak():
            await edge_tts.Communicate(clean, voice).save(str(out))

        asyncio.run(_speak())
        if out.is_file() and out.stat().st_size > 0:
            return out, requested, False
    except ImportError:
        pass
    except Exception:
        if out.exists():
            out.unlink(missing_ok=True)
    # 2) gTTS fallback (English voice if the requested one fails).
    try:
        from gtts import gTTS  # type: ignore[import-untyped]
    except ImportError:
        raise RuntimeError(
            "Text-to-speech needs the edge-tts or gtts package. "
            "Install it with: pip install edge-tts gtts"
        )
    for attempt, code in enumerate(dict.fromkeys([requested, "en"])):
        try:
            gTTS(text=clean, lang=code, slow=False).save(str(out))
            if out.is_file() and out.stat().st_size > 0:
                return out, code, attempt > 0
        except Exception:
            if out.exists():
                out.unlink(missing_ok=True)
            continue
    raise RuntimeError(
        "Text-to-speech failed. Check the internet connection and try a shorter text."
    )


__all__ = [
    "MAX_FILE_SIZE", "cut_audio", "merge_audio", "convert_mp3_wav",
    "convert_wav_mp3", "compress_audio", "volume_change", "normalize_audio",
    "add_fade", "remove_silence", "audio_info", "split_audio",
    "text_to_speech",
]


# Aliases used by handlers.
change_volume = volume_change


async def convert_audio(input_path: Path, output_path: Path, fmt: str = "mp3") -> Path:
    if str(fmt).lower() == "wav":
        return await convert_mp3_wav(input_path, output_path)
    return await convert_wav_mp3(input_path, output_path)
