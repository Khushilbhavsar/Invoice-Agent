"""Everything that reads or writes MongoDB."""

from datetime import UTC, datetime
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, ReturnDocument

from app.checks.duplicates import EarlierInvoice, clean_name
from app.checks.file_check import FileInfo
from app.models import InvoiceFields, Problem

# The agent steps, in the order the Upload screen shows them.
STEPS = (
    "check_file",
    "read_invoice",
    "self_check",
    "check_gst",
    "check_duplicates",
    "human_review",
)
CLOSED = ["rejected", "failed"]


def now() -> datetime:
    return datetime.now(UTC)


def gst_total(fields: InvoiceFields) -> int:
    """CGST + SGST + IGST in paise. Uses the item amounts if the totals do not print the tax."""
    taxes = ("cgst", "sgst", "igst")
    printed = [getattr(fields.totals, tax) for tax in taxes]
    if any(amount is not None for amount in printed):
        return sum(amount or 0 for amount in printed)
    return sum(getattr(item, tax) or 0 for item in fields.items for tax in taxes)


def _field_values(fields: InvoiceFields) -> dict:
    """The stored form of the fields, plus two values worked out from them for searching."""
    return {
        "fields": fields.model_dump(mode="json"),
        "supplier_key": clean_name(fields.supplier.name),
        "gst_total": gst_total(fields),
    }


