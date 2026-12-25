from datetime import date

import pytest

from app.checks.duplicates import EarlierInvoice, financial_year, find_duplicates
from tests.factory import OTHER_SUPPLIER, invoice


def find(new, old, new_hash="new", old_hash="old"):
    return find_duplicates(new_hash, new, [EarlierInvoice("first", old_hash, old)])


def codes(*args, **kwargs):
    return [problem.code for problem in find(*args, **kwargs)]


def other_total(**changes):
    """Same supplier, but a different amount, so it is not a lookalike."""
    return invoice(totals={"other_charges": 50_000}, **changes)


def no_gstin(name):
    return {"name": name, "gstin": None, "state_code": "24"}


def test_same_file_gives_only_the_strongest_match():
    problem = find(invoice(), invoice(), "same", "same")
    assert [p.code for p in problem] == ["DUP_FILE"]
    assert problem[0].related_invoice_id == "first"


def test_same_number():
    assert codes(invoice(), invoice()) == ["DUP_NUMBER"]
    assert codes(invoice(invoice_number="inv-001"), other_total()) == ["DUP_NUMBER"]


@pytest.mark.parametrize(
    ("number", "similar"),
    [("INV/1", True), ("INV001", True), ("INV-010", False), ("INV-002", False), ("BIL-001", False)],
)
def test_similar_number(number, similar):
    expected = ["DUP_SIMILAR_NUMBER"] if similar else []
    assert codes(invoice(invoice_number=number), other_total()) == expected


def test_digits_do_not_run_together():
    assert codes(invoice(invoice_number="1-23"), other_total(invoice_number="12-3")) == []


def test_lookalike():
    assert codes(invoice(invoice_number="XYZ-9"), invoice()) == ["DUP_LOOKALIKE"]
    different_day = invoice(invoice_number="XYZ-9", invoice_date=date(2026, 4, 11))
    assert codes(different_day, invoice()) == []


def test_financial_year_changes_on_1_april():
    assert financial_year(date(2026, 3, 31)) == 2025
    assert financial_year(date(2026, 4, 1)) == 2026


def test_same_number_in_another_financial_year_is_fine():
    march, april = date(2026, 3, 31), date(2026, 4, 1)
    assert codes(invoice(invoice_date=april), invoice(invoice_date=march)) == []
    assert codes(invoice(invoice_date=march), invoice(invoice_date=date(2025, 4, 1))) == [
        "DUP_NUMBER"
    ]


def test_different_supplier():
    other = {"name": "Shree Metal Works", "gstin": OTHER_SUPPLIER, "state_code": "24"}
    assert codes(invoice(supplier=other), invoice()) == []


def test_supplier_name_is_used_without_a_gstin():
    new = invoice(supplier=no_gstin("SHREE METAL-WORKS."))
    assert codes(new, invoice()) == ["DUP_NUMBER"]
    assert codes(invoice(supplier=no_gstin("Another Shop")), invoice()) == []
    assert codes(invoice(supplier=no_gstin(None)), invoice(supplier=no_gstin(None))) == []


def test_each_earlier_invoice_gets_one_problem():
    earlier = [EarlierInvoice("a", "x", invoice()), EarlierInvoice("b", "new", invoice())]
    found = find_duplicates("new", invoice(), earlier)
    assert [(p.related_invoice_id, p.code) for p in found] == [
        ("a", "DUP_NUMBER"),
        ("b", "DUP_FILE"),
    ]
