"""Finds invoices that were probably entered before. Works on plain values, not the database."""

import re
from dataclasses import dataclass
from datetime import date

from app.models import InvoiceFields, Problem
from app.money import format_inr


@dataclass(frozen=True)
class EarlierInvoice:
    """The parts of a saved invoice that matter here. Rejected and failed ones are left out."""

    id: str
    file_hash: str
    fields: InvoiceFields


def financial_year(on: date | None) -> int | None:
    """The year in which the financial year (April to March) starts."""
    if on is None:
        return None
    return on.year if on.month >= 4 else on.year - 1


def clean_name(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def exact_number(number: str | None) -> str:
    return re.sub(r"\s", "", number or "").upper()


def loose_number(number: str | None) -> tuple[str, ...]:
    """Ignore punctuation and leading zeros: INV-001 and INV/1 both give ("INV", "1")."""
    parts = re.findall(r"[A-Z]+|\d+", (number or "").upper())
    return tuple((part.lstrip("0") or "0") if part.isdigit() else part for part in parts)


def same_supplier(a: InvoiceFields, b: InvoiceFields) -> bool:
    if a.supplier.gstin and b.supplier.gstin:
        return a.supplier.gstin.upper() == b.supplier.gstin.upper()
    name = clean_name(a.supplier.name)
    return bool(name) and name == clean_name(b.supplier.name)


def compare(file_hash: str, new: InvoiceFields, old: EarlierInvoice) -> Problem | None:
    """Return only the strongest match with one earlier invoice."""

    def problem(code: str, field: str, severity: str, reason: str) -> Problem:
        return Problem(
            code=code, field=field, severity=severity, reason=reason, related_invoice_id=old.id
        )

    if file_hash == old.file_hash:
        return problem("DUP_FILE", "file", "error", "This exact file was already uploaded.")

    before = old.fields
    if not same_supplier(new, before):
        return None

    number, old_number = new.invoice_number, before.invoice_number
    if number and old_number and new.invoice_date and before.invoice_date:
        year = financial_year(new.invoice_date)
        if year == financial_year(before.invoice_date):
            if exact_number(number) == exact_number(old_number):
                return problem(
                    "DUP_NUMBER",
                    "invoice_number",
                    "error",
                    f"Invoice {number} from this supplier is already saved for "
                    f"{year}-{(year + 1) % 100:02d}.",
                )
            if loose_number(number) and loose_number(number) == loose_number(old_number):
                return problem(
                    "DUP_SIMILAR_NUMBER",
                    "invoice_number",
                    "warning",
                    f"{number} is almost the same as {old_number}, which is already saved "
                    "for this supplier.",
                )

    total = new.totals.grand_total
    if (
        new.invoice_date
        and new.invoice_date == before.invoice_date
        and total is not None
        and total == before.totals.grand_total
        and exact_number(number) != exact_number(old_number)
    ):
        return problem(
            "DUP_LOOKALIKE",
            "totals.grand_total",
            "warning",
            f"Invoice {old_number or 'without a number'} from this supplier has the same date "
            f"and the same total of {format_inr(total)}.",
        )
    return None


def find_duplicates(
    file_hash: str, new: InvoiceFields, earlier: list[EarlierInvoice]
) -> list[Problem]:
    matches = (compare(file_hash, new, old) for old in earlier)
    return [match for match in matches if match]
