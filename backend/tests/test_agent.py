import asyncio

import pytest
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from app import samples
from app.agent.extract import ReadingFailed
from app.db import STEPS
from app.errors import AppError
from tests.conftest import TEST_DATABASE, FakeReader, codes

GOOD = samples.all_samples()["01-same-state"].fields
WRONG_TAX = samples.all_samples()["06-wrong-tax"].fields


def with_changes(fields, **changes) -> dict:
    return fields.model_dump(mode="json") | changes


async def refused(work) -> str:
    with pytest.raises(AppError) as caught:
        await work
    return caught.value.code


# --- Reading and pausing ---


async def test_every_sample_pauses_with_the_expected_problems(bench):
    for name, sample in samples.all_samples().items():
        if name == "03-photo":
            continue  # the same bill as 03
        invoice = await bench.db.get(await bench.add(name))
        assert invoice["status"] == "needs_review", name
        assert codes(invoice) == sample.expected_problems, name
    assert bench.reader.asked == []  # samples never use the AI


async def test_the_agent_really_pauses_in_langgraph(bench):
    invoice_id = await bench.add("01-same-state")
    saved = await bench.agent.graph.aget_state(bench.agent._config(invoice_id))
    assert saved.next == ("human_review",)
    assert len(saved.interrupts) == 1


async def test_steps_are_recorded(bench):
    invoice = await bench.db.get(await bench.add("01-same-state"))
    assert list(invoice["steps"]) == list(STEPS)
    *finished, review = invoice["steps"].values()
    assert all(step["status"] == "done" and step["message"] for step in finished)
    assert all(step["started_at"] <= step["finished_at"] for step in finished)
    assert review["status"] == "waiting"


async def test_good_reading_is_not_repeated(bench):
    bench.use(FakeReader(GOOD))
    invoice = await bench.db.get(await bench.add("01-same-state", "live"))
    assert bench.reader.asked == [[]]
    assert len(invoice["readings"]) == 1


async def test_misread_number_is_corrected_by_the_second_reading(bench):
    bench.use(FakeReader(WRONG_TAX, GOOD))
    invoice = await bench.db.get(await bench.add("01-same-state", "live"))
    assert bench.reader.asked == [[], ["items.0.cgst"]]
    assert codes(invoice) == []
    assert len(invoice["readings"]) == 2


async def test_real_mistake_is_read_only_twice_and_never_fixed(bench):
    bench.use(FakeReader(WRONG_TAX, WRONG_TAX))
    invoice = await bench.db.get(await bench.add("06-wrong-tax", "live"))
    assert len(bench.reader.asked) == 2
    assert codes(invoice) == ["TAX_MISMATCH"]
    assert invoice["fields"] == WRONG_TAX.model_dump(mode="json")


# --- Failing and retrying ---


async def test_failure_has_a_reason_and_can_be_retried(bench):
    bench.use(FakeReader(ReadingFailed("The AI service is busy right now."), GOOD))
    invoice_id = await bench.add("01-same-state", "live")
    invoice = await bench.db.get(invoice_id)
    assert (invoice["status"], invoice["error"]) == ("failed", "The AI service is busy right now.")
    assert invoice["steps"]["read_invoice"]["status"] == "failed"
    assert await refused(bench.agent.decide(invoice_id, {"action": "approve", "version": 2}))

    await bench.agent.retry(invoice_id)
    await bench.agent.wait_until_idle()
    invoice = await bench.db.get(invoice_id)
    assert (invoice["status"], invoice["error"]) == ("needs_review", None)
    assert await refused(bench.agent.retry(invoice_id)) == "NOT_FAILED"


async def test_unexpected_error_hides_the_details(bench):
    bench.use(FakeReader(ValueError("secret text from the invoice")))
    invoice = await bench.db.get(await bench.add("01-same-state", "live"))
    assert invoice["error"] == "Something went wrong in this step. Please retry."


async def test_retry_does_not_repeat_finished_steps(bench, monkeypatch):
    bench.use(FakeReader(GOOD))

    async def broken(invoice):
        raise ConnectionError

    with monkeypatch.context() as patch:
        patch.setattr(bench.db, "possible_duplicates", broken)
        invoice_id = await bench.add("01-same-state", "live")
    assert (await bench.db.get(invoice_id))["steps"]["check_duplicates"]["status"] == "failed"

    await bench.agent.retry(invoice_id)  # a second AI call would fail: there are no more readings
    await bench.agent.wait_until_idle()
    assert (await bench.db.get(invoice_id))["status"] == "needs_review"


async def test_invoice_cut_off_by_a_restart_can_be_retried(bench):
    invoice_id = await bench.add("01-same-state")
    await bench.db.invoices.update_one(
        {"_id": invoice_id},
        {"$set": {"status": "processing", "steps.check_gst.status": "running"}},
    )
    await bench.db.fail_interrupted()
    invoice = await bench.db.get(invoice_id)
    assert (invoice["status"], invoice["steps"]["check_gst"]["status"]) == ("failed", "failed")
    await bench.agent.retry(invoice_id)
    await bench.agent.wait_until_idle()
    assert (await bench.decide(invoice_id, "approve"))["status"] == "approved"


# --- Decisions ---


