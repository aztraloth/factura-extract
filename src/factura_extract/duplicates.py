"""Find payments that were counted twice.

SHA-256 catches the same file twice, but not the same payment photographed and
scanned. This module compares what matters: amount and payee. Two payments can
share both legitimately, so a pair only counts as a duplicate when the dates
are equal or one of them has no date.
"""

from __future__ import annotations

from .models import Document, Finding
from .rules import fold


def _key(document: Document) -> tuple[float, str] | None:
    if document.total is None or not document.counterparty.name:
        return None
    return round(document.total, 2), fold(document.counterparty.name)


def mark_duplicates(documents: list[Document]) -> list[Finding]:
    """Set ``duplicate_of`` on probable copies and return the findings."""
    groups: dict[tuple[float, str], list[Document]] = {}
    for document in documents:
        key = _key(document)
        if key is not None:
            groups.setdefault(key, []).append(document)

    findings: list[Finding] = []
    for group in groups.values():
        if len(group) < 2:
            continue

        # The copy with a date is the one to keep: it is easier to audit.
        group.sort(key=lambda document: (document.issued_on is None, document.source))
        original = group[0]
        for candidate in group[1:]:
            if (
                candidate.issued_on
                and original.issued_on
                and candidate.issued_on != original.issued_on
            ):
                continue  # same amount, different months: two real payments
            candidate.duplicate_of = original.source
            findings.append(
                Finding(
                    source=candidate.source,
                    code="possible_duplicate",
                    severity="review",
                    detail=f"same amount and payee as {original.source}",
                )
            )
    return findings
