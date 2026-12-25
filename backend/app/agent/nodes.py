"""The steps of the agent. graph.py decides the order in which they run."""

import asyncio
import functools
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypedDict

from langgraph.types import interrupt

from app import samples
from app.agent.extract import Reading, ReadingFailed
from app.checks.duplicates import find_duplicates
from app.checks.file_check import FileRejected, check_file
from app.checks.gst_rules import check_invoice
from app.db import Database
from app.models import InvoiceFields, Problem

log = logging.getLogger("invoice_agent.agent")

Reader = Callable[[bytes, str, list[str]], Awaitable[Reading]]

# If one of these is found, the AI may have misread a character, so it looks once more.
WORTH_READING_AGAIN = {
    "GSTIN_FORMAT",
    "GSTIN_CHECKSUM",
    "LINE_TOTAL_MISMATCH",
    "TAX_MISMATCH",
    "TOTAL_MISMATCH",
    "CGST_SGST_UNEQUAL",
}


class State(TypedDict, total=False):
    """What LangGraph saves between steps. The invoice itself lives in the database."""

    invoice_id: str
    times_read: int
    recheck_fields: list[str]
    gst_problems: list[dict]
    decision: dict  # what the person chose: action, version, name, reason, fields
    outcome: str  # "ok", or why the decision could not be carried out


class StepFailed(Exception):
    """A step failed and the reason is already saved on the invoice."""


def step(key: str):
    """Record a step's progress on the invoice, so the Upload screen can show it live.

    The step returns its changes to the state and a short message for the screen.
    """

    def decorate(work):
        @functools.wraps(work)
        async def run(self: "Nodes", state: State) -> dict:
            invoice_id = state["invoice_id"]
            await self.db.set_step(invoice_id, key, "running", None)
            try:
                changes, message = await work(self, state)
            except (ReadingFailed, FileRejected) as error:
                reason = str(error)
            except Exception as error:
                # Only the kind of error is logged, because its text may contain invoice details.
                log.error("Step %s failed: %s", key, type(error).__name__)
                reason = "Something went wrong in this step. Please retry."
            else:
                await self.db.set_step(invoice_id, key, "done", message)
                return changes
            await self.db.set_step(invoice_id, key, "failed", reason)
            await self.db.mark_failed(invoice_id, reason)
            raise StepFailed(reason)

        return run

    return decorate


