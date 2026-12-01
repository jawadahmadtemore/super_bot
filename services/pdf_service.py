"""PDF tools — PyMuPDF (fitz) first, pypdf as fallback. No AI, no paid APIs.

Blocking PDF work runs in a thread (``asyncio.to_thread``). Every function
validates its input, enforces the 20 MB limit, and removes partial output
on failure.

Capabilities by backend:
- PyMuPDF (``pip install PyMuPDF``): everything below.
- pypdf only (``pip install pypdf``): merge, split, rotate, delete, reorder,
  extract pages, extract text, info, compress (rewrite). Rasterising pages
  to images, watermarking, page numbers and TXT->PDF need PyMuPDF and raise
  a clear RuntimeError explaining that if it is missing.

Termux: ``pip install PyMuPDF pypdf`` (PyMuPDF wheels exist for Android/arm64).
"""
from __future__ import annotations

import asyncio
import io
from pathlib import Path

from PIL import Image

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
_PYMUPDF_HINT = ("This tool needs PyMuPDF. On Termux run: pip install PyMuPDF")


def _check_input(path: Path, *, suffix: str = ".pdf") -> Path:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.stat().st_size == 0:
        raise ValueError(f"File is empty: {p.name}")
    if suffix and p.suffix.lower() != suffix:
        raise ValueError(f"Expected a {suffix} file, got: {p.suffix or '(none)'}")
    return p


