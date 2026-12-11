"""Hand a batch of extracted documents to excel-report-kit.

The two projects stay independent: this module only writes a small CSV and a
TOML file, then calls the ``excel-report`` command. If that command is not
found, it tells you exactly what to run instead.
"""

from __future__ import annotations

import csv
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from .rules import fold

CATEGORY_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("agua", "acueducto", "alcantarillado"), "Agua"),
    (("energia", "electric", "luz"), "Energía"),
    (("gas",), "Gas"),
    (
        (
            "predial",
            "impuesto",
            "vehiculo",
            "movilidad",
            "tramite",
            "departamento",
            "gobernacion",
            "alcaldia",
        ),
        "Impuestos",
    ),
    (("admin", "administracion", "conjunto"), "Administración"),
)

DEFAULT_CATEGORY = "Otros"
UNKNOWN_CLIENT = "Sin identificar"


def categorize(*parts: str) -> str:
    """Guess the spending category from the file name and the counterparty."""
    text = fold(" ".join(part for part in parts if part))
    for keywords, category in CATEGORY_RULES:
        if any(keyword in text for keyword in keywords):
            return category
    return DEFAULT_CATEGORY


def _toml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_report_input(rows: list[dict[str, str]], path: Path) -> tuple[Path, str]:
    """Write the CSV that excel-report-kit reads. Returns (path, currency)."""
    usable = [row for row in rows if row.get("total") and not row.get("duplicate_of")]
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["date", "amount", "client", "category", "source"])
        for row in usable:
            writer.writerow(
                [
                    row.get("issued_on") or "",
                    row["total"],
                    row.get("counterparty") or UNKNOWN_CLIENT,
                    categorize(row.get("source", ""), row.get("counterparty", "")),
                    row.get("source", ""),
                ]
            )

    currencies = Counter(row["currency"] for row in usable if row.get("currency"))
    currency = currencies.most_common(1)[0][0] if currencies else "EUR"
    return path, currency


def write_config(
    path: Path,
    source_name: str,
    output_name: str,
    title: str,
    currency: str,
) -> Path:
    (path.parent).mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                "[report]",
                f"title = {_toml_string(title)}",
                'company = ""',
                'author = ""',
                f"currency = {_toml_string(currency)}",
                f"output = {_toml_string(output_name)}",
                "",
                "[data]",
                f"source = {_toml_string(source_name)}",
                'encoding = "utf-8-sig"',
                'separator = ";"',
                "",
                "[columns]",
                'date = "date"',
                'amount = "amount"',
                'client = "client"',
                'category = "category"',
                "",
                "[cleaning]",
                "deduplicate = true",
                "",
                "[charts]",
                "top_clients = 10",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def find_excel_report(explicit: Path | None = None) -> str | None:
    """Locate the excel-report command: flag, env var, PATH, then sibling repo."""
    if explicit:
        return str(explicit)
    from_env = os.environ.get("EXCEL_REPORT_CMD")
    if from_env:
        return from_env
    on_path = shutil.which("excel-report")
    if on_path:
        return on_path
    sibling = (
        Path(__file__).resolve().parents[3]
        / "excel-report-kit"
        / ".venv"
        / "Scripts"
        / "excel-report.exe"
    )
    return str(sibling) if sibling.exists() else None


def run_report(config_path: Path, command: str) -> int:
    result = subprocess.run([command, "generate", str(config_path)], check=False)
    return result.returncode
