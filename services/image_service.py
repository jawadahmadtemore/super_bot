"""Image tools — local processing with Pillow. No AI, no paid APIs.

All public functions are ``async`` and run the blocking Pillow work in a
thread (``asyncio.to_thread``) so the aiogram event loop is never blocked.
Every function validates its input, enforces the 20 MB Telegram/file limit,
creates the output directory, and raises ``ValueError`` on bad input.

Termux note: Pillow is installed with ``pip install Pillow``. OCR needs the
system package: ``pkg install tesseract`` (see :func:`ocr_image`).
"""
from __future__ import annotations

import asyncio
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB — Telegram bot file limit
SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff", ".tif"}

_FORMAT_MAP = {
    "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG",
    "webp": "WEBP", "gif": "GIF", "bmp": "BMP", "tiff": "TIFF",
}


def _check_input(path: Path, *, must_be_image: bool = True) -> Path:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.stat().st_size == 0:
        raise ValueError(f"File is empty: {p.name}")
    if must_be_image and p.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported image format: {p.suffix or '(none)'} "
                         f"(supported: {', '.join(sorted(SUPPORTED_EXTS))})")
    return p


def _prepare_output(output_path: Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _save(img: Image.Image, out: Path, fmt: str | None = None, quality: int = 85) -> Path:
    """Save an image, converting mode when the target format requires it."""
    fmt = (fmt or _FORMAT_MAP.get(out.suffix.lower().lstrip("."), "PNG")).upper()
    if fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    elif fmt == "PNG" and img.mode == "P":
        img = img.convert("RGBA")
    kwargs: dict = {}
    if fmt in ("JPEG", "WEBP"):
        kwargs["quality"] = max(1, min(95, int(quality)))
        kwargs["optimize"] = True
    img.save(out, format=fmt, **kwargs)
    return out


def _open(path: Path) -> Image.Image:
    img = Image.open(path)
    img.load()  # force decode now so a corrupt file fails here, not later
    return img


def _default_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # DejaVuSans ships with Pillow on most systems incl. Termux; fall back
    # to Pillow's built-in bitmap font if it is absent.
    for candidate in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                      "/data/data/com.termux/files/usr/share/fonts/DejaVuSans.ttf"):
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


# ---------------------------------------------------------------- sync core
def _compress_sync(inp: Path, out: Path, quality: int) -> Path:
    with _open(inp) as img:
        img = ImageOps.exif_transpose(img)
        _save(img, out, quality=quality)
    return out


def _resize_sync(inp: Path, out: Path, w: int, h: int) -> Path:
    if w <= 0 or h <= 0 or w > 10000 or h > 10000:
        raise ValueError("Width and height must be between 1 and 10000.")
    with _open(inp) as img:
        img = ImageOps.exif_transpose(img)
        _save(img.resize((w, h), Image.LANCZOS), out)
    return out


def _crop_sync(inp: Path, out: Path, box: tuple[int, int, int, int]) -> Path:
    left, top, right, bottom = (int(v) for v in box)
    if right <= left or bottom <= top or left < 0 or top < 0:
        raise ValueError("Invalid crop box: need left < right and top < bottom, both >= 0.")
    with _open(inp) as img:
        if right > img.width or bottom > img.height:
            raise ValueError(f"Crop box {box} is outside the image ({img.width}x{img.height}).")
        _save(img.crop((left, top, right, bottom)), out)
    return out


def _rotate_sync(inp: Path, out: Path, deg: float) -> Path:
    with _open(inp) as img:
        _save(img.rotate(float(deg), expand=True), out)
    return out


def _flip_sync(inp: Path, out: Path, mode: str) -> Path:
    modes = {"horizontal": Image.FLIP_LEFT_RIGHT, "vertical": Image.FLIP_TOP_BOTTOM,
             "left-right": Image.FLIP_LEFT_RIGHT, "top-bottom": Image.FLIP_TOP_BOTTOM}
    if mode.lower() not in modes:
        raise ValueError("Flip mode must be 'horizontal' or 'vertical'.")
    with _open(inp) as img:
        _save(img.transpose(modes[mode.lower()]), out)
    return out


