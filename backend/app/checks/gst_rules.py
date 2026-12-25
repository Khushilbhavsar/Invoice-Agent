"""The GST rules. Each rule is a small function that takes an invoice and returns its problems.

When one mistake would trigger several rules, only the main cause is reported. Those cases are
marked with "Main cause" below. A Chartered Accountant must review these rules before real use.
"""

import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from app.checks import gstin as gstin_check
from app.checks.gst_rates import standard_rates
from app.models import InvoiceFields, LineItem, Problem
from app.money import format_inr, format_rate, round_half_up

ITEM_TOLERANCE = 5  # paise
TOTAL_TOLERANCE = 100  # paise, so Rs 1

Found = list[Problem]


def _error(code: str, field: str, reason: str) -> Problem:
    return Problem(code=code, field=field, severity="error", reason=reason)


def _warning(code: str, field: str, reason: str) -> Problem:
    return Problem(code=code, field=field, severity="warning", reason=reason)


# --- Small helpers -----------------------------------------------------------------------------


def _has_item_tax(item: LineItem) -> bool:
    """True if the invoice prints a tax amount on this line."""
    return any(amount is not None for amount in (item.cgst, item.sgst, item.igst))


def _item_tax(item: LineItem) -> int:
    return (item.cgst or 0) + (item.sgst or 0) + (item.igst or 0)


def _tax_only_in_totals(invoice: InvoiceFields) -> bool:
    """Many small bills print the tax once at the bottom and not on each line."""
    return not any(_has_item_tax(item) for item in invoice.items)


def _charged(invoice: InvoiceFields, *taxes: str) -> bool:
    """True if any of the named taxes is charged anywhere on the invoice."""
    rows = [*invoice.items, invoice.totals]
    return any(getattr(row, tax) for row in rows for tax in taxes)


def _charges_gst(invoice: InvoiceFields) -> bool:
    return _charged(invoice, "cgst", "sgst", "igst")


def _supplier_state(invoice: InvoiceFields) -> str | None:
    number = invoice.supplier.gstin
    if number and gstin_check.has_valid_format(number):
        return number[:2]
    return invoice.supplier.state_code


def _expected_taxable(item: LineItem) -> int | None:
    if item.quantity is None or item.unit_price is None:
        return None
    return round_half_up(Decimal(item.quantity) * item.unit_price) - (item.discount or 0)


def _tax_on(amount: int, rate: int) -> int:
    return round_half_up(Decimal(amount) * rate / 10_000)


def _is_mixed(row) -> bool:
    return bool(row.igst and (row.cgst or row.sgst))


def _is_unequal(row, tolerance: int) -> bool:
    return abs((row.cgst or 0) - (row.sgst or 0)) > tolerance


# --- Rules for every document ------------------------------------------------------------------


def gstin_format(invoice: InvoiceFields, today: date) -> Found:
    return [
        _error(
            "GSTIN_FORMAT",
            f"{who}.gstin",
            f"{number} is not a valid GSTIN. It needs 15 characters: a state code, a PAN, "
            "and three more characters.",
        )
        for who, number in (("supplier", invoice.supplier.gstin), ("buyer", invoice.buyer.gstin))
        if number and not gstin_check.has_valid_format(number)
    ]


def gstin_checksum(invoice: InvoiceFields, today: date) -> Found:
    return [
        _error(
            "GSTIN_CHECKSUM",
            f"{who}.gstin",
            f"The last character of {number} should be {gstin_check.check_digit(number[:14])}, "
            f"not {number[14]}. One of its characters is probably wrong.",
        )
        for who, number in (("supplier", invoice.supplier.gstin), ("buyer", invoice.buyer.gstin))
        # Main cause: a badly formed GSTIN is reported by gstin_format instead.
        if number
        and gstin_check.has_valid_format(number)
        and not gstin_check.has_valid_check_digit(number)
    ]


def gstin_missing(invoice: InvoiceFields, today: date) -> Found:
    if invoice.supplier.gstin or not _charges_gst(invoice):
        return []
    reason = "GST is charged, but the supplier's GSTIN is missing."
    return [_error("GSTIN_MISSING", "supplier.gstin", reason)]


