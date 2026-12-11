from datetime import date

import pytest

from factura_extract.models import DocKind
from factura_extract.rules import (
    find_counterparty,
    find_currency,
    find_date,
    find_kind,
    find_reference,
    find_total,
    infer_total,
    parse_amount,
    parse_date,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("123,456.78", 123456.78),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("123.456", 123456.0),
        ("987.654", 987654.0),
        ("0.00", 0.0),
        ("(200,00)", -200.0),
        ("$ 1.234.567", 1234567.0),
        ("sin numeros", None),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("14/05/25", date(2025, 5, 14)),
        ("14/05/2025", date(2025, 5, 14)),
        ("2025/04/02", date(2025, 4, 2)),
        ("9/10/25", date(2025, 10, 9)),
        ("14 de mayo de 2025", date(2025, 5, 14)),
        ("1 de marzo de 2024", date(2024, 3, 1)),
        ("no es una fecha", None),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_find_date_uses_reading_order():
    text = "Impreso 01/02/2025\nFecha de pago 05/03/2025"
    assert find_date(text) == date(2025, 2, 1)


def test_zero_amount_never_wins():
    text = "Valor de la transaccion $ 0\nValor $ 250.000"
    assert find_total(text) == 250000.0


def test_total_label_beats_valor():
    text = "Valor $ 5.000\nTOTAL: 123,456.78\nIva: 0.00"
    assert find_total(text) == 123456.78


def test_total_on_next_line():
    text = "ID Transaccion Valor transaccion:\n123456789 $654.321"
    assert find_total(text) == 654321.0


def test_copyright_line_is_ignored():
    text = "Copia 2024\n(c) 2024 Todos los derechos reservados"
    assert find_total(text) is None


def test_long_ids_are_not_amounts():
    text = "Total\n123456789012345678"
    assert find_total(text) is None


def test_bare_number_next_to_formatted_amount_is_an_id():
    text = "ESTADO FACTURA NO VALOR TRANSACCION\nAPROBADA 12345678 $45.000"
    assert find_total(text) == 45000.0


def test_summary_line_beats_table_header():
    text = "SALDO TOTAL A PAGAR\n2025 PREDIAL $ 987.654.321 $ 2.500.000\nTOTALES $ 2.500.000\n"
    assert find_total(text) == 2500000.0


def test_total_is_inferred_when_only_one_currency_amount():
    text = "Consumo gas 4M3\n$25.500,00\nCosto $0,00"
    assert infer_total(text) == 25500.0


def test_inference_refuses_two_different_amounts():
    text = "$25.500,00\nSaldo anterior $ 111.111"
    assert infer_total(text) is None


def test_mdy_date():
    assert parse_date("07/23/2025") == date(2025, 7, 23)


def test_abbreviated_month():
    assert parse_date("23 Nov 2025 15:04") == date(2025, 11, 23)
    assert parse_date("08 Oct. 2025") == date(2025, 10, 8)


def test_reference_needs_a_digit():
    text = "ID Transaccion Valor transaccion:\n123456789"
    assert find_reference(text) == "123456789"


def test_kind_detection():
    assert find_kind("FACTURA ELECTRONICA") is DocKind.INVOICE
    assert find_kind("Comprobante de pago") is DocKind.RECEIPT
    assert find_kind("cualquier cosa") is DocKind.UNKNOWN


def test_currency_needs_markers():
    assert find_currency("Total 100 €") == "EUR"
    assert find_currency("NIT 123 Total $ 100") == "COP"
    assert find_currency("Total $ 100") is None


def test_counterparty_uses_next_line_when_label_line_has_no_value():
    text = "Comercio Referencia 1\nFerreteria Central 192.0.2.10\nFecha Referencia 2\n"
    assert find_counterparty(text).name == "Ferreteria Central"


def test_counterparty_skips_field_labels_and_links():
    text = (
        "Razón Social\n1234567890\nTeléfono\nhttps://www.example.com/x\nEmpresa\nCONJUNTO EJEMPLO\n"
    )
    assert find_counterparty(text).name == "CONJUNTO EJEMPLO"


def test_counterparty_keeps_long_name_with_address():
    text = "Empresa\nCONJUNTO EJEMPLO MZ 12 CALLE 10 NO 1 A 01\n12\nNIT 900123456"
    assert find_counterparty(text).name == "CONJUNTO EJEMPLO MZ 12 CALLE 10 NO 1 A 01"


def test_counterparty_rejects_heading_and_sentence():
    assert find_counterparty("Empresa\nSERVICIOS\nNIT 900123456").name is None
    sentence = "beneficiario: s, ya sean mayores o menores de edad, con la finalidad"
    assert find_counterparty(sentence).name is None
