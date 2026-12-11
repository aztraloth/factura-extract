"""Optional OCR for scanned PDFs.

This is opt-in because it needs extra dependencies and it is slower. The engine
runs locally: RapidOCR ships its models inside the wheel, so no file leaves the
computer.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pdfplumber

_ENGINE = None


def _engine():
    global _ENGINE
    if _ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as error:  # pragma: no cover - depends on install
            raise RuntimeError(
                "OCR needs the optional dependency: pip install -e .[ocr]"
            ) from error
        _ENGINE = RapidOCR()
    return _ENGINE


def _group_lines(result: list) -> str:
    """RapidOCR returns loose boxes; group them by vertical position."""
    items = []
    for box, text, _score in result:
        top = min(point[1] for point in box)
        left = min(point[0] for point in box)
        items.append((top, left, text))

    items.sort(key=lambda item: (item[0], item[1]))
    lines: list[list[tuple[float, float, str]]] = []
    for item in items:
        if lines and abs(item[0] - lines[-1][0][0]) <= 12:
            lines[-1].append(item)
        else:
            lines.append([item])

    return "\n".join(
        " ".join(text for _, _, text in sorted(line, key=lambda i: i[1])) for line in lines
    )


def ocr_text(path: Path) -> tuple[str, int]:
    """Render every page and read it with local OCR."""
    engine = _engine()
    chunks: list[str] = []

    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
        for page in pdf.pages:
            image = page.to_image(resolution=200).original
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            result, _ = engine(buffer.getvalue())
            if result:
                chunks.append(_group_lines(result))

    text = "\n".join(chunks).strip()
    # OCR often glues the time to the year: 20/10/202611:34:36
    text = re.sub(r"(\d{4})(\d{2}:\d{2})", r"\1 \2", text)
    return text, pages