def invoice_number_missing(invoice: InvoiceFields, today: date) -> Found:
    if invoice.invoice_number:
        return []
    return [_error("INVOICE_NUMBER_MISSING", "invoice_number", "The invoice number is missing.")]


def invoice_number_format(invoice: InvoiceFields, today: date) -> Found:
    number = invoice.invoice_number
    if not number:
        return []
    if len(number) > 16:
        reason = f"The invoice number has {len(number)} characters. GST allows up to 16."
    elif not re.fullmatch(r"[A-Za-z0-9/-]+", number):
        reason = "The invoice number should only have letters, digits, - and /."
    else:
        return []
    return [_warning("INVOICE_NUMBER_FORMAT", "invoice_number", reason)]


def invoice_date_invalid(invoice: InvoiceFields, today: date) -> Found:
    on = invoice.invoice_date
    if on is None:
        reason = "The invoice date is missing."
    elif on > today:
        reason = f"The invoice date {on:%d/%m/%Y} is in the future."
    else:
        return []
    return [_error("INVOICE_DATE_INVALID", "invoice_date", reason)]


def line_total_mismatch(invoice: InvoiceFields, today: date) -> Found:
    found = []
    for index, item in enumerate(invoice.items):
        expected = _expected_taxable(item)
        if expected is None or item.taxable_value is None:
            continue
        if abs(expected - item.taxable_value) > ITEM_TOLERANCE:
            discount = f" less {format_inr(item.discount)} discount" if item.discount else ""
            found.append(
                _error(
                    "LINE_TOTAL_MISMATCH",
                    f"items.{index}.taxable_value",
                    f"{item.quantity} x {format_inr(item.unit_price)}{discount} is "
                    f"{format_inr(expected)}, but the invoice says "
                    f"{format_inr(item.taxable_value)}.",
                )
            )
    return found


def total_mismatch(invoice: InvoiceFields, today: date) -> Found:
    totals, items = invoice.totals, invoice.items
    if totals.grand_total is None:
        return [_error("TOTAL_MISMATCH", "totals.grand_total", "The grand total is missing.")]

    # Add up each column from the items. A column with a blank line cannot be added up.
    def column(name: str) -> int | None:
        values = [getattr(item, name) for item in items]
        return sum(values) if values and None not in values else None

    from_items = {"taxable": column("taxable_value"), "cess": column("cess")}
    if not _tax_only_in_totals(invoice):
        for tax in ("cgst", "sgst", "igst"):
            from_items[tax] = sum(getattr(item, tax) or 0 for item in items)

    found = []
    labels = {"taxable": "taxable values", "cess": "cess amounts"}
    for name, added in from_items.items():
        printed = getattr(totals, name)
        if added is None or printed is None or abs(added - printed) <= TOTAL_TOLERANCE:
            continue
        label = labels.get(name, f"{name.upper()} amounts")
        found.append(
            _error(
                "TOTAL_MISMATCH",
                f"totals.{name}",
                f"The {label} of the items add up to {format_inr(added)}, but the invoice "
                f"says {format_inr(printed)}.",
            )
        )

    def add_up(prefer_items: bool) -> int:
        total = (totals.other_charges or 0) + (totals.round_off or 0)
        for name in ("taxable", "cgst", "sgst", "igst", "cess"):
            printed, added = getattr(totals, name), from_items.get(name)
            first, second = (added, printed) if prefer_items else (printed, added)
            total += first if first is not None else (second or 0)
        return total

    # Main cause: if the total agrees with either the items or the printed sub-totals, then the
    # sub-total reported above is the only mistake.
    from_totals = add_up(prefer_items=False)
    if all(
        abs(added - totals.grand_total) > TOTAL_TOLERANCE
        for added in (from_totals, add_up(prefer_items=True))
    ):
        found.append(
            _error(
                "TOTAL_MISMATCH",
                "totals.grand_total",
                f"The amounts add up to {format_inr(from_totals)}, but the invoice says "
                f"{format_inr(totals.grand_total)}.",
            )
        )
    return found


