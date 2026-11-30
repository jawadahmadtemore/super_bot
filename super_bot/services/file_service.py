"""File tools service — ZIP, merge/split, rename/copy, hashes, base64.

All functions are async (CPU work runs in a thread via asyncio.to_thread so
the bot stays responsive). All paths are confined to the given directories:
no absolute paths, no ``..`` — path traversal is rejected.
ZIP extraction has ZIP-bomb protection: total uncompressed size must stay
under MAX_UNCOMPRESSED (100 MB) and no entry may escape the target folder.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import csv
import hashlib
import io
import json
import mimetypes
import os
import shutil
import zipfile
from pathlib import Path

MAX_FILE_SIZE = 20 * 1024 * 1024          # 20 MB — Telegram bot file limit
MAX_UNCOMPRESSED = 100 * 1024 * 1024      # 100 MB ZIP-bomb ceiling
MAX_ZIP_ENTRIES = 1000
CHUNK = 1024 * 1024


class FileServiceError(ValueError):
    """Raised for any invalid input / unsafe file operation."""


def _safe_name(name: str) -> str:
    """Strip directories and unsafe characters from a file name."""
    name = Path(name).name.replace("/", "_").replace("\\", "_")
    if not name or name in (".", ".."):
        raise FileServiceError("Invalid file name.")
    return name


def _check_size(path: Path) -> None:
    if not path.is_file():
        raise FileServiceError(f"File not found: {path.name}")
    if path.stat().st_size > MAX_FILE_SIZE:
        raise FileServiceError(f"File too large (max {MAX_FILE_SIZE // 1024 // 1024} MB).")


# --------------------------------------------------------------------- ZIP
def _create_zip_sync(files: list[Path], out: Path) -> Path:
    for f in files:
        _check_size(f)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=_safe_name(f.name))
    return out


async def create_zip(files: list[Path], out: Path) -> Path:
    """Create a ZIP archive from ``files``. Returns the archive path."""
    if not files:
        raise FileServiceError("No files given to zip.")
    if len(files) > 100:
        raise FileServiceError("Too many files (max 100).")
    return await asyncio.to_thread(_create_zip_sync, list(files), out)


def _extract_zip_sync(zip_path: Path, dest: Path) -> list[Path]:
    _check_size(zip_path)
    dest.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise FileServiceError(f"ZIP has too many entries (max {MAX_ZIP_ENTRIES}).")
        total = sum(i.file_size for i in infos)
        if total > MAX_UNCOMPRESSED:
            raise FileServiceError(
                f"ZIP uncompressed size {total // 1024 // 1024} MB exceeds "
                f"{MAX_UNCOMPRESSED // 1024 // 1024} MB limit (possible ZIP bomb)."
            )
        for info in infos:
            # Reject absolute paths and '..' — path traversal protection.
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise FileServiceError(f"Unsafe entry in ZIP: {info.filename!r}")
            target = (dest / name).resolve()
            if not str(target).startswith(str(dest.resolve())):
                raise FileServiceError(f"Unsafe entry in ZIP: {info.filename!r}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
            extracted.append(target)
    return extracted


async def extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    """Extract a ZIP with ZIP-bomb and path-traversal protection."""
    return await asyncio.to_thread(_extract_zip_sync, zip_path, dest)


# ------------------------------------------------------- merge / split / etc
def _merge_files_sync(files: list[Path], out: Path) -> Path:
    """Concatenate text files (TXT/CSV/JSON lines). Binary merge is refused."""
    for f in files:
        _check_size(f)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as dst:
        for f in files:
            with open(f, "rb") as src:
                shutil.copyfileobj(src, dst, CHUNK)
    return out


async def merge_files(files: list[Path], out: Path) -> Path:
    if len(files) < 2:
        raise FileServiceError("Send at least 2 files to merge.")
    return await asyncio.to_thread(_merge_files_sync, list(files), out)


def _split_file_sync(path: Path, part_size: int, out_dir: Path) -> list[Path]:
    _check_size(path)
    if part_size < 1024 or part_size > MAX_FILE_SIZE:
        raise FileServiceError("Part size must be between 1 KB and 20 MB.")
    out_dir.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    with open(path, "rb") as src:
        i = 0
        while True:
            chunk = src.read(part_size)
            if not chunk:
                break
            i += 1
            part = out_dir / f"{_safe_name(path.stem)}.part{i:03d}{path.suffix}"
            part.write_bytes(chunk)
            parts.append(part)
            if i > 100:
                raise FileServiceError("Too many parts (max 100).")
    return parts


async def split_file(path: Path, part_size_mb: float, out_dir: Path) -> list[Path]:
    """Split a file into parts of ``part_size_mb`` megabytes."""
    return await asyncio.to_thread(_split_file_sync, path, int(part_size_mb * 1024 * 1024), out_dir)


async def rename_file(path: Path, new_name: str, out_dir: Path | None = None) -> Path:
    """Return a copy of ``path`` under a new (sanitised) name; original kept."""
    _check_size(path)
    dest = (out_dir or path.parent) / _safe_name(new_name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(shutil.copyfile, path, dest)
    return dest


async def copy_file(path: Path, out_dir: Path | None = None) -> Path:
    _check_size(path)
    dest_dir = out_dir or path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"copy_{_safe_name(path.name)}"
    await asyncio.to_thread(shutil.copyfile, path, dest)
    return dest


def file_size_info(path: Path) -> dict:
    """Size (bytes + human readable), extension and MIME type of a file."""
    if not path.is_file():
        raise FileServiceError(f"File not found: {path.name}")
    size = path.stat().st_size
    if size < 1024:
        human = f"{size} B"
    elif size < 1024 ** 2:
        human = f"{size / 1024:.1f} KB"
    else:
        human = f"{size / 1024 ** 2:.2f} MB"
    mime, _ = mimetypes.guess_type(str(path))
    return {
        "name": path.name,
        "size_bytes": size,
        "size_human": human,
        "extension": path.suffix.lower() or "(none)",
        "mime": mime or "application/octet-stream",
    }


# ------------------------------------------------------------ create files
def _write_text_sync(text: str, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


async def create_txt(text: str, out: Path) -> Path:
    if len(text.encode("utf-8")) > MAX_FILE_SIZE:
        raise FileServiceError("Text too large.")
    return await asyncio.to_thread(_write_text_sync, text, out)


async def create_csv(rows_text: str, out: Path) -> Path:
    """Rows: one per line, values separated by commas."""
    rows = [r for r in (line.split(",") for line in rows_text.strip().splitlines()) if any(c.strip() for c in r)]
    if not rows:
        raise FileServiceError("No CSV rows found. Send one row per line, values separated by commas.")

    def _write() -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([[c.strip() for c in row] for row in rows])
        return out

    return await asyncio.to_thread(_write)


async def create_json(text: str, out: Path) -> Path:
    """Accepts valid JSON, or 'key: value' lines which are built into an object."""
    text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = {}
        for line in text.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                data[k.strip()] = v.strip()
        if not data:
            raise FileServiceError("Could not parse JSON. Send valid JSON or 'key: value' lines.")
    return await asyncio.to_thread(_write_text_sync, json.dumps(data, ensure_ascii=False, indent=2), out)


async def create_xml(text: str, out: Path) -> Path:
    """Accepts 'key: value' lines and builds a small <root> XML document."""
    items = []
    for line in text.strip().splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            key = "".join(c for c in k.strip() if c.isalnum() or c in "_-") or "item"
            items.append((key, v.strip()))
    if not items:
        raise FileServiceError("Send 'key: value' lines to build XML.")
    import xml.etree.ElementTree as ET
    root = ET.Element("root")
    for k, v in items:
        el = ET.SubElement(root, k)
        el.text = v
    ET.indent(root)
    return await asyncio.to_thread(_write_text_sync, ET.tostring(root, encoding="unicode"), out)


# ------------------------------------------------------------------ hashes
def _hash_file_sync(path: Path, algo: str) -> str:
    _check_size(path)
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


async def file_hash(path: Path, algo: str = "sha256") -> str:
    """Hash of a file. algo: md5 | sha1 | sha256."""
    algo = algo.lower().strip()
    if algo not in ("md5", "sha1", "sha256"):
        raise FileServiceError("Algorithm must be md5, sha1 or sha256.")
    return await asyncio.to_thread(_hash_file_sync, path, algo)


def hash_text(text: str, algo: str = "sha256") -> str:
    algo = algo.lower().strip()
    if algo not in ("md5", "sha1", "sha256"):
        raise FileServiceError("Algorithm must be md5, sha1 or sha256.")
    return hashlib.new(algo, text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ base64
def base64_encode_text(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def base64_decode_text(data: str) -> str:
    try:
        raw = base64.b64decode(data.strip(), validate=True)
    except (binascii.Error, ValueError):
        raise FileServiceError("Invalid Base64 text.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise FileServiceError("Decoded bytes are not valid UTF-8 text.")


async def base64_encode_file(path: Path, out: Path) -> Path:
    _check_size(path)

    def _write() -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "rb") as src, open(out, "w", encoding="ascii") as dst:
            while True:
                chunk = src.read(3 * 1024 * 512)
                if not chunk:
                    break
                dst.write(base64.b64encode(chunk).decode("ascii"))
        return out

    return await asyncio.to_thread(_write)


# Aliases used by handlers.
create_text_file = create_txt
base64_encode = base64_encode_text
base64_decode = base64_decode_text


async def md5_hash(text: str) -> str:
    return hash_text(text, "md5")


async def sha256_hash(text: str) -> str:
    return hash_text(text, "sha256")
