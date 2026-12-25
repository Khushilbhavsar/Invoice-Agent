from datetime import date

import pytest

from app.agent.convert import PrintedInvoice, to_date, to_fields
from app.checks.gstin import find_state_code


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("05/09/2026", date(2026, 9, 5)),  # day first
        ("5-9-26", date(2026, 9, 5)),
        ("12.08.2026", date(2026, 8, 12)),
        ("12-Aug-2026", date(2026, 8, 12)),
        ("12th August, 2026", date(2026, 8, 12)),
        ("August 12, 2026", date(2026, 8, 12)),
        ("2026-08-12", date(2026, 8, 12)),
        ("31/02/2026", None),
        ("soon", None),
        (None, None),
    ],
)
def test_dates(text, expected):
    assert to_date(text) == expected


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Gujarat (24)", "24"),
        ("24-Gujarat", "24"),
        ("GUJARAT", "24"),
        ("7", "07"),
        ("Jammu & Kashmir", "01"),
        ("Dadra and Nagar Haveli and Daman and Diu", "26"),
        ("Andhra Pradesh", "37"),
        ("Orissa", "21"),
        ("Atlantis", None),
        (None, None),
    ],
)
def test_states(text, code):
    assert find_state_code(text) == code


def printed(**changes) -> PrintedInvoice:
    row = dict.fromkeys(("description", "hsn", "discount", "igst", "cess"))
    row |= {"quantity": "10 Nos", "unit_price": "1,000.00", "taxable_value": "10,000.00"}
    row |= {"rate": "18%", "cgst": "900.00", "sgst": "9OO.00"}  # letters instead of zeros
    totals = dict.fromkeys(("taxable", "cgst", "sgst", "igst", "cess", "other_charges"))
    values = {
        "supplier": {"name": "A", "gstin": "24AAACS0000A1ZM", "state": "Gujarat"},
        "buyer": {"name": "B", "gstin": None},
        "document_type": "tax_invoice",
        "invoice_number": "1",
        "invoice_date": "12/08/2026",
        "place_of_supply": "Nowhere",
        "reverse_charge": None,
        "items": [row],
        "totals": totals | {"round_off": "-0.40", "grand_total": "₹11,800/-"},
        "unclear_fields": ["buyer.name", "supplier.state", "made.up", "items.7.rate"],
    }
    return PrintedInvoice.model_validate(values | changes)


def test_printed_text_becomes_exact_values():
    fields, _ = to_fields(printed())
    assert fields.items[0].unit_price == 100_000
    assert (fields.items[0].quantity, fields.items[0].rate) == ("10", 1800)
    assert (fields.totals.round_off, fields.totals.grand_total) == (-40, 1_180_000)
    assert fields.supplier.state_code == "24"


def test_unusable_text_is_left_empty_and_marked():
    fields, unclear = to_fields(printed())
    assert fields.items[0].sgst is None and fields.place_of_supply is None
    assert unclear == ["buyer.name", "supplier.state_code", "items.0.sgst", "place_of_supply"]