def hsn_format(invoice: InvoiceFields, today: date) -> Found:
    found = []
    for index, item in enumerate(invoice.items):
        code = re.sub(r"\s", "", item.hsn or "")
        if not code:
            reason = "The HSN/SAC code is missing."
        elif not re.fullmatch(r"\d{4,8}", code):
            reason = f"The HSN/SAC code {item.hsn} should be 4 to 8 digits."
        else:
            continue
        found.append(_warning("HSN_FORMAT", f"items.{index}.hsn", reason))
    return found


# --- Tax rules. A bill of supply has no GST, so these are skipped for it. ----------------------


def tax_types_mixed(invoice: InvoiceFields, today: date) -> Found:
    reason = "IGST is charged together with CGST/SGST. A sale has one or the other, never both."
    if _tax_only_in_totals(invoice):
        if _is_mixed(invoice.totals):
            return [_error("TAX_TYPES_MIXED", "totals.igst", reason)]
        return []
    return [
        _error("TAX_TYPES_MIXED", f"items.{index}.igst", reason)
        for index, item in enumerate(invoice.items)
        if _is_mixed(item)
    ]


def cgst_sgst_unequal(invoice: InvoiceFields, today: date) -> Found:
    if _tax_only_in_totals(invoice):
        rows, tolerance = [("totals", invoice.totals)], TOTAL_TOLERANCE
    else:
        rows = [(f"items.{index}", item) for index, item in enumerate(invoice.items)]
        tolerance = ITEM_TOLERANCE
    return [
        _error(
            "CGST_SGST_UNEQUAL",
            f"{field}.sgst",
            f"CGST is {format_inr(row.cgst or 0)} but SGST is {format_inr(row.sgst or 0)}. "
            "They must be the same.",
        )
        for field, row in rows
        # Main cause: mixed taxes are reported by tax_types_mixed instead.
        if not _is_mixed(row) and _is_unequal(row, tolerance)
    ]


def tax_mismatch(invoice: InvoiceFields, today: date) -> Found:
    if invoice.reverse_charge and not _charges_gst(invoice):
        return []  # the buyer pays this tax, so nothing is charged here
    if _tax_only_in_totals(invoice):
        return _tax_mismatch_in_totals(invoice)

    found = []
    for index, item in enumerate(invoice.items):
        if item.taxable_value is None or item.rate is None or not _has_item_tax(item):
            continue
        # Main cause: these are reported by their own rules.
        if _is_mixed(item) or _is_unequal(item, ITEM_TOLERANCE):
            continue
        charged = _item_tax(item)
        expected = _tax_on(item.taxable_value, item.rate)
        if abs(charged - expected) <= ITEM_TOLERANCE:
            continue
        # Main cause: the tax is right for quantity x price, so only the taxable value is wrong.
        right_value = _expected_taxable(item)
        if (
            right_value is not None
            and abs(right_value - item.taxable_value) > ITEM_TOLERANCE
            and abs(charged - _tax_on(right_value, item.rate)) <= ITEM_TOLERANCE
        ):
            continue
        found.append(
            _error(
                "TAX_MISMATCH",
                f"items.{index}.{'igst' if item.igst else 'cgst'}",
                f"{format_rate(item.rate)} of {format_inr(item.taxable_value)} is "
                f"{format_inr(expected)}, but the invoice says {format_inr(charged)}.",
            )
        )
    return found


def _tax_mismatch_in_totals(invoice: InvoiceFields) -> Found:
    totals = invoice.totals
    if not invoice.items or any(i.taxable_value is None or i.rate is None for i in invoice.items):
        return []
    if all(tax is None for tax in (totals.cgst, totals.sgst, totals.igst)):
        return []
    if _is_mixed(totals) or _is_unequal(totals, TOTAL_TOLERANCE):
        return []
    charged = _item_tax(totals)
    expected = sum(_tax_on(item.taxable_value, item.rate) for item in invoice.items)
    if abs(charged - expected) <= TOTAL_TOLERANCE:
        return []
    return [
        _error(
            "TAX_MISMATCH",
            f"totals.{'igst' if totals.igst else 'cgst'}",
            f"The GST on the items should be {format_inr(expected)}, but the invoice says "
            f"{format_inr(charged)}.",
        )
    ]


def place_of_supply_missing(invoice: InvoiceFields, today: date) -> Found:
    if invoice.place_of_supply:
        return []
    reason = "The place of supply is missing, so the type of GST could not be checked."
    return [_warning("PLACE_OF_SUPPLY_MISSING", "place_of_supply", reason)]


