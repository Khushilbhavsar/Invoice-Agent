from datetime import date, timedelta

import pytest

from app.checks.gst_rules import check_invoice
from tests.factory import TODAY, invoice, item


def codes(fields, unclear=None) -> list[str]:
    return [problem.code for problem in check_invoice(fields, unclear, today=TODAY)]


def only(fields, unclear=None):
    """The single problem on this invoice."""
    problems = check_invoice(fields, unclear, today=TODAY)
    assert len(problems) == 1, problems
    return problems[0]


def igst_item(**changes) -> dict:
    return item(cgst=0, sgst=0, igst=180_000) | changes


def supplier(**changes) -> dict:
    return {"name": "Shree Metal Works", "gstin": "24AAACS0000A1ZM", "state_code": "24"} | changes


# --- Correct invoices ---


def test_correct_same_state_invoice():
    assert codes(invoice()) == []


def test_correct_other_state_invoice():
    assert codes(invoice([igst_item()], place_of_supply="27")) == []


def test_correct_invoice_with_several_rates_discount_cess_and_charges():
    items = [
        item(),
        item(rate=500, cgst=25_000, sgst=25_000),
        item(discount=50_000, taxable_value=950_000, cgst=85_500, sgst=85_500, cess=1_000),
    ]
    assert codes(invoice(items, totals={"other_charges": 2_500, "round_off": -40})) == []


def test_correct_when_tax_is_only_printed_in_the_totals():
    lines = [item(cgst=None, sgst=None, igst=None)]
    assert codes(invoice(lines, totals={"cgst": 90_000, "sgst": 90_000, "igst": None})) == []


# --- GSTIN ---


def test_gstin_format():
    problem = only(invoice(supplier=supplier(gstin="24AAACS0000")))
    assert (problem.code, problem.field) == ("GSTIN_FORMAT", "supplier.gstin")


def test_gstin_checksum_names_the_right_character():
    problem = only(invoice(supplier=supplier(gstin="24AAACS0000A1ZK")))
    assert problem.code == "GSTIN_CHECKSUM"
    assert "should be M, not K" in problem.reason


def test_buyer_gstin_is_checked_too():
    problem = only(invoice(buyer={"name": "Vani Retail", "gstin": "24AAFCV0000E1Z7"}))
    assert (problem.code, problem.field) == ("GSTIN_CHECKSUM", "buyer.gstin")


def test_gstin_with_spaces_or_small_letters_is_accepted():
    assert codes(invoice(supplier=supplier(gstin="24aaacs 0000 a1zm"))) == []


def test_gstin_missing_only_matters_when_gst_is_charged():
    assert only(invoice(supplier=supplier(gstin=None))).code == "GSTIN_MISSING"
    no_gst = item(rate=0, cgst=0, sgst=0)
    assert codes(invoice([no_gst], supplier=supplier(gstin=None))) == []


# --- Number and date ---


def test_invoice_number_missing():
    assert only(invoice(invoice_number=None)).code == "INVOICE_NUMBER_MISSING"


@pytest.mark.parametrize(
    ("number", "ok"),
    [("A" * 16, True), ("A" * 17, False), ("GST/25-26/001", True), ("INV#1", False)],
)
def test_invoice_number_format(number, ok):
    assert codes(invoice(invoice_number=number)) == ([] if ok else ["INVOICE_NUMBER_FORMAT"])


@pytest.mark.parametrize(
    ("on", "ok"), [(TODAY, True), (TODAY + timedelta(days=1), False), (None, False)]
)
def test_invoice_date(on, ok):
    assert codes(invoice(invoice_date=on)) == ([] if ok else ["INVOICE_DATE_INVALID"])


# --- Amounts, including the exact rounding limits ---


@pytest.mark.parametrize(("extra", "ok"), [(5, True), (-5, True), (6, False), (-6, False)])
def test_line_total_allows_5_paise(extra, ok):
    # At 0% the tax stays right, so only the line total is tested.
    line = item(taxable_value=1_000_000 + extra, rate=0, cgst=0, sgst=0)
    assert codes(invoice([line])) == ([] if ok else ["LINE_TOTAL_MISMATCH"])


def test_line_total_with_fractional_quantity():
    line = item(quantity="2.5", unit_price=19_999, taxable_value=49_998, cgst=4_500, sgst=4_500)
    assert codes(invoice([line])) == []  # 2.5 x 199.99 = 499.975


@pytest.mark.parametrize(("extra", "ok"), [(5, True), (6, False)])
def test_tax_allows_5_paise_per_item(extra, ok):
    line = igst_item(igst=180_000 + extra)
    expected = [] if ok else ["TAX_MISMATCH"]
    assert codes(invoice([line], place_of_supply="27")) == expected


def test_tax_mismatch_uses_the_real_numbers():
    problem = only(invoice([item(cgst=95_000, sgst=95_000)]))
    assert (problem.code, problem.field) == ("TAX_MISMATCH", "items.0.cgst")
    assert problem.reason == "18% of ₹10,000.00 is ₹1,800.00, but the invoice says ₹1,900.00."


