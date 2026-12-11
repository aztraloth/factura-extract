# factura-extract

[![CI](https://github.com/aztraloth/factura-extract/actions/workflows/ci.yml/badge.svg)](https://github.com/aztraloth/factura-extract/actions/workflows/ci.yml)

Turn invoices and payment receipts (PDF) into a clean table, **offline**.

A small, deterministic extractor: it reads the text layer of the PDF, applies
visible rules and reports what it could not read. Nothing is sent to any server
and no API key is needed.

```text
$ factura-extract scan samples/receipt.pdf
samples/receipt.pdf
  kind         receipt
  issued_on    2025-05-14
  total        1,234.56 EUR
  counterparty ACME UTILITIES SL
  tax_id       12345678
  reference    1234567
  items        0
  confidence   100%
  checks:      all good
```

## Why

Every month someone receives a folder of PDFs, opens them one by one and copies
four numbers into a spreadsheet. This does that part and keeps a record of what
it could not read, so a person only reviews the doubtful ones.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# with OCR for scanned PDFs (adds onnxruntime + local models, ~80 MB)
.\.venv\Scripts\python.exe -m pip install -e ".[dev,ocr]"
```

## Use

```powershell
# one file, human readable
.\.venv\Scripts\factura-extract.exe scan samples\receipt.pdf

# one file, JSON (for scripts)
.\.venv\Scripts\factura-extract.exe scan samples\receipt.pdf --json

# one file, also trying to read the line items
.\.venv\Scripts\factura-extract.exe scan samples\receipt.pdf --items

# a whole folder -> out\documents.csv + out\documents.xlsx
.\.venv\Scripts\factura-extract.exe batch samples --out out

# same, using local OCR for scanned PDFs
.\.venv\Scripts\factura-extract.exe batch samples --out out --ocr
```

## From PDFs to a monthly report

`report` turns `documents.csv` into an Excel report using
[excel-report-kit](https://github.com/aztraloth/excel-report-kit). It writes a
small `report_input.csv` and a `report.toml`, then calls `excel-report`.

```powershell
.\.venv\Scripts\factura-extract.exe report out\documents.csv --out out_report --since 2025-05
```

Expected output:

```text
rows with amount  12
total             2,345,678.00 COP
  Administración   5
  Energía          2
  Agua             2
  Otros            2
  Gas              1
Report saved: out_report\monthly_report.xlsx
```

Options:

| Option | Meaning |
| --- | --- |
| `--since` / `--until` | keep months between `YYYY-MM` (inclusive) |
| `--title` | report title on the cover |
| `--currency` | override the detected currency |
| `--excel-report` | path to `excel-report` if it is not on PATH |

Categories are guessed from the file name and the counterparty: `Agua`,
`Energía`, `Gas`, `Impuestos`, `Administración`, `Otros`. They are a starting
point, not a contract.

The two projects stay independent: nothing is imported, the bridge only writes
two files and runs one command.

The workbook has three sheets: `Documents`, `Items` and `Quality`. The last one
lists every problem found, with severity `fix` (contradictory value) or
`review` (missing or ambiguous value). The `duplicate_of` column names the
document a row is a probable copy of; the report skips those rows so a payment
is not counted twice.

## What it extracts

| Field | How |
| --- | --- |
| `kind` | keywords: factura, comprobante, recibo |
| `issued_on` | first valid date: `dd/mm/yyyy`, `yyyy/mm/dd`, `14 de mayo de 2025` |
| `total` | labelled amounts, priority `total` > `valor de la transacción` > `valor` |
| `currency` | `€`, `COP`, `USD`, `$` only when the document also says COP/PSE/NIT |
| `counterparty` | `Nombre del beneficiario`, `Empresa`, `Razón social`, `Nombre` |
| `tax_id` | `NIT` |
| `reference` | transaction id, payment number, ticket, invoice number |
| `items` | amounts listed under a `Detalle` header, only with `--items` (heuristic) |

## Rules

- Text is matched accent-insensitively: `Transacción` and `transaccion` are equal.
- Amounts with both separators use the last one as decimal: `123,456.78` → 123456.78.
- A single separator followed by three digits is thousands: `1.234` → 1234.
- A bare number on a line that already has a formatted amount is an id, not money.
- A total below 2 % of the document's typical amount is rejected instead of guessed.
- When several lines look like a total, the last one wins (summaries come last).
- If there is exactly one currency-marked amount, it is used and labelled as inferred.
- Zero-valued lines never win over a positive total.
- A counterparty must look like a name: table labels (`Referencia 1`), field
  labels (`Teléfono`), links, masked cards and full sentences are skipped.
- Files are deduplicated by SHA-256 inside a batch.
- The same amount and payee counts as one payment when the dates match or one
  document has no date; the copy is marked in `duplicate_of`.

## Scanned PDFs (optional)

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[ocr]"
.\.venv\Scripts\factura-extract.exe batch folder --out out --ocr
```

OCR runs locally with RapidOCR: the models ship inside the package, so the file
never leaves the machine. It costs about 3-6 seconds per page. Spanish accents
may come out wrong, but numbers, dates and ids are reliable.

## Limits

- **OCR is opt-in.** Without `--ocr`, a scanned PDF is reported, not guessed.
- Heuristic label matching: unusual layouts may produce empty fields.
- Dates are read day-first; `mm/dd/yyyy` is only used when day-first is impossible.
- Line items are opt-in (`--items`) and approximate; the amounts are the reliable part.
- No line-item tax breakdown, no multi-currency conversion, no LLM by default.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check src tests
```

## Privacy

The tool reads local files and writes local files. There is no network code in
the package.