async def test_edit_checks_again_and_pauses_again(bench):
    invoice_id = await bench.add("06-wrong-tax")
    line = with_changes(WRONG_TAX.items[0], cgst=90_000, sgst=90_000)
    totals = with_changes(WRONG_TAX.totals, cgst=90_000, sgst=90_000, grand_total=1_180_000)
    fixed = with_changes(WRONG_TAX, items=[line], totals=totals)
    invoice = await bench.decide(invoice_id, "edit", fields=fixed)
    assert (invoice["status"], codes(invoice)) == ("needs_review", [])

    history = await bench.db.history(invoice_id)
    assert [entry["action"] for entry in history] == ["uploaded", "edited"]
    change = {"field": "items.0.cgst", "before": 95_000, "after": 90_000}
    assert history[1]["name"] == "Asha" and change in history[1]["changes"]

    assert (await bench.decide(invoice_id, "approve"))["status"] == "approved"


async def test_edit_without_changes_is_not_logged(bench):
    invoice_id = await bench.add("01-same-state")
    before = await bench.db.get(invoice_id)
    after = await bench.decide(invoice_id, "edit", fields=before["fields"])
    assert after["version"] == before["version"]
    assert len(await bench.db.history(invoice_id)) == 1


async def test_open_errors_need_a_reason(bench):
    invoice_id = await bench.add("06-wrong-tax")
    assert await refused(bench.decide(invoice_id, "approve")) == "REASON_REQUIRED"
    assert (await bench.db.get(invoice_id))["status"] == "needs_review"

    invoice = await bench.decide(invoice_id, "approve", reason="Supplier will send a credit note")
    assert (invoice["status"], invoice["decided_by"]) == ("approved", "Asha")
    assert (await bench.db.history(invoice_id))[-1]["reason"] == "Supplier will send a credit note"


async def test_warnings_do_not_need_a_reason(bench):
    invoice_id = await bench.add("09-old-rate")
    assert (await bench.decide(invoice_id, "approve"))["status"] == "approved"


async def test_reject_always_needs_a_reason(bench):
    invoice_id = await bench.add("01-same-state")
    assert await refused(bench.decide(invoice_id, "reject")) == "REASON_REQUIRED"
    invoice = await bench.decide(invoice_id, "reject", reason="Not our order")
    assert invoice["status"] == "rejected"
    assert await refused(bench.decide(invoice_id, "approve")) == "VERSION_CONFLICT"


async def test_paused_invoice_can_be_approved_after_a_restart(bench, mongodb_uri):
    invoice_id = await bench.add("01-same-state")
    with MongoClient(mongodb_uri) as new_client:  # nothing is shared with the first agent
        bench.checkpointer = MongoDBSaver(new_client, TEST_DATABASE)
        bench.use(FakeReader())
        await bench.db.fail_interrupted()
        assert (await bench.decide(invoice_id, "approve"))["status"] == "approved"


async def test_two_people_approving_at_once(bench):
    invoice_id = await bench.add("01-same-state")
    results = await asyncio.gather(
        *(bench.decide(invoice_id, "approve", name=name) for name in ("Asha", "Ravi")),
        return_exceptions=True,
    )
    refusals = [result for result in results if isinstance(result, AppError)]
    assert [error.code for error in refusals] == ["VERSION_CONFLICT"]
    actions = [entry["action"] for entry in await bench.db.history(invoice_id)]
    assert actions == ["uploaded", "approved"]


async def test_the_database_itself_refuses_a_second_decision(bench):
    # Even without the lock in InvoiceAgent, only one of these can succeed.
    invoice_id = await bench.add("01-same-state")
    version = (await bench.db.get(invoice_id))["version"]
    results = await asyncio.gather(
        *(bench.db.decide(invoice_id, version, "approved", n, None) for n in ("Asha", "Ravi"))
    )
    assert sorted(results) == [False, True]
    assert len(await bench.db.history(invoice_id)) == 2


async def test_decision_cut_off_halfway_can_be_made_again(bench, monkeypatch):
    invoice_id = await bench.add("01-same-state")

    async def broken(*args):
        raise ConnectionError

    with monkeypatch.context() as patch:
        patch.setattr(bench.db, "decide", broken)
        with pytest.raises(ConnectionError):
            await bench.decide(invoice_id, "approve")

    # The person now decides differently. The old decision must not come back.
    invoice = await bench.decide(invoice_id, "reject", reason="Changed my mind")
    assert invoice["status"] == "rejected"


# --- Duplicates ---


async def test_new_duplicate_is_shown_before_approval_even_with_a_reason(bench):
    first, second = await bench.add("06-wrong-tax"), await bench.add("06-wrong-tax")
    assert "DUP_FILE" not in codes(await bench.db.get(first))
    await bench.decide(second, "approve", reason="Checked by phone")

    work = bench.decide(first, "approve", reason="Checked by phone")
    assert await refused(work) == "NEW_PROBLEMS"
    assert "DUP_FILE" in codes(await bench.db.get(first))


async def test_rejected_invoice_is_not_a_duplicate(bench):
    first = await bench.add("01-same-state")
    await bench.decide(first, "reject", reason="Bad scan")
    assert codes(await bench.db.get(await bench.add("01-same-state"))) == []


async def test_duplicate_links_to_the_earlier_invoice(bench):
    first = await bench.add("02-other-state")
    invoice = await bench.db.get(await bench.add("12-similar-number"))
    assert invoice["problems"][0]["related_invoice_id"] == first