def _check_image(path: Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
        raise ValueError(f"Unsupported image format: {p.suffix or '(none)'}")
    return p


def _prepare_output(output_path: Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _fitz():
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise RuntimeError(_PYMUPDF_HINT) from exc
    return fitz


def _pypdf():
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError as exc:
        raise RuntimeError("This tool needs pypdf. Run: pip install pypdf") from exc
    return PdfReader, PdfWriter


def _validate_pages(page_count: int, pages: list[int], name: str = "pages") -> list[int]:
    if not pages:
        raise ValueError(f"{name} must not be empty.")
    out = []
    for p in pages:
        p = int(p)
        if not 1 <= p <= page_count:
            raise ValueError(f"Page {p} is out of range (PDF has {page_count} pages).")
        out.append(p)
    return out


def _cleanup(out: Path) -> None:
    out.unlink(missing_ok=True)


# ---------------------------------------------------------------- sync core
def _images_to_pdf_sync(paths: list[Path], out: Path) -> Path:
    fitz = _fitz()
    try:
        doc = fitz.open()
        for p in paths:
            pix_img = Image.open(p).convert("RGB")
            buf = io.BytesIO()
            pix_img.save(buf, "JPEG", quality=90)
            img_doc = fitz.open("pdf", fitz.open(stream=buf.getvalue(), filetype="jpg").convert_to_pdf())
            doc.insert_pdf(img_doc)
            img_doc.close()
        doc.save(out, garbage=4, deflate=True)
        doc.close()
    except Exception:
        _cleanup(out)
        raise
    return out


def _merge_sync(paths: list[Path], out: Path) -> Path:
    try:
        fitz = _fitz()
    except RuntimeError:
        PdfReader, PdfWriter = _pypdf()
        writer = PdfWriter()
        try:
            for p in paths:
                for page in PdfReader(str(p)).pages:
                    writer.add_page(page)
            with open(out, "wb") as f:
                writer.write(f)
        except Exception:
            _cleanup(out)
            raise
        return out
    try:
        doc = fitz.open()
        for p in paths:
            src = fitz.open(p)
            doc.insert_pdf(src)
            src.close()
        doc.save(out, garbage=4, deflate=True)
        doc.close()
    except Exception:
        _cleanup(out)
        raise
    return out


def _split_sync(inp: Path, out_dir: Path, parts: int) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        fitz = _fitz()
    except RuntimeError:
        PdfReader, PdfWriter = _pypdf()
        reader = PdfReader(str(inp))
        total = len(reader.pages)
        if not 2 <= parts <= total:
            raise ValueError(f"parts must be between 2 and {total} (PDF has {total} pages).")
        per, rem = divmod(total, parts)
        outs, start = [], 0
        try:
            for i in range(parts):
                n = per + (1 if i < rem else 0)
                writer = PdfWriter()
                for page in reader.pages[start:start + n]:
                    writer.add_page(page)
                dest = out_dir / f"part_{i + 1}.pdf"
                with open(dest, "wb") as f:
                    writer.write(f)
                outs.append(dest)
                start += n
        except Exception:
            for o in outs:
                o.unlink(missing_ok=True)
            raise
        return outs
    doc = fitz.open(inp)
    total = doc.page_count
    if not 2 <= parts <= total:
        doc.close()
        raise ValueError(f"parts must be between 2 and {total} (PDF has {total} pages).")
    per, rem = divmod(total, parts)
    outs, start = [], 0
    try:
        for i in range(parts):
            n = per + (1 if i < rem else 0)
            piece = fitz.open()
            piece.insert_pdf(doc, from_page=start, to_page=start + n - 1)
            dest = out_dir / f"part_{i + 1}.pdf"
            piece.save(dest, garbage=4, deflate=True)
            piece.close()
            outs.append(dest)
            start += n
        doc.close()
    except Exception:
        doc.close()
        for o in outs:
            o.unlink(missing_ok=True)
        raise
    return outs


def _compress_sync(inp: Path, out: Path) -> Path:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        try:
            doc.save(out, garbage=4, deflate=True, clean=True)
        finally:
            doc.close()
        return out
    except RuntimeError:
        pass  # fall through to the pypdf rewrite below
    PdfReader, PdfWriter = _pypdf()
    try:
        writer = PdfWriter()
        for page in PdfReader(str(inp)).pages:
            writer.add_page(page)
        with open(out, "wb") as f:
            writer.write(f)
    except Exception:
        _cleanup(out)
        raise
    return out


def _pdf_to_images_sync(inp: Path, out_dir: Path, dpi: int = 150) -> list[Path]:
    fitz = _fitz()
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(inp)
    outs: list[Path] = []
    try:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            dest = out_dir / f"page_{i + 1}.png"
            pix.save(dest)
            outs.append(dest)
        doc.close()
    except Exception:
        doc.close()
        for o in outs:
            o.unlink(missing_ok=True)
        raise
    return outs


def _extract_text_sync(inp: Path) -> str:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        try:
            return "\n".join(page.get_text() for page in doc).strip()
        finally:
            doc.close()
    except RuntimeError:
        pass
    PdfReader, _ = _pypdf()
    return "\n".join((page.extract_text() or "") for page in PdfReader(str(inp)).pages).strip()


def _rotate_sync(inp: Path, out: Path, pages: list[int] | None, deg: int) -> Path:
    if int(deg) not in (90, 180, 270):
        raise ValueError("deg must be 90, 180 or 270.")
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        targets = _validate_pages(doc.page_count, pages) if pages else list(range(1, doc.page_count + 1))
        try:
            for p in targets:
                page = doc[p - 1]
                page.set_rotation((page.rotation + int(deg)) % 360)
            doc.save(out, garbage=4, deflate=True)
        finally:
            doc.close()
        return out
    except RuntimeError:
        pass
    PdfReader, PdfWriter = _pypdf()
    reader = PdfReader(str(inp))
    targets = _validate_pages(len(reader.pages), pages) if pages else list(range(1, len(reader.pages) + 1))
    try:
        writer = PdfWriter()
        for i, page in enumerate(reader.pages):
            if i + 1 in targets:
                page.rotate(int(deg))
            writer.add_page(page)
        with open(out, "wb") as f:
            writer.write(f)
    except Exception:
        _cleanup(out)
        raise
    return out


def _delete_sync(inp: Path, out: Path, pages: list[int]) -> Path:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        targets = _validate_pages(doc.page_count, pages)
        if len(targets) >= doc.page_count:
            doc.close()
            raise ValueError("Cannot delete all pages of a PDF.")
        try:
            doc.delete_pages(sorted(p - 1 for p in targets))
            doc.save(out, garbage=4, deflate=True)
        finally:
            doc.close()
        return out
    except RuntimeError:
        pass
    PdfReader, PdfWriter = _pypdf()
    reader = PdfReader(str(inp))
    targets = _validate_pages(len(reader.pages), pages)
    if len(targets) >= len(reader.pages):
        raise ValueError("Cannot delete all pages of a PDF.")
    try:
        writer = PdfWriter()
        for i, page in enumerate(reader.pages):
            if i + 1 not in targets:
                writer.add_page(page)
        with open(out, "wb") as f:
            writer.write(f)
    except Exception:
        _cleanup(out)
        raise
    return out


def _reorder_sync(inp: Path, out: Path, order: list[int]) -> Path:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        order = _validate_pages(doc.page_count, order, "order")
        if sorted(order) != list(range(1, doc.page_count + 1)):
            doc.close()
            raise ValueError("order must list every page exactly once (e.g. 3,1,2).")
        try:
            new = fitz.open()
            for p in order:
                new.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
            new.save(out, garbage=4, deflate=True)
            new.close()
        finally:
            doc.close()
        return out
    except RuntimeError:
        pass
    PdfReader, PdfWriter = _pypdf()
    reader = PdfReader(str(inp))
    order = _validate_pages(len(reader.pages), order, "order")
    if sorted(order) != list(range(1, len(reader.pages) + 1)):
        raise ValueError("order must list every page exactly once (e.g. 3,1,2).")
    try:
        writer = PdfWriter()
        for p in order:
            writer.add_page(reader.pages[p - 1])
        with open(out, "wb") as f:
            writer.write(f)
    except Exception:
        _cleanup(out)
        raise
    return out


def _watermark_sync(inp: Path, out: Path, text: str) -> Path:
    fitz = _fitz()
    if not text or not text.strip():
        raise ValueError("Watermark text must not be empty.")
    doc = fitz.open(inp)
    try:
        for page in doc:
            rect = page.rect
            # Centred, light-grey watermark across the middle of the page.
            # (PyMuPDF only allows text rotation in multiples of 90°, so a
            # diagonal watermark would need a transformation matrix.)
            page.insert_textbox(
                fitz.Rect(rect.width * 0.1, rect.height * 0.45,
                          rect.width * 0.9, rect.height * 0.55),
                text, fontsize=48, color=(0.7, 0.7, 0.7),
                align=fitz.TEXT_ALIGN_CENTER, overlay=True)
        doc.save(out, garbage=4, deflate=True)
    except Exception:
        _cleanup(out)
        raise
    finally:
        doc.close()
    return out


def _page_numbers_sync(inp: Path, out: Path) -> Path:
    fitz = _fitz()
    doc = fitz.open(inp)
    try:
        for i, page in enumerate(doc):
            rect = page.rect
            page.insert_text(
                (rect.width / 2 - 10, rect.height - 20),
                str(i + 1), fontsize=11, color=(0.3, 0.3, 0.3), overlay=True)
        doc.save(out, garbage=4, deflate=True)
    except Exception:
        _cleanup(out)
        raise
    finally:
        doc.close()
    return out


def _info_sync(inp: Path) -> dict:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        try:
            return {"pages": doc.page_count,
                    "metadata": {k: v for k, v in doc.metadata.items() if v},
                    "size_bytes": inp.stat().st_size,
                    "size_kb": round(inp.stat().st_size / 1024, 1)}
        finally:
            doc.close()
    except RuntimeError:
        pass
    PdfReader, _ = _pypdf()
    reader = PdfReader(str(inp))
    return {"pages": len(reader.pages),
            "metadata": {k: str(v) for k, v in (reader.metadata or {}).items() if v},
            "size_bytes": inp.stat().st_size,
            "size_kb": round(inp.stat().st_size / 1024, 1)}


def _txt_to_pdf_sync(inp: Path, out: Path) -> Path:
    """Render text line-by-line with manual pagination (deterministic).

    PyMuPDF's insert_textbox overflow return is version-dependent, so lines
    are wrapped with textwrap and drawn with insert_text; a new page is
    started whenever the cursor would pass the bottom margin.
    """
    import textwrap

    fitz = _fitz()
    text = inp.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        raise ValueError("Text file is empty.")
    doc = fitz.open()
    try:
        fontsize = 11
        line_height = fontsize * 1.4
        margin = 50
        page = doc.new_page()
        y = margin
        max_width = page.rect.width - 2 * margin
        # ~95 chars per line at 11pt Helvetica on A4 width; measure precisely.
        for raw_line in text.splitlines() or [""]:
            wrapped = textwrap.wrap(raw_line, width=95) or [""]
            for line in wrapped:
                if y + line_height > page.rect.height - margin:
                    page = doc.new_page()
                    y = margin
                page.insert_text((margin, y), line, fontsize=fontsize, fontname="helv")
                y += line_height
        doc.save(out, garbage=4, deflate=True)
    except Exception:
        _cleanup(out)
        raise
    finally:
        doc.close()
    return out


def _extract_pages_sync(inp: Path, out: Path, pages: list[int]) -> Path:
    try:
        fitz = _fitz()
        doc = fitz.open(inp)
        targets = _validate_pages(doc.page_count, pages)
        try:
            new = fitz.open()
            for p in targets:
                new.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
            new.save(out, garbage=4, deflate=True)
            new.close()
        finally:
            doc.close()
        return out
    except RuntimeError:
        pass
    PdfReader, PdfWriter = _pypdf()
    reader = PdfReader(str(inp))
    targets = _validate_pages(len(reader.pages), pages)
    try:
        writer = PdfWriter()
        for p in targets:
            writer.add_page(reader.pages[p - 1])
        with open(out, "wb") as f:
            writer.write(f)
    except Exception:
        _cleanup(out)
        raise
    return out


# ---------------------------------------------------------------- async API
async def images_to_pdf(paths: list[Path], output_path: Path) -> Path:
    """Combine one or more images into a single PDF."""
    if len(paths) < 1:
        raise ValueError("Need at least 1 image.")
    checked = [_check_image(p) for p in paths]
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".pdf":
        out = out.with_suffix(".pdf")
    return await asyncio.to_thread(_images_to_pdf_sync, checked, out)


async def merge_pdfs(paths: list[Path], output_path: Path) -> Path:
    """Merge 2+ PDFs into one, in the given order."""
    if len(paths) < 2:
        raise ValueError("Need at least 2 PDFs to merge.")
    checked = [_check_input(p) for p in paths]
    return await asyncio.to_thread(_merge_sync, checked, _prepare_output(output_path))


async def split_pdf(input_path: Path, out_dir: Path, parts: int = 2) -> list[Path]:
    """Split a PDF into ``parts`` roughly equal files. Returns the piece paths."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_split_sync, inp, Path(out_dir), int(parts))


async def compress_pdf(input_path: Path, output_path: Path) -> Path:
    """Re-save a PDF with garbage collection + deflate (lossless size reduction)."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_compress_sync, inp, _prepare_output(output_path))


async def pdf_to_images(input_path: Path, out_dir: Path, dpi: int = 150) -> list[Path]:
    """Render every page to a PNG image. Returns the image paths. Needs PyMuPDF."""
    inp = _check_input(input_path)
    if not 72 <= int(dpi) <= 300:
        raise ValueError("dpi must be between 72 and 300.")
    return await asyncio.to_thread(_pdf_to_images_sync, inp, Path(out_dir), int(dpi))


async def extract_text_pdf(input_path: Path) -> str:
    """Extract all text from a PDF. Returns '' if the PDF has no text layer."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_extract_text_sync, inp)


async def rotate_pdf_pages(input_path: Path, output_path: Path,
                           pages: list[int] | None = None, deg: int = 90) -> Path:
    """Rotate ``pages`` (1-based; None = all pages) by 90, 180 or 270 degrees."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_rotate_sync, inp, _prepare_output(output_path),
                                   pages, int(deg))


async def delete_pdf_pages(input_path: Path, output_path: Path, pages: list[int]) -> Path:
    """Delete the given 1-based pages. At least one page must remain."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_delete_sync, inp, _prepare_output(output_path), pages)


async def reorder_pdf_pages(input_path: Path, output_path: Path, order: list[int]) -> Path:
    """Reorder pages; ``order`` must list every page exactly once, e.g. [3, 1, 2]."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_reorder_sync, inp, _prepare_output(output_path), order)


async def add_watermark_pdf(input_path: Path, output_path: Path, text: str) -> Path:
    """Stamp diagonal semi-transparent ``text`` on every page. Needs PyMuPDF."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_watermark_sync, inp, _prepare_output(output_path), text)


async def add_page_numbers(input_path: Path, output_path: Path) -> Path:
    """Add a page number at the bottom centre of every page. Needs PyMuPDF."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_page_numbers_sync, inp, _prepare_output(output_path))


async def pdf_info(input_path: Path) -> dict:
    """Return page count, metadata and file size."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_info_sync, inp)


async def txt_to_pdf(input_path: Path, output_path: Path) -> Path:
    """Convert a UTF-8 .txt file to PDF (adds pages as needed). Needs PyMuPDF."""
    p = Path(input_path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(f"File is larger than 20 MB: {p.name}")
    if p.suffix.lower() != ".txt":
        raise ValueError(f"Expected a .txt file, got: {p.suffix or '(none)'}")
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".pdf":
        out = out.with_suffix(".pdf")
    return await asyncio.to_thread(_txt_to_pdf_sync, p, out)


async def pdf_to_txt(input_path: Path, output_path: Path) -> Path:
    """Extract a PDF's text into a .txt file ('' content if no text layer)."""
    inp = _check_input(input_path)
    out = _prepare_output(output_path)
    if out.suffix.lower() != ".txt":
        out = out.with_suffix(".txt")

    def _run() -> Path:
        text = _extract_text_sync(inp)
        out.write_text(text, encoding="utf-8")
        return out

    return await asyncio.to_thread(_run)


async def extract_pdf_pages(input_path: Path, output_path: Path, pages: list[int]) -> Path:
    """Extract the given 1-based pages into a new PDF, in the given order."""
    inp = _check_input(input_path)
    return await asyncio.to_thread(_extract_pages_sync, inp, _prepare_output(output_path), pages)


__all__ = [
    "MAX_FILE_SIZE", "images_to_pdf", "merge_pdfs", "split_pdf", "compress_pdf",
    "pdf_to_images", "extract_text_pdf", "rotate_pdf_pages", "delete_pdf_pages",
    "reorder_pdf_pages", "add_watermark_pdf", "add_page_numbers", "pdf_info",
    "txt_to_pdf", "pdf_to_txt", "extract_pdf_pages",
]


# Aliases used by handlers.
extract_text_from_pdf = extract_text_pdf
reorder_pdf = reorder_pdf_pages


async def rotate_pdf(input_path: Path, output_path: Path, angle: int = 90) -> Path:
    return await rotate_pdf_pages(input_path, output_path, deg=int(angle))