@pytest.mark.parametrize(("extra", "ok"), [(100, True), (-100, True), (101, False), (-101, False)])
def test_total_allows_1_rupee(extra, ok):
    fields = invoice(totals={"grand_total": 1_180_000 + extra})
    assert codes(fields) == ([] if ok else ["TOTAL_MISMATCH"])


def test_wrong_tax_only_in_totals():
    lines = [item(cgst=None, sgst=None, igst=None)]
    problem = only(invoice(lines, totals={"cgst": 95_000, "sgst": 95_000, "igst": None}))
    assert (problem.code, problem.field) == ("TAX_MISMATCH", "totals.cgst")


def test_missing_grand_total():
    assert only(invoice(totals={"grand_total": None})).field == "totals.grand_total"


def test_reverse_charge_without_tax_is_correct():
    line = item(cgst=0, sgst=0)
    assert codes(invoice([line], reverse_charge=True)) == []


# --- One mistake gives one problem ---


def test_wrong_sub_total_is_not_also_a_wrong_grand_total():
    # The printed taxable value is wrong, but the grand total is right for the items.
    fields = invoice(totals={"taxable": 1_100_000, "grand_total": 1_180_000})
    assert only(fields).field == "totals.taxable"
    # The grand total copies the mistake.
    fields = invoice(totals={"taxable": 1_100_000, "grand_total": 1_280_000})
    assert only(fields).field == "totals.taxable"


def test_two_separate_mistakes_in_the_totals_are_both_shown():
    fields = invoice(totals={"taxable": 1_100_000, "grand_total": 9_900_000})
    assert codes(fields) == ["TOTAL_MISMATCH", "TOTAL_MISMATCH"]


def test_wrong_taxable_value_does_not_also_blame_the_tax():
    assert only(invoice([item(taxable_value=1_100_000)])).code == "LINE_TOTAL_MISMATCH"


def test_unequal_cgst_and_sgst():
    problem = only(invoice([item(cgst=90_000, sgst=80_000)]))
    assert problem.code == "CGST_SGST_UNEQUAL"
    assert codes(invoice([item(cgst=90_003, sgst=89_998)])) == []  # 5 paise apart
    assert codes(invoice([item(cgst=90_003, sgst=89_997)])) == ["CGST_SGST_UNEQUAL"]


def test_mixed_tax_types():
    fields = invoice([item(cgst=45_000, sgst=45_000, igst=90_000)], place_of_supply="27")
    assert only(fields).code == "TAX_TYPES_MIXED"


# --- State rules ---


def test_wrong_tax_type_for_another_state():
    problem = only(invoice(place_of_supply="27"))
    assert problem.code == "WRONG_TAX_TYPE"
    assert "from Gujarat to Maharashtra" in problem.reason


def test_igst_in_the_same_state_is_a_warning():
    problem = only(invoice([igst_item()]))
    assert (problem.code, problem.severity) == ("IGST_SAME_STATE", "warning")


def test_state_rules_use_place_of_supply_and_not_the_buyer():
    buyer = {"name": "Mumbai Retail", "gstin": "27AABCM0000B1ZJ"}
    assert codes(invoice(buyer=buyer, place_of_supply="24")) == []


def test_missing_place_of_supply_skips_the_state_rules():
    assert codes(invoice([igst_item()], place_of_supply=None)) == ["PLACE_OF_SUPPLY_MISSING"]


# --- Other warnings ---


@pytest.mark.parametrize(("on", "ok"), [(date(2025, 9, 21), True), (date(2025, 9, 22), False)])
def test_rate_not_standard(on, ok):
    line = item(rate=1200, cgst=60_000, sgst=60_000)
    assert codes(invoice([line], invoice_date=on)) == ([] if ok else ["RATE_NOT_STANDARD"])


def test_reverse_charge_with_tax():
    assert only(invoice(reverse_charge=True)).code == "REVERSE_CHARGE_TAX"


@pytest.mark.parametrize(
    ("hsn", "ok"),
    [("7326", True), ("998314", True), ("732", False), (None, False), ("AB12", False)],
)
def test_hsn_format(hsn, ok):
    assert codes(invoice([item(hsn=hsn)])) == ([] if ok else ["HSN_FORMAT"])


def test_unclear_field_is_a_warning():
    problem = only(invoice(), unclear=["buyer.name", "buyer.name"])
    assert (problem.code, problem.field) == ("FIELD_UNCLEAR", "buyer.name")


def test_unclear_field_is_not_reported_twice():
    assert codes(invoice(invoice_number=None), ["invoice_number"]) == ["INVOICE_NUMBER_MISSING"]


def test_tax_that_cannot_be_checked_never_passes_silently():
    problem = only(invoice([item(rate=None)]))
    assert (problem.code, problem.field) == ("FIELD_UNCLEAR", "items.0.rate")


# --- Bill of supply ---


def test_bill_of_supply_skips_the_tax_rules():
    line = item(rate=None, cgst=None, sgst=None, igst=None)
    fields = invoice([line], document_type="bill_of_supply", place_of_supply=None)
    assert codes(fields) == []


def test_errors_come_before_warnings():
    problems = check_invoice(invoice([item(hsn=None)], invoice_number=None), today=TODAY)
    assert [problem.severity for problem in problems] == ["error", "warning"]