class Database:
    def __init__(self, client: AsyncMongoClient, name: str):
        self.client = client
        self.name = name
        self.db = client[name]
        self.invoices = self.db["invoices"]
        self.audit_log = self.db["audit_log"]

    async def create_indexes(self) -> None:
        await self.invoices.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
        await self.invoices.create_index([("created_at", DESCENDING)])
        await self.invoices.create_index("fields.invoice_date")
        await self.invoices.create_index(
            [("fields.supplier.gstin", ASCENDING), ("fields.invoice_number", ASCENDING)]
        )
        await self.invoices.create_index("supplier_key")
        await self.invoices.create_index("file.sha256")
        await self.audit_log.create_index([("invoice_id", ASCENDING), ("time", ASCENDING)])

    # --- Reading ---

    async def get(self, invoice_id: str) -> dict | None:
        return await self.invoices.find_one({"_id": invoice_id})

    async def history(self, invoice_id: str) -> list[dict]:
        cursor = self.audit_log.find({"invoice_id": invoice_id}).sort("time", ASCENDING)
        return await cursor.to_list()

    async def possible_duplicates(self, invoice: dict) -> list[EarlierInvoice]:
        """Invoices from before this one that share its file or supplier.

        An approved invoice counts even if it was uploaded later. Otherwise, approving a copy
        first would let the original be approved as well.
        """
        fields = invoice["fields"] or {}
        same = [{"file.sha256": invoice["file"]["sha256"]}]
        if gstin := (fields.get("supplier") or {}).get("gstin"):
            same.append({"fields.supplier.gstin": gstin})
        if invoice.get("supplier_key"):
            same.append({"supplier_key": invoice["supplier_key"]})
        cursor = self.invoices.find(
            {
                "$and": [
                    {"_id": {"$ne": invoice["_id"]}, "status": {"$nin": CLOSED}},
                    {"$or": same},
                    {
                        "$or": [
                            {"created_at": {"$lt": invoice["created_at"]}},
                            {"status": "approved"},
                        ]
                    },
                ]
            },
            {"file.sha256": 1, "fields": 1},
        ).sort("created_at", ASCENDING)
        return [
            EarlierInvoice(
                id=found["_id"],
                file_hash=found["file"]["sha256"],
                fields=InvoiceFields.model_validate(found["fields"] or {}),
            )
            async for found in cursor
        ]

    # --- The agent's own progress ---

    async def add_invoice(
        self, stored_name: str, original_name: str, info: FileInfo, source: str
    ) -> dict:
        waiting = {"status": "waiting", "started_at": None, "finished_at": None, "message": None}
        invoice = {
            "_id": uuid4().hex,
            "status": "processing",
            "version": 1,
            "source": source,
            "file": {
                "stored_name": stored_name,
                "original_name": original_name,
                "mime_type": info.mime_type,
                "size": info.size,
                "pages": info.pages,
                "sha256": info.sha256,
            },
            "fields": None,
            "supplier_key": "",
            "gst_total": 0,
            "readings": [],
            "unclear_fields": [],
            "problems": [],
            "steps": {key: dict(waiting) for key in STEPS},
            "error": None,
            "created_at": now(),
            "updated_at": now(),
        }
        await self.invoices.insert_one(invoice)
        await self.audit_log.insert_one(self._audit(invoice["_id"], "uploaded"))
        return invoice

    async def set_step(self, invoice_id: str, key: str, status: str, message: str | None) -> None:
        changes = {
            f"steps.{key}.status": status,
            f"steps.{key}.message": message,
            f"steps.{key}.finished_at": now() if status in ("done", "failed") else None,
        }
        if status == "running":
            changes[f"steps.{key}.started_at"] = now()
        await self.invoices.update_one({"_id": invoice_id}, {"$set": changes})

    async def save_reading(
        self, invoice_id: str, fields: InvoiceFields, unclear_fields: list[str]
    ) -> None:
        values = _field_values(fields) | {"unclear_fields": unclear_fields, "updated_at": now()}
        await self.invoices.update_one(
            {"_id": invoice_id}, {"$set": values, "$push": {"readings": values["fields"]}}
        )

    async def save_problems(self, invoice_id: str, problems: list[Problem]) -> None:
        """Save new check results. The version only goes up if something really changed."""
        values = [problem.model_dump() for problem in problems]
        await self.invoices.update_one(
            {"_id": invoice_id, "problems": {"$ne": values}},
            {"$set": {"problems": values, "updated_at": now()}, "$inc": {"version": 1}},
        )

    async def mark_ready(self, invoice_id: str) -> None:
        """The agent has paused and is waiting for a person."""
        await self.invoices.update_one(
            {"_id": invoice_id, "status": "processing"},
            {"$set": {"status": "needs_review", "error": None, "updated_at": now()}},
        )

    async def mark_failed(self, invoice_id: str, reason: str) -> None:
        await self.invoices.update_one(
            {"_id": invoice_id},
            {
                "$set": {"status": "failed", "error": reason, "updated_at": now()},
                "$inc": {"version": 1},
            },
        )

    async def start_retry(self, invoice_id: str) -> bool:
        """Move a failed invoice back to processing. False if it was not failed."""
        invoice = await self.invoices.find_one_and_update(
            {"_id": invoice_id, "status": "failed"},
            {
                "$set": {"status": "processing", "error": None, "updated_at": now()},
                "$inc": {"version": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        if invoice is None:
            return False
        for key, step in invoice["steps"].items():
            if step["status"] == "failed":
                await self.set_step(invoice_id, key, "waiting", None)
        await self.audit_log.insert_one(self._audit(invoice_id, "retried"))
        return True

    async def fail_interrupted(self) -> None:
        """After a restart, nothing is running, so half-read invoices need a Retry button."""
        async for invoice in self.invoices.find({"status": "processing"}, {"steps": 1}):
            for key, step in invoice["steps"].items():
                if step["status"] == "running":
                    await self.set_step(invoice["_id"], key, "failed", "The server stopped.")
            await self.mark_failed(
                invoice["_id"], "The server stopped while reading this invoice. Please retry."
            )

    # --- Decisions by a person ---
    # Each one is a single update that checks the status and the version, so two people cannot
    # change the same invoice at once. The audit entry is saved with it, or neither is saved.

    async def save_edit(
        self,
        invoice_id: str,
        version: int,
        name: str,
        fields: InvoiceFields,
        unclear_fields: list[str],
        changes: list[dict],
    ) -> bool:
        values = _field_values(fields) | {"unclear_fields": unclear_fields}
        audit = self._audit(invoice_id, "edited", name, None, changes)
        return await self._change(invoice_id, version, values, audit)

    async def decide(
        self,
        invoice_id: str,
        version: int,
        status: str,
        name: str,
        reason: str | None,
        problems: list[Problem] | None = None,
    ) -> bool:
        values = {"status": status, "decided_by": name, "decided_at": now(), "reason": reason}
        if problems is not None:
            values["problems"] = [problem.model_dump() for problem in problems]
        change = {"field": "status", "before": "needs_review", "after": status}
        audit = self._audit(invoice_id, status, name, reason, [change])
        return await self._change(invoice_id, version, values, audit)

    async def _change(self, invoice_id: str, version: int, values: dict, audit: dict) -> bool:
        async def work(session) -> bool:
            result = await self.invoices.update_one(
                {"_id": invoice_id, "status": "needs_review", "version": version},
                {"$set": values | {"updated_at": now()}, "$inc": {"version": 1}},
                session=session,
            )
            if result.matched_count == 0:
                return False
            await self.audit_log.insert_one(audit, session=session)
            return True

        async with self.client.start_session() as session:
            return await session.with_transaction(work)

    @staticmethod
    def _audit(
        invoice_id: str,
        action: str,
        name: str | None = None,
        reason: str | None = None,
        changes: list[dict] | None = None,
    ) -> dict:
        return {
            "_id": uuid4().hex,
            "invoice_id": invoice_id,
            "action": action,
            "name": name,
            "reason": reason,
            "changes": changes or [],
            "time": now(),
        }
