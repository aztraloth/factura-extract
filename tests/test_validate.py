from datetime import date

from factura_extract.models import Counterparty, DocKind, Document, Item
from factura_extract.validate import check


def make_document(**overrides) -> Document:
    base = {
        "source": "test.pdf",
        "kind": DocKind.RECEIPT,
        "issued_on": date(2026, 11, 23),
        "total": 100.0,
        "currency": "EUR",
        "counterparty": Counterparty(name="ACME SL"),
        "reference": "1234",
        "confidence": 1.0,
    }
    base.update(overrides)
    return Document(**base)


def codes(findings):
    return [finding.code for finding in findings]


def test_clean_document_has_no_findings():
    assert check(make_document()) == []


def test_missing_total_is_a_fix():
    findings = check(make_document(total=None))
    assert "missing_total" in codes(findings)
    assert findings[0].severity == "fix"


def test_missing_date_needs_review():
    findings = check(make_document(issued_on=None))
    assert "missing_date" in codes(findings)


def test_future_date_is_flagged():
    findings = check(make_document(issued_on=date(2099, 1, 1)), today=date(2026, 12, 10))
    assert "date_out_of_range" in codes(findings)


def test_items_must_add_up():
    document = make_document(total=100.0, items=[Item(description="a", amount=60.0)])
    findings = check(document)
    assert "items_mismatch" in codes(findings)


def test_items_within_tolerance_are_fine():
    document = make_document(total=100.0, items=[Item(description="a", amount=99.5)])
    assert check(document) == []


def test_unknown_kind_and_missing_party():
    document = make_document(kind=DocKind.UNKNOWN, counterparty=Counterparty())
    found = codes(check(document))
    assert "unknown_kind" in found
    assert "missing_counterparty" in found


def test_low_confidence_is_reported():
    findings = check(make_document(confidence=0.5))
    assert "low_confidence" in codes(findings)