def _bw_sync(inp: Path, out: Path) -> Path:
    with _open(inp) as img:
        _save(ImageOps.grayscale(img), out)
    return out


def _blur_sync(inp: Path, out: Path, radius: float = 5.0) -> Path:
    with _open(inp) as img:
        _save(img.filter(ImageFilter.GaussianBlur(radius=float(radius))), out)
    return out


def _sharpen_sync(inp: Path, out: Path) -> Path:
    with _open(inp) as img:
        _save(img.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3)), out)
    return out


def _convert_sync(inp: Path, out: Path, fmt: str) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt not in _FORMAT_MAP:
        raise ValueError(f"Unsupported target format: {fmt}")
    out = out.with_suffix("." + ("jpg" if fmt == "jpeg" else fmt))
    with _open(inp) as img:
        _save(img, out, fmt=_FORMAT_MAP[fmt])
    return out


def _merge_sync(paths: list[Path], out: Path, vertical: bool) -> Path:
    if len(paths) < 2:
        raise ValueError("Need at least 2 images to merge.")
    images = [_open(p) for p in paths]
    try:
        images = [ImageOps.exif_transpose(im).convert("RGB") for im in images]
        if vertical:
            w = max(im.width for im in images)
            h = sum(im.height for im in images)
            canvas = Image.new("RGB", (w, h), "white")
            y = 0
            for im in images:
                canvas.paste(im, (0, y)); y += im.height
        else:
            w = sum(im.width for im in images)
            h = max(im.height for im in images)
            canvas = Image.new("RGB", (w, h), "white")
            x = 0
            for im in images:
                canvas.paste(im, (x, 0)); x += im.width
        _save(canvas, out)
    finally:
        for im in images:
            im.close()
    return out


def _split_sync(inp: Path, out_dir: Path, parts: int) -> list[Path]:
    if parts < 2 or parts > 16:
        raise ValueError("parts must be between 2 and 16.")
    out_dir.mkdir(parents=True, exist_ok=True)
    with _open(inp) as img:
        w, h = img.size
        step = w // parts
        outs: list[Path] = []
        for i in range(parts):
            left = i * step
            right = w if i == parts - 1 else (i + 1) * step
            piece = img.crop((left, 0, right, h))
            dest = out_dir / f"part_{i + 1}{inp.suffix or '.png'}"
            _save(piece, dest)
            outs.append(dest)
    return outs


def _to_pdf_sync(paths: list[Path], out: Path) -> Path:
    if not paths:
        raise ValueError("Need at least 1 image to make a PDF.")
    images = []
    try:
        for p in paths:
            images.append(ImageOps.exif_transpose(_open(p)).convert("RGB"))
        images[0].save(out, "PDF", save_all=True, append_images=images[1:])
    finally:
        for im in images:
            im.close()
    return out


def _collage_sync(paths: list[Path], out: Path, cols: int) -> Path:
    if len(paths) < 2:
        raise ValueError("Need at least 2 images for a collage.")
    if cols < 1 or cols > 4:
        raise ValueError("cols must be between 1 and 4.")
    images = [_open(p) for p in paths]
    try:
        cell = 400
        rows = math.ceil(len(images) / cols)
        canvas = Image.new("RGB", (cols * cell, rows * cell), "white")
        for idx, im in enumerate(images):
            thumb = ImageOps.exif_transpose(im).convert("RGB")
            thumb.thumbnail((cell, cell), Image.LANCZOS)
            x = (idx % cols) * cell + (cell - thumb.width) // 2
            y = (idx // cols) * cell + (cell - thumb.height) // 2
            canvas.paste(thumb, (x, y))
        _save(canvas, out)
    finally:
        for im in images:
            im.close()
    return out


def _adjust_sync(inp: Path, out: Path, brightness: float, contrast: float,
                 saturation: float) -> Path:
    for name, v in (("brightness", brightness), ("contrast", contrast), ("saturation", saturation)):
        if not 0.1 <= float(v) <= 3.0:
            raise ValueError(f"{name} must be between 0.1 and 3.0.")
    with _open(inp) as img:
        img = ImageEnhance.Brightness(img).enhance(float(brightness))
        img = ImageEnhance.Contrast(img).enhance(float(contrast))
        img = ImageEnhance.Color(img).enhance(float(saturation))
        _save(img, out)
    return out


def _draw_text(img: Image.Image, text: str, *, watermark: bool = False) -> Image.Image:
    if not text or not text.strip():
        raise ValueError("Text must not be empty.")
    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    size = max(16, img.width // 25) if watermark else max(20, img.width // 20)
    font = _default_font(size)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if watermark:
        x, y = img.width - tw - 15, img.height - th - 15
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 128))
    else:
        x, y = (img.width - tw) // 2, img.height - th - 20
        draw.rectangle([x - 8, y - 6, x + tw + 8, y + th + 6], fill=(0, 0, 0, 140))
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(img, overlay)


