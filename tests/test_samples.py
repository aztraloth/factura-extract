"""Checks against real documents stored locally in samples/ (not in git).

They are skipped automatically when the folder is empty, so the test suite
still runs on a clean clone. The assertions describe the contract (a total, a
date, a payee, no findings), never the numbers of one particular bill.
"""

from pathlib import Path

import pytest

from factura_extract.rules import extract
from factura_extract.text import extract_text
from factura_extract.validate import check

SAMPLES = Path(__file__).parent.parent / "samples"


def load(name: str):
    path = SAMPLES / name
    if not path.exists():
        pytest.skip(f"{name} not available")
    text, _ = extract_text(path)
    return extract(path, text)


def test_water_receipt():
    document = load("agua_2026-11.pdf")
    assert document.total is not None
    assert document.total > 0
    assert document.issued_on is not None
    assert check(document) == []


def test_admin_receipt():
    document = load("admin_2026-11.pdf")
    assert document.total is not None
    assert document.counterparty.name
    assert document.confidence == 1.0
    assert check(document) == []


def test_admin_invoice():
    document = load("admin_2026-10.pdf")
    assert document.total is not None
    assert document.issued_on is not None
    assert document.counterparty.name
    assert check(document) == []
