import csv
import tomllib
from pathlib import Path

from factura_extract.bridge import categorize, write_config, write_report_input


def test_categories():
    assert categorize("agua noviembre 2026.pdf", "") == "Agua"
    assert categorize("energia ciudad.pdf", "") == "Energía"
    assert categorize("gas ciudad.pdf", "") == "Gas"
    assert categorize("predial casa.pdf", "") == "Impuestos"
    assert categorize("comprobantePSE2026.pdf", "Departamento de Ejemplo") == "Impuestos"
    assert categorize("admin conjunto.pdf", "CONJ RESID") == "Administración"
    assert categorize("otra cosa.pdf", "ACME") == "Otros"


def test_report_input_filters_rows_without_amount(tmp_path: Path):
    rows = [
        {
            "issued_on": "2026-11-01",
            "total": "100.0",
            "currency": "COP",
            "counterparty": "ACME",
            "source": "agua.pdf",
        },
        {
            "issued_on": "2026-11-02",
            "total": "",
            "currency": "COP",
            "counterparty": "",
            "source": "cv.pdf",
        },
    ]
    path, currency = write_report_input(rows, tmp_path / "report_input.csv")

    assert currency == "COP"
    lines = path.read_text(encoding="utf-8-sig").strip().splitlines()
    assert len(lines) == 2  # header + one usable row


def test_report_input_fills_unknown_client(tmp_path: Path):
    rows = [
        {
            "issued_on": "2026-11-01",
            "total": "100.0",
            "currency": "COP",
            "counterparty": "",
            "source": "x.pdf",
        },
    ]
    path, _ = write_report_input(rows, tmp_path / "in.csv")
    with path.open(encoding="utf-8-sig") as handle:
        data = list(csv.DictReader(handle, delimiter=";"))
    assert data[0]["client"] == "Sin identificar"


def test_config_is_valid_toml(tmp_path: Path):
    path = write_config(tmp_path / "report.toml", "in.csv", "out.xlsx", "Titulo", "COP")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    assert data["columns"]["amount"] == "amount"
    assert data["data"]["source"] == "in.csv"
    assert data["report"]["currency"] == "COP"
