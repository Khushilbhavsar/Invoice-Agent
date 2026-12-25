"""Builds a correct invoice that each test can then break in one way."""

from datetime import date

from app.models import InvoiceFields

TODAY = date(2026, 12, 25)
SUPPLIER = "24AAACS0000A1ZM"
OTHER_SUPPLIER = "24AADCK0000C1ZN"
BUYER = "24AAFCV0000E1Z6"


def item(**changes) -> dict:
    """10 x Rs 1,000 = Rs 10,000, with 18% GST split into CGST and SGST."""
    values = {
        "description": "Steel bracket",
        "hsn": "7326",
        "quantity": "10",
        "unit_price": 100_000,
        "taxable_value": 1_000_000,
        "rate": 1800,
        "cgst": 90_000,
        "sgst": 90_000,
        "igst": 0,
    }
    return values | changes


def invoice(items: list[dict] | None = None, totals: dict | None = None, **changes):
    """Totals follow from the items unless a test sets them."""
    items = [item()] if items is None else items

    def add(name: str) -> int:
        return sum(row.get(name) or 0 for row in items)

    sums = {"taxable": add("taxable_value")}
    sums |= {name: add(name) for name in ("cgst", "sgst", "igst", "cess")}
    sums |= totals or {}
    extra = (sums.get("other_charges") or 0) + (sums.get("round_off") or 0)
    parts = ("taxable", "cgst", "sgst", "igst", "cess")
    sums.setdefault("grand_total", sum(sums[name] or 0 for name in parts) + extra)
    values = {
        "supplier": {"name": "Shree Metal Works", "gstin": SUPPLIER, "state_code": "24"},
        "buyer": {"name": "Vani Retail", "gstin": BUYER},
        "document_type": "tax_invoice",
        "invoice_number": "INV-001",
        "invoice_date": date(2026, 4, 10),
        "place_of_supply": "24",
        "reverse_charge": False,
        "items": items,
        "totals": sums,
    }
    return InvoiceFields.model_validate(values | changes)