def wrong_tax_type(invoice: InvoiceFields, today: date) -> Found:
    seller, place = _supplier_state(invoice), invoice.place_of_supply
    if not seller or not place or seller == place or not _charged(invoice, "cgst", "sgst"):
        return []
    if tax_types_mixed(invoice, today):
        return []  # Main cause: reported by tax_types_mixed.
    return [
        _error(
            "WRONG_TAX_TYPE",
            "place_of_supply",
            f"This is a sale from {gstin_check.state_name(seller)} to "
            f"{gstin_check.state_name(place)}, so it should have IGST, not CGST and SGST.",
        )
    ]


def igst_same_state(invoice: InvoiceFields, today: date) -> Found:
    seller, place = _supplier_state(invoice), invoice.place_of_supply
    if not seller or seller != place or not _charged(invoice, "igst"):
        return []
    if tax_types_mixed(invoice, today):
        return []  # Main cause: reported by tax_types_mixed.
    return [
        _warning(
            "IGST_SAME_STATE",
            "place_of_supply",
            f"IGST is charged on a sale inside {gstin_check.state_name(place)}. This is only "
            "right for special cases such as a sale to an SEZ.",
        )
    ]


def rate_not_standard(invoice: InvoiceFields, today: date) -> Found:
    on = invoice.invoice_date
    if on is None:
        return []
    return [
        _warning(
            "RATE_NOT_STANDARD",
            f"items.{index}.rate",
            f"{format_rate(item.rate)} was not a standard GST rate on {on:%d/%m/%Y}.",
        )
        for index, item in enumerate(invoice.items)
        if item.rate is not None and item.rate not in standard_rates(on, item.hsn)
    ]


def reverse_charge_tax(invoice: InvoiceFields, today: date) -> Found:
    if not invoice.reverse_charge or not _charges_gst(invoice):
        return []
    reason = "This is a reverse-charge bill, so the buyer pays the GST and it should not be here."
    return [_warning("REVERSE_CHARGE_TAX", "reverse_charge", reason)]


# --- Running them ------------------------------------------------------------------------------

Rule = Callable[[InvoiceFields, date], Found]

GENERAL_RULES: tuple[Rule, ...] = (
    gstin_format,
    gstin_checksum,
    gstin_missing,
    invoice_number_missing,
    invoice_number_format,
    invoice_date_invalid,
    line_total_mismatch,
    total_mismatch,
    hsn_format,
)
TAX_RULES: tuple[Rule, ...] = (
    tax_types_mixed,
    cgst_sgst_unequal,
    tax_mismatch,
    place_of_supply_missing,
    wrong_tax_type,
    igst_same_state,
    rate_not_standard,
    reverse_charge_tax,
)


def _missing_for_tax_check(invoice: InvoiceFields) -> list[str]:
    """Without these values the tax cannot be checked, and that must never pass silently."""
    if invoice.document_type == "bill_of_supply" or not _charges_gst(invoice):
        return []
    return [
        f"items.{index}.{name}"
        for index, item in enumerate(invoice.items)
        for name in ("taxable_value", "rate")
        if getattr(item, name) is None
    ]


def field_unclear(invoice: InvoiceFields, unclear_fields: list[str], found: Found) -> Found:
    """Warn about fields that could not be read, unless another rule already covers the field."""
    covered = {problem.field for problem in found}
    fields = [*unclear_fields, *_missing_for_tax_check(invoice)]
    return [
        _warning("FIELD_UNCLEAR", field, "This could not be read clearly. Please check it.")
        for field in dict.fromkeys(fields)
        if field not in covered
    ]


def check_invoice(
    invoice: InvoiceFields, unclear_fields: list[str] | None = None, today: date | None = None
) -> Found:
    today = today or date.today()
    rules = GENERAL_RULES
    if invoice.document_type != "bill_of_supply":
        rules += TAX_RULES
    found = [problem for rule in rules for problem in rule(invoice, today)]
    found += field_unclear(invoice, unclear_fields or [], found)
    return sorted(found, key=lambda problem: problem.severity != "error")
