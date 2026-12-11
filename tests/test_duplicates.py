from datetime import date

from factura_extract.duplicates import mark_duplicates
from factura_extract.models import Counterparty, Document


def _doc(source, total, name, issued_on=None):
    return Document(
        source=source,
        total=total,
        issued_on=issued_on,
        counterparty=Counterparty(name=name),
    )


def test_scan_without_date_is_flagged_as_duplicate_of_digital():
    digital = _doc("pse.pdf", 751000.0, "Proveedor Ejemplo S.A.S.", date(2025, 10, 30))
    scan = _doc("abc.pdf", 751000.0, "PROVEEDOR EJEMPLO S.A.S.")

    findings = mark_duplicates([scan, digital])

    assert scan.duplicate_of == "pse.pdf"
    assert digital.duplicate_of is None
    assert [finding.code for finding in findings] == ["possible_duplicate"]
    assert findings[0].source == "abc.pdf"


def test_same_amount_on_different_dates_is_not_a_duplicate():
    september = _doc("a.pdf", 250000.0, "CONJUNTO EJEMPLO", date(2025, 9, 9))
    november = _doc("b.pdf", 250000.0, "CONJUNTO EJEMPLO", date(2025, 11, 9))

    assert mark_duplicates([september, november]) == []
    assert november.duplicate_of is None


def test_different_amount_or_payee_is_not_a_duplicate():
    first = _doc("a.pdf", 250000.0, "CONJUNTO EJEMPLO")
    second = _doc("b.pdf", 125000.0, "CONJUNTO EJEMPLO")
    third = _doc("c.pdf", 250000.0, "EMPRESA EJEMPLO")

    assert mark_duplicates([first, second, third]) == []


def test_documents_without_amount_are_ignored():
    first = _doc("cv.pdf", None, "ACME")
    second = _doc("cv2.pdf", None, "ACME")

    assert mark_duplicates([first, second]) == []