def count(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def describe(problems: list[Problem], nothing: str) -> str:
    errors = sum(problem.severity == "error" for problem in problems)
    warnings = len(problems) - errors
    parts = [count(errors, "error")] if errors else []
    parts += [count(warnings, "warning")] if warnings else []
    return ", ".join(parts) + " found" if parts else nothing


def flatten(value, prefix: str = "") -> dict:
    """{"totals": {"cgst": 5}} -> {"totals.cgst": 5}, to list exactly which fields changed."""
    if isinstance(value, dict):
        pairs = value.items()
    elif isinstance(value, list):
        pairs = enumerate(value)
    else:
        return {prefix: value}
    flat = {}
    for key, inner in pairs:
        flat |= flatten(inner, f"{prefix}.{key}" if prefix else str(key))
    return flat


def list_changes(before: InvoiceFields, after: InvoiceFields) -> list[dict]:
    old, new = flatten(before.model_dump(mode="json")), flatten(after.model_dump(mode="json"))
    return [
        {"field": path, "before": old.get(path), "after": new.get(path)}
        for path in dict.fromkeys([*old, *new])
        if old.get(path) != new.get(path)
    ]


class Nodes:
    def __init__(self, db: Database, reader: Reader, uploads: Path):
        self.db = db
        self.reader = reader
        self.uploads = uploads

    async def _file(self, invoice: dict) -> bytes:
        return await asyncio.to_thread((self.uploads / invoice["file"]["stored_name"]).read_bytes)

    async def _duplicates(self, invoice: dict, fields: InvoiceFields) -> list[Problem]:
        earlier = await self.db.possible_duplicates(invoice)
        return find_duplicates(invoice["file"]["sha256"], fields, earlier)

    @step("check_file")
    async def check_file(self, state: State):
        invoice = await self.db.get(state["invoice_id"])
        info = await asyncio.to_thread(check_file, await self._file(invoice))
        if info.sha256 != invoice["file"]["sha256"]:
            raise FileRejected("FILE_CHANGED", "The saved file has changed. Upload it again.")
        kind = info.extension[1:].upper()
        return {}, f"{kind}, {count(info.pages, 'page')}, {max(1, info.size // 1024)} KB"

    @step("read_invoice")
    async def read_invoice(self, state: State):
        invoice = await self.db.get(state["invoice_id"])
        times_read = state.get("times_read", 0) + 1
        if invoice["source"] == "sample":
            sample = samples.find_by_hash(invoice["file"]["sha256"])
            reading = Reading(sample.fields, [])
        else:
            reading = await self.reader(
                await self._file(invoice),
                invoice["file"]["mime_type"],
                state.get("recheck_fields", []),
            )
        await self.db.save_reading(invoice["_id"], reading.fields, reading.unclear_fields)
        message = f"{count(len(reading.fields.items), 'item')} read"
        if invoice["source"] == "sample":
            message += " (saved result)"
        elif times_read > 1:
            message += " (second look)"
        return {"times_read": times_read}, message

    @step("self_check")
    async def self_check(self, state: State):
        """Ask for one more careful reading if the numbers do not agree with each other.

        This never fixes the invoice. If the second reading says the same, the GST rules report it.
        """
        invoice = await self.db.get(state["invoice_id"])
        problems = check_invoice(InvoiceFields.model_validate(invoice["fields"]))
        doubtful = [p.field for p in problems if p.code in WORTH_READING_AGAIN]
        if not doubtful:
            return {"recheck_fields": []}, "The numbers agree"
        # A saved sample result would be the same every time.
        if state["times_read"] == 1 and invoice["source"] != "sample":
            return {"recheck_fields": doubtful}, "Some numbers do not agree, so reading once more"
        return {"recheck_fields": []}, "Some numbers do not agree. See the GST check"

    @step("check_gst")
    async def check_gst(self, state: State):
        invoice = await self.db.get(state["invoice_id"])
        fields = InvoiceFields.model_validate(invoice["fields"])
        problems = check_invoice(fields, invoice["unclear_fields"])
        saved = [problem.model_dump() for problem in problems]
        return {"gst_problems": saved}, describe(problems, "No problems found")

    @step("check_duplicates")
    async def check_duplicates(self, state: State):
        invoice = await self.db.get(state["invoice_id"])
        found = await self._duplicates(invoice, InvoiceFields.model_validate(invoice["fields"]))
        gst = [Problem.model_validate(problem) for problem in state["gst_problems"]]
        await self.db.save_problems(invoice["_id"], errors_first([*found, *gst]))
        return {}, describe(found, "Not seen before")

    async def human_review(self, state: State) -> dict:
        """Pause here until a person decides.

        LangGraph runs this function again from the top when it continues, so nothing may be saved
        in it. The steps after it do the saving.
        """
        decision = interrupt({"invoice_id": state["invoice_id"]})
        return {"decision": decision, "outcome": ""}

    async def save_edit(self, state: State) -> dict:
        decision = state["decision"]
        invoice = await self.db.get(state["invoice_id"])
        before = InvoiceFields.model_validate(invoice["fields"])
        after = InvoiceFields.model_validate(decision["fields"])
        changes = list_changes(before, after)
        if not changes:
            return {"outcome": "ok"}
        # A field that a person has corrected is no longer unclear.
        changed = {change["field"] for change in changes}
        unclear = [path for path in invoice["unclear_fields"] if path not in changed]
        saved = await self.db.save_edit(
            invoice["_id"], decision["version"], decision["name"], after, unclear, changes
        )
        return {"outcome": "ok" if saved else "VERSION_CONFLICT"}

    async def finalize(self, state: State) -> dict:
        decision = state["decision"]
        invoice_id, reason = state["invoice_id"], decision.get("reason")
        if decision["action"] == "reject":
            if not reason:
                return {"outcome": "REASON_REQUIRED"}
            saved = await self.db.decide(
                invoice_id, decision["version"], "rejected", decision["name"], reason
            )
            return {"outcome": "ok" if saved else "VERSION_CONFLICT"}

        # Check everything again, because other invoices may have been saved in the meantime.
        invoice = await self.db.get(invoice_id)
        fields = InvoiceFields.model_validate(invoice["fields"])
        problems = errors_first(
            [
                *await self._duplicates(invoice, fields),
                *check_invoice(fields, invoice["unclear_fields"]),
            ]
        )
        seen = [Problem.model_validate(problem) for problem in invoice["problems"]]
        errors = [problem for problem in problems if problem.severity == "error"]
        if any(error not in seen for error in errors):
            # Even with a reason: the person has not seen this problem yet.
            await self.db.save_problems(invoice_id, problems)
            return {"outcome": "NEW_PROBLEMS"}
        if errors and not reason:
            return {"outcome": "REASON_REQUIRED"}
        saved = await self.db.decide(
            invoice_id, decision["version"], "approved", decision["name"], reason, problems
        )
        return {"outcome": "ok" if saved else "VERSION_CONFLICT"}


def errors_first(problems: list[Problem]) -> list[Problem]:
    return sorted(problems, key=lambda problem: problem.severity != "error")
