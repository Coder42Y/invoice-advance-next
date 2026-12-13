"""No external calls. These are independent, fictional input examples."""

import json
import pytest
from api.invoice_values import amount, currency, dates_from_terms, locate
from api.flexible import extract
from api.agents import ROOT
from api.rules import calc, masters
from api.source import match


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("€ 9.245,80", 9245.80),
        ("N$ 6,170.02", 6170.02),
        ("33,90 €", 33.90),
        ("4 000,00", 4000),
    ],
)
def test_money(raw, expected):
    assert amount(raw) == expected


def test_never_guess():
    with pytest.raises(ValueError):
        currency("$")
    with pytest.raises(ValueError):
        amount("14.00 18.00")
    assert currency("€") == "EUR"
    assert currency("£") == "GBP"
    fields = {"payment_terms_days": {"value": 30}}
    candidates = {"invoice_date": {"raw": "05/01/2025", "signals": {}}}
    dates_from_terms(fields, candidates)
    assert "invoice_date" not in fields
    candidates["due_date"] = {"raw": "05/31/2025", "signals": {}}
    dates_from_terms(fields, candidates)
    assert fields["invoice_date"]["value"] == "2025-05-01"


def test_adjacent_numeric_columns():
    line = {
        "text": "01003 4/15/2025 350.50",
        "words": [
            ("01003", [0, 0, 0.2, 0.1]),
            ("4/15/2025", [0.3, 0, 0.5, 0.1]),
            ("350.50", [0.6, 0, 0.9, 0.1]),
        ],
    }
    assert match(line, "01003") == [[0, 0, 0.2, 0.1]]
    assert not match(line, "50.50")
    assert not match(line, "350")
    assert locate([line], 99, "350.50") == (1, [[0.6, 0, 0.9, 0.1]])


def test_sparse_invoice_blocked(monkeypatch, tmp_path):
    import pymupdf

    path = tmp_path / "invoice.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), "Invoice GF-INV-5521")
        page.insert_text((60, 90), "Total: $240.00")
        pdf.save(path)
    response = {
        "id": "fixture",
        "data": {
            "fields": [
                {"key": "buyer", "line": None, "quote": ""},
                {"key": "invoice_no", "line": 1, "quote": "GF-INV-5521"},
                {"key": "currency", "line": 2, "quote": "$"},
                {"key": "stated_total", "line": 2, "quote": "$240.00"},
                {"key": "stated_subtotal", "line": 2, "quote": "$240.00"},
                {"key": "seller", "line": 1, "quote": "Invented Ltd"},
            ]
        },
    }
    monkeypatch.setattr("api.flexible.invoke", lambda *args: response)
    parsed = extract(path, {"doc_type": "INVOICE", "sha": "test"}, "local")
    assert parsed["fields"]["stated_total"]["value"] == 240
    assert {"seller", "buyer", "currency", "stated_subtotal", "lines"} <= parsed[
        "gaps"
    ].keys()
    docs = json.loads((ROOT / "recordings/cloud/IA-APP-26-1101.json").read_text())[
        "docs"
    ]
    docs[1] = parsed
    result = calc(docs, masters(), full=True)
    assert result["route"] == "DOCS_REQUESTED"
    assert result["advance_usd"] == 0 and not result["levels"]
    assert result["flags"][0]["rule"] == "EX02"
