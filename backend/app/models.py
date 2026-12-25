"""The shape of an invoice. The AI reader, the checks, the API and the database all use it."""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

# The upper limit keeps values inside MongoDB's 64-bit integers.
Paise = Annotated[int, Field(strict=True, ge=-(10**14), le=10**14)]
Rate = Annotated[int, Field(strict=True, ge=0, le=10_000)]  # hundredths of a percent
StateCode = Annotated[str, Field(pattern=r"^\d{2}$")]
ShortText = Annotated[str, Field(max_length=500)]


def _is_quantity(value: str) -> str:
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("Quantity must be a number") from None
    if not number.is_finite() or abs(number) > 10**9:
        raise ValueError("Quantity is out of range")
    return value


Quantity = Annotated[str, Field(max_length=30), AfterValidator(_is_quantity)]


def _tidy_gstin(value):
    """Spaces and small letters are only a printing style, so they are not mistakes."""
    return "".join(value.split()).upper() or None if isinstance(value, str) else value


Gstin = Annotated[ShortText | None, BeforeValidator(_tidy_gstin)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Supplier(StrictModel):
    name: ShortText | None = None
    gstin: Gstin = None
    state_code: StateCode | None = None


class Buyer(StrictModel):
    name: ShortText | None = None
    gstin: Gstin = None


class LineItem(StrictModel):
    description: ShortText | None = None
    hsn: ShortText | None = None
    quantity: Quantity | None = None
    unit_price: Paise | None = None
    discount: Paise | None = None
    taxable_value: Paise | None = None
    rate: Rate | None = None
    cgst: Paise | None = None
    sgst: Paise | None = None  # also used for UTGST
    igst: Paise | None = None
    cess: Paise | None = None


class Totals(StrictModel):
    taxable: Paise | None = None
    cgst: Paise | None = None
    sgst: Paise | None = None
    igst: Paise | None = None
    cess: Paise | None = None
    other_charges: Paise | None = None
    round_off: Paise | None = None
    grand_total: Paise | None = None


class InvoiceFields(StrictModel):
    """Missing values stay None. Nothing is ever guessed."""

    supplier: Supplier = Supplier()
    buyer: Buyer = Buyer()
    document_type: Literal["tax_invoice", "bill_of_supply", "other"] | None = None
    invoice_number: ShortText | None = None
    invoice_date: date | None = None
    place_of_supply: StateCode | None = None
    reverse_charge: bool | None = None
    items: Annotated[list[LineItem], Field(max_length=200)] = []
    totals: Totals = Totals()


class Problem(StrictModel):
    code: str
    field: str  # for example "supplier.gstin" or "items.0.cgst"
    severity: Literal["error", "warning"]
    reason: str
    related_invoice_id: str | None = None  # the earlier invoice, for duplicates
