from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

import fitz  # pymupdf
import pytesseract
from PIL import Image
import trafilatura


@dataclass(frozen=True)
class ParsedDoc:
    title: str | None
    text: str
    page_texts: list[tuple[int, str]]  # (page_number, text) for PDFs; empty for HTML


def parse_html(url: str, html: bytes) -> ParsedDoc:
    downloaded = trafilatura.extract(html, include_comments=False, include_tables=True, url=url)
    if not downloaded:
        # fallback: keep something rather than failing hard
        downloaded = html.decode("utf-8", errors="ignore")
    title = None
    try:
        meta = trafilatura.metadata.extract_metadata(html, url=url)
        title = meta.title if meta else None
    except Exception:
        title = None
    return ParsedDoc(title=title, text=downloaded.strip(), page_texts=[])


def _pdf_page_text(doc: fitz.Document, page_index: int) -> str:
    page = doc.load_page(page_index)
    return (page.get_text("text") or "").strip()


def _ocr_page(doc: fitz.Document, page_index: int) -> str:
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=200)
    img = Image.open(BytesIO(pix.tobytes("png")))
    txt = pytesseract.image_to_string(img)
    return (txt or "").strip()


def parse_pdf(pdf_bytes: bytes, *, ocr_if_short: bool = True, min_chars_before_ocr: int = 200) -> ParsedDoc:
    d = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_texts: list[tuple[int, str]] = []
    combined_parts: list[str] = []

    for i in range(d.page_count):
        txt = _pdf_page_text(d, i)
        if ocr_if_short and len(txt) < min_chars_before_ocr:
            try:
                txt = _ocr_page(d, i)
            except Exception:
                # Keep empty/short text if OCR fails
                pass
        if txt:
            page_no = i + 1
            page_texts.append((page_no, txt))
            combined_parts.append(f"[Page {page_no}]\n{txt}")

    return ParsedDoc(title=None, text="\n\n".join(combined_parts).strip(), page_texts=page_texts)

