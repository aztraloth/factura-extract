"""Write the extracted documents to CSV and XLSX.

The workbook mirrors excel-report-kit's idea: a readable main sheet, a detail
sheet and a quality sheet that says what could not be trusted.
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Document, Finding

HEADERS = [
    "source",
    "kind",
    "issued_on",
    "total",
    "currency",
    "counterparty",
    "tax_id",
    "reference",
    "items",
    "confidence",
    "duplicate_of",
    "notes",
]

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _row(document: Document) -> list[object]:
    return [
        document.source,
        document.kind.value,
        document.issued_on.isoformat() if document.issued_on else "",
        document.total if document.total is not None else "",
        document.currency or "",
        document.counterparty.name or "",
        document.counterparty.tax_id or "",
        document.reference or "",
        len(document.items),
        document.confidence,
        document.duplicate_of or "",
        "; ".join(document.notes),
    ]


def write_csv(documents: list[Document], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(HEADERS)
        for document in documents:
            writer.writerow(_row(document))
    return path


def _write_sheet(worksheet, headers: list[str], rows: list[list[object]]) -> None:
    worksheet.append(headers)
    for cell in worksheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")

    for row in rows:
        worksheet.append(row)

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for index, header in enumerate(headers, start=1):
        width = max(len(str(header)) + 2, 12)
        worksheet.column_dimensions[get_column_letter(index)].width = min(width, 45)


def write_xlsx(documents: list[Document], findings: list[Finding], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    main = workbook.active
    main.title = "Documents"
    _write_sheet(main, HEADERS, [_row(document) for document in documents])

    items = workbook.create_sheet("Items")
    _write_sheet(
        items,
        ["source", "description", "amount"],
        [
            [document.source, item.description, item.amount]
            for document in documents
            for item in document.items
        ],
    )

    quality = workbook.create_sheet("Quality")
    _write_sheet(
        quality,
        ["source", "code", "severity", "detail"],
        [[f.source, f.code, f.severity, f.detail] for f in findings],
    )

    workbook.save(path)
    return path
