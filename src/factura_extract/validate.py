"""Checks run after extraction.

Two severities, same idea as datadetox:

- ``fix``    the value is there but contradicts itself (e.g. items do not add up)
- ``review`` something is missing or ambiguous and a person must look at it

Nothing is auto-corrected here. The checks describe, they do not decide.
"""

from __future__ import annotations

from datetime import date

from .models import DocKind, Document, Finding


def check(document: Document, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    findings: list[Finding] = []

    def add(code: str, severity: str, detail: str) -> None:
        findings.append(
            Finding(source=document.source, code=code, severity=severity, detail=detail)
        )

    if document.kind is DocKind.UNKNOWN:
        add("unknown_kind", "review", "document type not recognised")

    if document.total is None:
        add("missing_total", "fix", "no total amount found")
    elif document.total <= 0:
        add("zero_total", "review", f"total is {document.total}, check the document")

    if document.issued_on is None:
        add("missing_date", "review", "no issue date found")
    elif not (2000 <= document.issued_on.year <= today.year + 1):
        add(
            "date_out_of_range",
            "review",
            f"issue date {document.issued_on} looks wrong",
        )

    if not document.counterparty.name:
        add("missing_counterparty", "review", "no counterparty name found")

    if document.currency is None:
        add("missing_currency", "review", "currency not stated or ambiguous")

    if document.items and document.total is not None:
        added = sum(item.amount for item in document.items)
        difference = abs(added - document.total)
        tolerance = max(0.01, abs(document.total) * 0.01)
        if difference > tolerance:
            add(
                "items_mismatch",
                "fix",
                f"items add up to {added:.2f}, total says {document.total:.2f}",
            )

    if document.confidence < 0.7:
        add("low_confidence", "review", f"confidence {document.confidence:.0%}")

    return findings
