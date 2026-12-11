"""Read the text layer of a PDF.

OCR is optional and never implicit: a scanned PDF is reported as an error unless
the caller asks for OCR. That keeps the default result honest and fast.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pdfplumber

logging.getLogger("pdfminer").setLevel(logging.ERROR)


class PdfTextError(RuntimeError):
    """Raised when the PDF has no usable text layer."""


def extract_text(path: Path) -> tuple[str, int]:
    """Return (text, page_count) for a PDF, or raise PdfTextError."""
    path = Path(path)
    try:
        with pdfplumber.open(path) as pdf:
            pages = [(page.extract_text() or "") for page in pdf.pages]
            page_count = len(pdf.pages)
    except PdfTextError:
        raise
    except Exception as error:  # damaged or non-PDF file
        raise PdfTextError(f"{path.name}: cannot read as PDF ({error})") from error

    text = "\n".join(pages).strip()
    if not text:
        raise PdfTextError(f"{path.name}: no text layer (scanned PDF?)")
    return text, page_count


def read_text(path: Path, ocr: bool = False) -> tuple[str, int]:
    """Return the PDF text, falling back to OCR only when asked."""
    try:
        return extract_text(path)
    except PdfTextError as error:
        if not ocr or "no text layer" not in str(error):
            raise
        from .ocr import ocr_text

        text, pages = ocr_text(path)
        if not text:
            raise PdfTextError(f"{path.name}: OCR found no text") from error
        return text, pages