def _change_bg_sync(inp: Path, out: Path, color: str) -> Path:
    """Replace near-white (or transparent) pixels with a solid colour.

    Works well for logos / product shots on a white background. It is a
    simple threshold replacement, not AI background removal.
    """
    try:
        r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        raise ValueError("Colour must be a hex value like #FF0000.")
    with _open(inp) as img:
        img = img.convert("RGBA")
        data = img.getdata()
        new_data = []
        for px in data:
            if px[3] < 10 or (px[0] > 235 and px[1] > 235 and px[2] > 235):
                new_data.append((r, g, b, 255))
            else:
                new_data.append(px)
        img.putdata(new_data)
        _save(img.convert("RGB"), out)
    return out


def _info_sync(inp: Path) -> dict:
    with _open(inp) as img:
        return {
            "format": img.format or Path(inp).suffix.lstrip(".").upper(),
            "mode": img.mode,
            "width": img.width,
            "height": img.height,
            "size_bytes": Path(inp).stat().st_size,
            "size_kb": round(Path(inp).stat().st_size / 1024, 1),
        }


def _ocr_sync(inp: Path) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(
            "OCR needs pytesseract and the tesseract binary. On Termux run:\n"
            "pkg install tesseract\npip install pytesseract\n"
            "Then try again.") from exc
    with _open(inp) as img:
        text = pytesseract.image_to_string(ImageOps.grayscale(img))
    text = text.strip()
    if not text:
        return "No text found in this image."
    return text


# ---------------------------------------------------------------- async API
async def compress_image(input_path: Path, output_path: Path, quality: int = 70) -> Path:
    """Compress an image by re-encoding it at the given JPEG/WEBP quality (1-95)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if not 1 <= int(quality) <= 95:
        raise ValueError("quality must be between 1 and 95.")
    return await asyncio.to_thread(_compress_sync, inp, out, int(quality))


async def resize_image(input_path: Path, output_path: Path, w: int, h: int) -> Path:
    inp = _check_input(input_path)
    return await asyncio.to_thread(_resize_sync, inp, _prepare_output(output_path), int(w), int(h))


async def crop_image(input_path: Path, output_path: Path,
                     box: tuple[int, int, int, int]) -> Path:
    """Crop to ``box`` = (left, top, right, bottom) in pixels."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_crop_sync, inp, _prepare_output(output_path), box)


async def rotate_image(input_path: Path, output_path: Path, deg: float) -> Path:
    inp = _check_input(input_path)
    return await asyncio.to_thread(_rotate_sync, inp, _prepare_output(output_path), float(deg))


async def flip_image(input_path: Path, output_path: Path, mode: str = "horizontal") -> Path:
    inp = _check_input(input_path)
    return await asyncio.to_thread(_flip_sync, inp, _prepare_output(output_path), mode)


async def to_bw(input_path: Path, output_path: Path) -> Path:
    """Convert an image to black and white (grayscale)."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_bw_sync, inp, _prepare_output(output_path))


async def blur_image(input_path: Path, output_path: Path, radius: float = 5.0) -> Path:
    inp = _check_input(input_path)
    return await asyncio.to_thread(_blur_sync, inp, _prepare_output(output_path), float(radius))


async def sharpen_image(input_path: Path, output_path: Path) -> Path:
    inp = _check_input(input_path)
    return await asyncio.to_thread(_sharpen_sync, inp, _prepare_output(output_path))


async def convert_image(input_path: Path, output_path: Path, fmt: str) -> Path:
    """Convert between JPG / PNG / WEBP / GIF / BMP / TIFF. ``fmt`` e.g. 'jpg'."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_convert_sync, inp, _prepare_output(output_path), fmt)


