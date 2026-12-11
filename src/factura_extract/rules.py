"""Rule-based extraction.

Everything here is deterministic: same text, same result. The rules are written
for Spanish and Colombian documents (dot as thousands, comma as decimal, dates
as dd/mm/yyyy), which is what most invoices in Spain and Latin America use.

If a value cannot be read with a rule, it is left empty. Nothing is invented.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .models import Counterparty, DocKind, Document, Item

# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

_ACCENTS = str.maketrans(
    "áàäâãéèëêíìïîóòöôõúùüûñçÁÀÄÂÃÉÈËÊÍÌÏÎÓÒÖÔÕÚÙÜÛÑÇ",
    "aaaaaeeeeiiiiooooouuuuncAAAAAEEEEIIIIOOOOOUUUUNC",
)


def fold(text: str) -> str:
    """Lowercase and remove accents, so 'Transacción' matches 'transaccion'."""
    return text.translate(_ACCENTS).lower()


_MONEY_TOKEN = re.compile(r"(?<!\d)(\d[\d.,]*\d|\d)(?!\d)")
_DATE_TOKEN = re.compile(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}$")


def parse_amount(raw: str) -> float | None:
    """Turn '1.234,56', '123,456.78' or '(200,00)' into a float."""
    text = raw.strip()
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("\u00a0", "").replace(" ", "")
    text = "".join(ch for ch in text if ch.isdigit() or ch in ".,")
    if not text:
        return None

    has_dot = "." in text
    has_comma = "," in text

    if has_dot and has_comma:
        decimal = "." if text.rfind(".") > text.rfind(",") else ","
        thousands = "," if decimal == "." else "."
        text = text.replace(thousands, "")
        if decimal == ",":
            text = text.replace(",", ".")
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = text.split(sep)
        if len(parts) > 2:
            text = "".join(parts)  # 1.234.567
        elif len(parts[-1]) == 3 and len(parts[0]) <= 3:
            text = "".join(parts)  # 1.234 -> 1234 (Spanish convention)
        else:
            text = parts[0] + "." + parts[1]

    try:
        value = float(text)
    except ValueError:
        return None
    return -value if negative else value


def _money_tokens(line: str) -> list[tuple[str, float]]:
    """Return (raw token, value) pairs found in a line."""
    found: list[tuple[str, float]] = []
    for match in _MONEY_TOKEN.finditer(line):
        token = match.group(1).strip()
        if _DATE_TOKEN.match(token):
            continue
        if token.count(".") >= 3 or token.count(",") >= 3:
            continue  # IP addresses, versions, dotted dates
        digits = re.sub(r"\D", "", token)
        if len(digits) >= 9 and "," not in token and "." not in token:
            continue  # long numeric ids (transaction ids, tickets)
        value = parse_amount(token)
        if value is not None:
            found.append((token, value))

    # On a line that already has formatted amounts, a bare number is an id
    # (invoice number, CUS, phone), not money: "APROBADA 12345678 $45.000".
    if any("," in token or "." in token for token, _ in found):
        found = [
            (token, value)
            for token, value in found
            if "," in token or "." in token or len(re.sub(r"\D", "", token)) < 4
        ]
    return found


def _amounts_in(line: str) -> list[float]:
    return [value for _, value in _money_tokens(line)]


MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

_LONG_DATE = re.compile(r"\b(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})\b")
_ABBR_DATE = re.compile(r"\b(\d{1,2})\s+(?:de\s+)?([a-z]{3,})\.?\s+(?:de\s+)?(\d{4})\b")
_SLASH_DATE = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{2,4})(?!\d)")
_ISO_DATE = re.compile(r"(?<!\d)(\d{4})/(\d{1,2})/(\d{1,2})(?!\d)")

MONTH_ABBREVIATIONS = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "set": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
    "jan": 1,
    "apr": 4,
    "aug": 8,
    "dec": 12,
}


def _safe_date(year: int, month: int, day: int) -> date | None:
    if year < 100:
        year += 2000 if year < 70 else 1900
    if not (2000 <= year <= 2100):
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(raw: str) -> date | None:
    """Parse dd/mm/yyyy, yyyy/mm/dd and '23 de noviembre de 2026'."""
    text = fold(raw)

    match = _LONG_DATE.search(text)
    if match:
        day, month_name, year = match.groups()
        month = MONTHS.get(month_name)
        if month:
            return _safe_date(int(year), month, int(day))

    match = _ABBR_DATE.search(text)
    if match:
        day, month_name, year = match.groups()
        month = MONTHS.get(month_name) or MONTH_ABBREVIATIONS.get(month_name[:3])
        if month:
            return _safe_date(int(year), month, int(day))

    match = _SLASH_DATE.search(text)
    if match:
        day, month, year = match.groups()
        parsed = _safe_date(int(year), int(month), int(day))
        if parsed is None and int(month) > 12 >= int(day):
            parsed = _safe_date(int(year), int(day), int(month))  # mm/dd/yyyy
        return parsed

    match = _ISO_DATE.search(text)
    if match:
        year, month, day = match.groups()
        return _safe_date(int(year), int(month), int(day))

    return None


def find_date(text: str) -> date | None:
    """First valid date in the document, in reading order."""
    folded = fold(text)
    candidates: list[tuple[int, date]] = []

    for pattern in (_LONG_DATE, _ABBR_DATE, _SLASH_DATE, _ISO_DATE):
        for match in pattern.finditer(folded):
            parsed = parse_date(match.group(0))
            if parsed:
                candidates.append((match.start(), parsed))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]


# ---------------------------------------------------------------------------
# Field rules
# ---------------------------------------------------------------------------

# Lower number = higher priority. A "total" label always wins over a bare
# "valor". Zero amounts are ignored unless nothing else exists.
TOTAL_LABELS: tuple[tuple[str, int], ...] = (
    ("total a pagar", 0),
    ("importe total", 0),
    ("total factura", 0),
    ("total", 0),
    ("valor de la transaccion", 1),
    ("valor transaccion", 1),
    ("valor del pago", 2),
    ("valor pago", 2),
    ("valor", 3),
    ("monto", 4),
    ("importe", 4),
)

REFERENCE_PATTERNS: tuple[str, ...] = (
    r"id\s*(?:de\s*)?transaccion\D{0,20}(\d[\d-]{3,})",
    r"no\.?\s*pago\D{0,12}(\d[\d-]{2,})",
    r"numero\s*de\s*autorizacion\D{0,12}(\d[\d-]{2,})",
    r"\bref\s*:?\s*(\d[\d-]{1,})",
    r"\bticket\s*:?\s*(\d[\d-]{3,})",
    r"factura\D{0,25}(\d[\d-]{2,})",
)

COUNTERPARTY_PATTERNS: tuple[str, ...] = (
    r"nombre\s*del\s*beneficiario[\s:]*([^\n]+)",
    r"nombre\s*del\s*proveedor[\s:]*([^\n]+)",
    r"nombre\s*del\s*comercio[\s:]*\n?([^\n]+)",
    r"destino\s*de\s*pago[\s:]*\n?([^\n]+)",
    r"razon\s*social[\s:]*\n?([^\n]+)",
    r"empresa[\s:]*\n?([^\n]+)",
    r"beneficiario[\s:]*([^\n]+)",
    r"comercio[\s:]*\n?([^\n]+)",
    r"nombre\s*:[\s]*([^\n]+)",
)

_NAME_PREFIX = re.compile(
    r"^(?:nombre(?:\s+completo)?|empresa|razon\s+social|cliente|proveedor)\s*[:\-]\s*",
    re.IGNORECASE,
)

_LABEL_ONLY = re.compile(
    r"^(?:referencia|valor|fecha|importe|numero|n[uú]mero|descripcion|detalle"
    r"|observaciones|telefono|correo|e-?mail|direccion|banco|nit|cus|moneda"
    r"|estado|id)\b",
    re.IGNORECASE,
)

_IP_TAIL = re.compile(r"\s+\d{1,3}(?:\.\d{1,3}){3}.*$")

NIT_PATTERN = re.compile(r"\bnit[\s:]*([0-9-]{6,})")

KIND_RULES: tuple[tuple[str, DocKind], ...] = (
    ("factura electronica", DocKind.INVOICE),
    ("factura de venta", DocKind.INVOICE),
    ("comprobante", DocKind.RECEIPT),
    ("recibo", DocKind.RECEIPT),
    ("resultado de la transaccion", DocKind.RECEIPT),
    ("pago pse", DocKind.RECEIPT),
    ("pago exitoso", DocKind.RECEIPT),
    ("factura", DocKind.INVOICE),
)


@dataclass
class TotalCandidate:
    priority: int
    line_no: int
    amount: float


def find_total(text: str) -> float | None:
    lines = text.splitlines()
    candidates: list[TotalCandidate] = []

    def skip_line(line: str) -> bool:
        folded = fold(line)
        return "copyright" in folded or "derechos reservados" in folded

    for line_no, line in enumerate(lines):
        if skip_line(line):
            continue
        folded = fold(line)
        for label, priority in TOTAL_LABELS:
            if label not in folded:
                continue
            amounts = _amounts_in(line)
            if not amounts:
                # some layouts put the label on one line and the value on the next
                for offset in (1, 2):
                    if line_no + offset < len(lines):
                        nxt = lines[line_no + offset]
                        if skip_line(nxt):
                            break
                        amounts = _amounts_in(nxt)
                        if amounts:
                            break
            for amount in amounts:
                candidates.append(TotalCandidate(priority, line_no, amount))
            break

    if not candidates:
        return None

    positive = [c for c in candidates if c.amount > 0]
    pool = positive or candidates

    # Among equal priorities the last line wins: summary totals appear after
    # table headers, and "SALDO TOTAL A PAGAR" is often just a column title.
    best = min(pool, key=lambda c: (c.priority, -c.line_no, -c.amount))

    formatted = [
        value
        for line in lines
        for token, value in _money_tokens(line)
        if value > 0 and ("," in token or "." in token)
    ]
    if formatted:
        typical = statistics.median(formatted)
        if typical and best.amount < typical * 0.02:
            return None  # too small to be the total of this document
    return best.amount


def infer_total(text: str) -> float | None:
    """When no label exists, accept a single currency-marked amount.

    Some bills print only ``$1.234,56`` with no "total" label. If there is
    exactly one positive amount next to a currency symbol, it is safe enough to
    use it and say so. Two different amounts: leave it empty.
    """
    marked: set[float] = set()
    for line in text.splitlines():
        if "$" not in line and "€" not in line:
            continue
        for _token, value in _money_tokens(line):
            if value > 0:
                marked.add(round(value, 2))
    if len(marked) == 1:
        return marked.pop()
    return None


def find_currency(text: str) -> str | None:
    folded = fold(text)
    if "€" in text or re.search(r"\beur\b", folded):
        return "EUR"
    if re.search(r"\busd\b", folded):
        return "USD"
    if re.search(r"\b(cop|nit|bogota)\b", folded) or "pse" in folded:
        return "COP"  # PSE / NIT are Colombian markers, with or without "$"
    return None  # a lone "$" is ambiguous: report it instead of guessing


def find_reference(text: str) -> str | None:
    folded = fold(text)
    for pattern in REFERENCE_PATTERNS:
        for match in re.finditer(pattern, folded):
            value = match.group(1).strip("- ")
            if any(ch.isdigit() for ch in value):
                return value
    return None


_NAME_STOP = re.compile(
    r"\s+(?:id|nit|fecha|valor|descripcion|telefono|e_?mail|banco|estado|ref)\b",
    re.IGNORECASE,
)


def _clean_name(candidate: str) -> str:
    candidate = candidate.strip(" -:.,")
    candidate = _NAME_STOP.split(candidate)[0].strip(" -:.,")
    candidate = _NAME_PREFIX.sub("", candidate).strip(" -:.,")
    return _IP_TAIL.sub("", candidate).strip(" -:.,")


_BAD_NAME_CHARS = re.compile(r"[_¿?*:]")


def _looks_like_name(candidate: str) -> bool:
    """A payee name is a short phrase, not a section title or a sentence."""
    if _LABEL_ONLY.match(fold(candidate)):
        return False  # "Referencia 1" is a table label, not a name
    if "://" in candidate or candidate.lower().startswith("www."):
        return False  # a link that spans a line is not a name
    if _BAD_NAME_CHARS.search(candidate):
        return False  # form fields, masked cards, embedded labels
    if candidate[0].islower() or "," in candidate:
        return False  # a lower-case phrase with a comma is a sentence
    words = candidate.split()
    if len(words) == 1 and candidate.isupper():
        return False  # "SERVICIOS": a heading, not a payee
    if len(words) > 14:
        return False  # too long to be a name, even with an address
    return len(candidate) >= 3 and sum(ch.isalpha() for ch in candidate) >= 2


def find_counterparty(text: str) -> Counterparty:
    folded = fold(text)
    name = None
    for pattern in COUNTERPARTY_PATTERNS:
        match = re.search(pattern, folded)
        if not match:
            continue

        # fold() is a 1:1 character mapping, so spans point at the original
        start, end = match.span(1)
        candidate = _clean_name(text[start:end])
        if _looks_like_name(candidate):
            name = candidate
            break

        # The label line had no value because the PDF flattened a table:
        # "Comercio  Referencia 1" / "Ferreteria Central  192.0.2.10".
        # Only the very next line counts: if it is another label, this pattern
        # is not the one with the value.
        rest = [line for line in text[end:].splitlines()[1:] if line.strip()]
        if rest:
            candidate = _clean_name(rest[0])
            if _looks_like_name(candidate):
                name = candidate
                break

    tax_id = None
    match = NIT_PATTERN.search(folded)
    if match:
        tax_id = re.sub(r"\D", "", match.group(1))

    return Counterparty(name=name, tax_id=tax_id)


def find_kind(text: str) -> DocKind:
    folded = fold(text)
    for keyword, kind in KIND_RULES:
        if keyword in folded:
            return kind
    return DocKind.UNKNOWN


def find_items(text: str) -> list[Item]:
    """Very light extraction: amounts listed right after a 'Detalle' header."""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if "detalle" in fold(line):
            start = index + 1
            break
    if start is None:
        return []

    items: list[Item] = []
    previous_text: str | None = None
    for line in lines[start:]:
        stripped = line.strip()
        if not stripped:
            break
        amounts = _amounts_in(stripped)
        if amounts and previous_text:
            items.append(Item(description=previous_text, amount=amounts[-1]))
            previous_text = None
            continue
        if not amounts:
            previous_text = stripped
    return items


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def extract(path: Path, text: str, with_items: bool = False) -> Document:
    """Build a Document from the PDF text using only rules."""
    document = Document(source=Path(path).name)
    document.kind = find_kind(text)
    document.issued_on = find_date(text)
    document.total = find_total(text)
    if document.total is None:
        inferred = infer_total(text)
        if inferred is not None:
            document.total = inferred
            document.notes.append("total inferred from the only currency amount")
    document.currency = find_currency(text)
    document.counterparty = find_counterparty(text)
    document.reference = find_reference(text)

    if with_items:
        document.items = find_items(text)
        if document.items:
            document.notes.append("items read heuristically; check descriptions")
    else:
        document.notes.append("items not extracted (use --items)")

    document.confidence = _confidence(document)
    return document


def _confidence(document: Document) -> float:
    weights = {
        "kind": (0.10, document.kind is not DocKind.UNKNOWN),
        "date": (0.20, document.issued_on is not None),
        "total": (0.30, document.total is not None and document.total > 0),
        "party": (0.20, bool(document.counterparty.name)),
        "currency": (0.10, document.currency is not None),
        "reference": (0.10, document.reference is not None),
    }
    return round(sum(weight for weight, ok in weights.values() if ok), 2)
