"""Command line interface.

factura-extract scan samples/agua.pdf
factura-extract scan samples/agua.pdf --json
factura-extract batch samples/ --out out
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .bridge import find_excel_report, run_report, write_config, write_report_input
from .duplicates import mark_duplicates
from .export import write_csv, write_xlsx
from .models import Document, Finding
from .rules import extract
from .text import PdfTextError, read_text
from .validate import check


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _process(
    path: Path, with_items: bool = False, ocr: bool = False
) -> tuple[Document | None, list[Finding]]:
    try:
        text, _ = read_text(path, ocr=ocr)
    except PdfTextError as error:
        return None, [
            Finding(source=path.name, code="no_text", severity="review", detail=str(error))
        ]
    except RuntimeError as error:  # OCR dependency missing
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error

    document = extract(path, text, with_items=with_items)
    return document, check(document)


def _print_document(document: Document, findings: list[Finding]) -> None:
    print(f"\n{document.source}")
    print(f"  kind         {document.kind.value}")
    print(f"  issued_on    {document.issued_on or '-'}")
    total = f"{document.total:,.2f}" if document.total is not None else "-"
    print(f"  total        {total} {document.currency or '(?)'}")
    print(f"  counterparty {document.counterparty.name or '-'}")
    print(f"  tax_id       {document.counterparty.tax_id or '-'}")
    print(f"  reference    {document.reference or '-'}")
    print(f"  items        {len(document.items)}")
    print(f"  confidence   {document.confidence:.0%}")

    for note in document.notes:
        print(f"  note         {note}")

    if findings:
        print("  checks:")
        for finding in findings:
            print(f"    [{finding.severity:6}] {finding.code}: {finding.detail}")
    else:
        print("  checks:       all good")


def _in_period(row: dict[str, str], since: str | None, until: str | None) -> bool:
    """Filter rows by 'YYYY-MM'. Rows without a date never match a period."""
    month = (row.get("issued_on") or "")[:7]
    if not month:
        return False
    if since and month < since:
        return False
    return not (until and month > until)


def _run_report(args: argparse.Namespace) -> int:
    source: Path = args.source
    if not source.is_file():
        print(f"error: {source} not found (run the batch command first)", file=sys.stderr)
        return 1

    with source.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))

    usable = [row for row in rows if row.get("total") and not row.get("duplicate_of")]
    duplicates = len([row for row in rows if row.get("total") and row.get("duplicate_of")])
    if args.since or args.until:
        usable = [row for row in usable if _in_period(row, args.since, args.until)]
    if not usable:
        print(f"error: no rows with an amount in {source}", file=sys.stderr)
        return 1

    out_dir: Path = args.out
    csv_path, detected = write_report_input(usable, out_dir / "report_input.csv")
    currency = (args.currency or detected).upper()
    config_path = write_config(
        out_dir / "report.toml",
        csv_path.name,
        "monthly_report.xlsx",
        args.title,
        currency,
    )

    categories = Counter(
        row["category"]
        for row in csv.DictReader(csv_path.open(encoding="utf-8-sig"), delimiter=";")
    )
    total = sum(float(row["total"]) for row in usable)

    print(f"rows with amount  {len(usable)}")
    if duplicates:
        print(f"duplicates skipped {duplicates}")
    print(f"total             {total:,.2f} {currency}")
    for name, count in categories.most_common():
        print(f"  {name:16} {count}")
    print(f"input             {csv_path}")
    print(f"config            {config_path}")

    command = find_excel_report(args.excel_report)
    if command is None:
        print("\nexcel-report not found. Run the report manually with:", file=sys.stderr)
        print(f'  excel-report generate "{config_path}"', file=sys.stderr)
        return 1

    print(f"running           {command}")
    code = run_report(config_path, command)
    if code != 0:
        print(f"error: excel-report exited with code {code}", file=sys.stderr)
        return code

    print(f"\nwritten: {out_dir / 'monthly_report.xlsx'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="factura-extract",
        description="Extract invoices and payment receipts from PDFs, offline.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser("scan", help="extract one PDF and print the result")
    scan.add_argument("pdf", type=Path)
    scan.add_argument("--json", action="store_true", help="print machine-readable JSON")
    scan.add_argument("--items", action="store_true", help="also read line items (heuristic)")
    scan.add_argument("--ocr", action="store_true", help="use local OCR on scanned PDFs")

    batch = subparsers.add_parser("batch", help="extract every PDF in a folder")
    batch.add_argument("folder", type=Path)
    batch.add_argument("--out", type=Path, default=Path("out"))
    batch.add_argument("--items", action="store_true", help="also read line items (heuristic)")
    batch.add_argument("--ocr", action="store_true", help="use local OCR on scanned PDFs")

    report = subparsers.add_parser(
        "report", help="turn documents.csv into an Excel report with excel-report-kit"
    )
    report.add_argument(
        "source",
        nargs="?",
        type=Path,
        default=Path("out_documents") / "documents.csv",
        help="documents.csv written by the batch command",
    )
    report.add_argument("--out", type=Path, default=Path("out_report"))
    report.add_argument("--title", default="Monthly payments report")
    report.add_argument("--currency", default=None, help="override the detected currency")
    report.add_argument("--since", default=None, help="first month to include, e.g. 2025-05")
    report.add_argument("--until", default=None, help="last month to include, e.g. 2025-06")
    report.add_argument(
        "--excel-report",
        type=Path,
        default=None,
        help="path to the excel-report executable",
    )

    args = parser.parse_args(argv)

    if args.command == "report":
        return _run_report(args)

    if args.command == "scan":
        if not args.pdf.is_file():
            print(f"error: {args.pdf} not found", file=sys.stderr)
            return 1
        document, findings = _process(args.pdf, with_items=args.items, ocr=args.ocr)
        if document is None:
            for finding in findings:
                print(f"error: {finding.detail}", file=sys.stderr)
            return 1
        if args.json:
            payload = {
                "document": document.model_dump(mode="json"),
                "findings": [f.model_dump() for f in findings],
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            _print_document(document, findings)
        return 0

    folder: Path = args.folder
    if not folder.is_dir():
        print(f"error: {folder} is not a folder", file=sys.stderr)
        return 1

    pdfs = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    if not pdfs:
        print(f"error: no PDFs in {folder}", file=sys.stderr)
        return 1

    documents: list[Document] = []
    findings: list[Finding] = []
    seen: dict[str, str] = {}

    for path in pdfs:
        digest = _sha256(path)
        if digest in seen:
            findings.append(
                Finding(
                    source=path.name,
                    code="duplicate_file",
                    severity="info",
                    detail=f"same content as {seen[digest]}",
                )
            )
            continue
        seen[digest] = path.name

        document, doc_findings = _process(path, with_items=args.items, ocr=args.ocr)
        findings.extend(doc_findings)
        if document is not None:
            documents.append(document)
            _print_document(document, doc_findings)

    findings.extend(mark_duplicates(documents))

    csv_path = write_csv(documents, args.out / "documents.csv")
    xlsx_path = write_xlsx(documents, findings, args.out / "documents.xlsx")

    print(f"\n{len(documents)} documents extracted | {len(findings)} findings")
    print(f"written: {csv_path}")
    print(f"written: {xlsx_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
