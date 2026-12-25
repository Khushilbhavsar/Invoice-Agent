"""The rules must find exactly the expected problems in every sample, no more and no fewer."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from app.checks.duplicates import EarlierInvoice, find_duplicates
from app.checks.file_check import check_file
from app.checks.gst_rules import check_invoice
from app.models import InvoiceFields
from tests.factory import TODAY

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
ANSWERS = {
    path.stem: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted((SAMPLES / "answers").glob("*.json"))
}


def saved(name: str) -> EarlierInvoice:
    answer = ANSWERS[name]
    return EarlierInvoice(name, answer["sha256"], InvoiceFields.model_validate(answer["fields"]))


def problems(name: str, earlier: list[str]) -> list[str]:
    invoice = saved(name)
    found = check_invoice(invoice.fields, today=TODAY)
    found += find_duplicates(invoice.file_hash, invoice.fields, [saved(other) for other in earlier])
    return [problem.code for problem in found]


def test_there_are_12_pdfs_and_1_png():
    files = [path.suffix for path in (SAMPLES / "files").iterdir()]
    assert (files.count(".pdf"), files.count(".png"), len(ANSWERS)) == (12, 1, 13)


@pytest.mark.parametrize("name", ANSWERS)
def test_expected_problems(name):
    first = ANSWERS[name]["load_first"]
    assert problems(name, [first] if first else []) == ANSWERS[name]["expected_problems"]


def test_loading_every_pdf_in_order_adds_no_accidental_duplicates():
    names = [name for name in ANSWERS if name != "03-photo"]
    for position, name in enumerate(names):
        assert problems(name, names[:position]) == ANSWERS[name]["expected_problems"], name


@pytest.mark.parametrize("name", ANSWERS)
def test_file_is_accepted_and_matches_its_answer(name):
    data = (SAMPLES / "files" / ANSWERS[name]["file"]).read_bytes()
    assert check_file(data).sha256 == ANSWERS[name]["sha256"] == sha256(data).hexdigest()
