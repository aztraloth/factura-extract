from pathlib import Path

import pytest

from factura_extract.text import PdfTextError, extract_text


def test_not_a_pdf_is_reported(tmp_path: Path):
    fake = tmp_path / "nota.txt"
    fake.write_text("esto no es un PDF", encoding="utf-8")
    with pytest.raises(PdfTextError):
        extract_text(fake)
