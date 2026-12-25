"""Turns the text the AI copied from an invoice into exact values.

The AI returns every amount and date as printed text. Plain code converts it here, so the AI
never does any maths.
"""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.checks.gstin import find_state_code
from app.models import InvoiceFields
from app.money import to_paise, to_quantity, to_rate


class PrintedSupplier(BaseModel):
    name: str | None
    gstin: str | None
    state: str | None = Field(description="State name and code as printed")


class PrintedBuyer(BaseModel):
    name: str | None
    gstin: str | None


class PrintedItem(BaseModel):
    description: str | None
    hsn: str | None = Field(description="HSN or SAC code")
    quantity: str | None
    unit_price: str | None = Field(description="Price of one unit")
    discount: str | None = Field(description="Discount amount in rupees, not a percentage")
    taxable_value: str | None = Field(description="Value of the line before GST")
    rate: str | None = Field(
        description="Total GST rate in percent. If only CGST 9% and SGST 9% are printed, "
        "this is 18%"
    )
    cgst: str | None = Field(description="CGST amount in rupees printed on this line")
    sgst: str | None = Field(description="SGST or UTGST amount in rupees printed on this line")
    igst: str | None = Field(description="IGST amount in rupees printed on this line")
    cess: str | None = Field(description="Cess amount in rupees printed on this line")


class PrintedTotals(BaseModel):
    taxable: str | None = Field(description="Total before GST")
    cgst: str | None
    sgst: str | None = Field(description="Total SGST or UTGST")
    igst: str | None
    cess: str | None
    other_charges: str | None = Field(description="Freight, packing and similar charges")
    round_off: str | None = Field(description="Include the minus sign if there is one")
    grand_total: str | None


class PrintedInvoice(BaseModel):
    """What the AI returns: printed text only."""

    supplier: PrintedSupplier
    buyer: PrintedBuyer
    document_type: Literal["tax_invoice", "bill_of_supply", "other"] | None
    invoice_number: str | None
    invoice_date: str | None = Field(description="Exactly as printed")
    place_of_supply: str | None = Field(description="State name and code as printed")
    reverse_charge: bool | None = Field(description="null if the invoice does not mention it")
    items: list[PrintedItem]
    totals: PrintedTotals
    unclear_fields: list[str]


DATE_FORMATS = (
    "%d/%m/%Y",
    "%d/%m/%y",
    "%Y/%m/%d",
    "%d/%b/%Y",
    "%d/%b/%y",
    "%d/%B/%Y",
    "%b/%d/%Y",
    "%B/%d/%Y",
)


def to_date(text: str | None) -> date | None:
    """Indian invoices print the day first, so 05/09/2026 is 5 September."""
    if not text:
        return None
    parts = re.sub(r"(?i)(\d)(st|nd|rd|th)\b", r"\1", text.strip())
    parts = re.sub(r"[\s.,\-/]+", "/", parts).strip("/")
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(parts, pattern).date()
        except ValueError:
            continue
    return None


def _all_paths(fields: InvoiceFields) -> set[str]:
    paths = {"document_type", "invoice_number", "invoice_date", "place_of_supply"}
    paths |= {"reverse_charge", "supplier.name", "supplier.gstin", "supplier.state_code"}
    paths |= {"buyer.name", "buyer.gstin"}
    paths |= {f"totals.{name}" for name in type(fields.totals).model_fields}
    for index, item in enumerate(fields.items):
        paths |= {f"items.{index}.{name}" for name in type(item).model_fields}
    return paths


def to_fields(printed: PrintedInvoice) -> tuple[InvoiceFields, list[str]]:
    """Return the exact values, and the fields that a person should look at."""
    unreadable: list[str] = []

    def convert(path: str, text: str | None, converter):
        value = converter(text)
        if value is None and text and text.strip() not in ("-", "--"):
            unreadable.append(path)  # something is printed, but it is not a usable value
        return value

    def amounts(prefix: str, row: BaseModel, names: tuple[str, ...]) -> dict:
        return {name: convert(f"{prefix}.{name}", getattr(row, name), to_paise) for name in names}

    items = []
    for index, row in enumerate(printed.items):
        prefix = f"items.{index}"
        money = ("unit_price", "discount", "taxable_value", "cgst", "sgst", "igst", "cess")
        items.append(
            {
                "description": row.description,
                "hsn": row.hsn,
                "quantity": convert(f"{prefix}.quantity", row.quantity, to_quantity),
                "rate": convert(f"{prefix}.rate", row.rate, to_rate),
                **amounts(prefix, row, money),
            }
        )
    supplier, totals = printed.supplier, printed.totals
    fields = InvoiceFields.model_validate(
        {
            "supplier": {
                "name": supplier.name,
                "gstin": supplier.gstin,
                "state_code": convert("supplier.state_code", supplier.state, find_state_code),
            },
            "buyer": printed.buyer.model_dump(),
            "document_type": printed.document_type,
            "invoice_number": printed.invoice_number or None,
            "invoice_date": convert("invoice_date", printed.invoice_date, to_date),
            "place_of_supply": convert("place_of_supply", printed.place_of_supply, find_state_code),
            "reverse_charge": printed.reverse_charge,
            "items": items,
            "totals": amounts("totals", totals, tuple(type(totals).model_fields)),
        }
    )
    known = _all_paths(fields)
    unclear = [
        "supplier.state_code" if path == "supplier.state" else path
        for path in printed.unclear_fields
    ]
    return fields, [path for path in dict.fromkeys([*unclear, *unreadable]) if path in known]