async def merge_images(paths: list[Path], output_path: Path, vertical: bool = False) -> Path:
    """Join 2+ images side by side (default) or stacked vertically."""
    checked = [_check_input(p) for p in paths]
    return await asyncio.to_thread(_merge_sync, checked, _prepare_output(output_path), vertical)


async def split_image(input_path: Path, out_dir: Path, parts: int = 2) -> list[Path]:
    """Split an image into ``parts`` vertical slices. Returns the piece paths."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_split_sync, inp, Path(out_dir), int(parts))


async def image_to_pdf(paths: list[Path], output_path: Path) -> Path:
    """Combine one or more images into a single PDF file."""
    checked = [_check_input(p) for p in paths]
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".pdf":
        out = out.with_suffix(".pdf")
    return await asyncio.to_thread(_to_pdf_sync, checked, out)


async def collage(paths: list[Path], output_path: Path, cols: int = 2) -> Path:
    """Build a grid collage from 2+ images (400 px cells)."""
    checked = [_check_input(p) for p in paths]
    return await asyncio.to_thread(_collage_sync, checked, _prepare_output(output_path), int(cols))


async def adjust_image(input_path: Path, output_path: Path, brightness: float = 1.0,
                       contrast: float = 1.0, saturation: float = 1.0) -> Path:
    """Adjust brightness / contrast / saturation; 1.0 = unchanged, range 0.1–3.0."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_adjust_sync, inp, _prepare_output(output_path),
                                   float(brightness), float(contrast), float(saturation))


async def add_text_to_image(input_path: Path, output_path: Path, text: str) -> Path:
    """Draw ``text`` as a caption bar at the bottom of the image."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)

    def _run() -> Path:
        with _open(inp) as img:
            _save(_draw_text(img, text), out)
        return out

    return await asyncio.to_thread(_run)


async def add_watermark(input_path: Path, output_path: Path, text: str) -> Path:
    """Draw semi-transparent ``text`` in the bottom-right corner."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)

    def _run() -> Path:
        with _open(inp) as img:
            _save(_draw_text(img, text, watermark=True), out)
        return out

    return await asyncio.to_thread(_run)


async def image_info(input_path: Path) -> dict:
    """Return format, mode, dimensions and file size of an image."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_info_sync, inp)


async def ocr_image(input_path: Path) -> str:
    """Extract text from an image with Tesseract (local, free).

    Raises RuntimeError with the Termux install command if tesseract /
    pytesseract is missing. Returns 'No text found...' if nothing is read.
    """
    inp = _check_input(input_path)
    return await asyncio.to_thread(_ocr_sync, inp)


async def change_background(input_path: Path, output_path: Path, color: str = "#FFFFFF") -> Path:
    """Replace near-white / transparent pixels with solid hex ``color`` (e.g. '#00FF00').

    Simple threshold replacement — best for logos on a white background.
    """
    inp = _check_input(input_path)
    return await asyncio.to_thread(_change_bg_sync, inp, _prepare_output(output_path), color)


__all__ = [
    "MAX_FILE_SIZE", "compress_image", "resize_image", "crop_image", "rotate_image",
    "flip_image", "to_bw", "blur_image", "sharpen_image", "convert_image",
    "merge_images", "split_image", "image_to_pdf", "collage", "adjust_image",
    "add_text_to_image", "add_watermark", "image_info", "ocr_image", "change_background",
]


# Aliases used by handlers.
convert_to_bw = to_bw
create_collage = collage


async def adjust_colors(input_path: Path, output_path: Path, brightness: float = 1.0,
                        contrast: float = 1.0, saturation: float = 1.0) -> Path:
    return await adjust_image(input_path, output_path, brightness, contrast, saturation)
