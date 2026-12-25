"""Searching, filtering and adding up saved invoices."""

import re
from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.db import Database
from app.schemas import Status

PAGE_SIZE = 20
FLAGGED = {"status": "needs_review", "problems.severity": "error"}
SORT_FIELDS = {
    "created_at": "created_at",
    "invoice_date": "fields.invoice_date",
    "supplier": "supplier_key",
    "grand_total": "fields.totals.grand_total",
}
# Lists do not need the readings or the steps.
ROW_FIELDS = {"status": 1, "source": 1, "file.original_name": 1, "fields": 1, "gst_total": 1}
ROW_FIELDS |= {"problems": 1, "created_at": 1}


class Filters(BaseModel):
    """What the History screen can filter by. The list and the CSV export both use it."""

    model_config = ConfigDict(extra="forbid")

    search: Annotated[str, Field(max_length=100)] = ""
    status: Status | None = None
    date_from: date | None = None
    date_to: date | None = None
    flagged: bool = False
    sort: Literal["created_at", "invoice_date", "supplier", "grand_total"] = "created_at"
    order: Literal["asc", "desc"] = "desc"

    def query(self) -> dict:
        parts: list[dict] = []
        if text := self.search.strip():
            # re.escape makes signs such as * and ( ordinary letters in the search.
            pattern = {"$regex": re.escape(text), "$options": "i"}
            parts.append(
                {"$or": [{"fields.supplier.name": pattern}, {"fields.invoice_number": pattern}]}
            )
        if self.status:
            parts.append({"status": self.status})
        if self.flagged:
            parts.append(FLAGGED)
        # Dates are saved as "2026-08-12", which sorts and compares correctly as text.
        if self.date_from:
            parts.append({"fields.invoice_date": {"$gte": self.date_from.isoformat()}})
        if self.date_to:
            parts.append({"fields.invoice_date": {"$lte": self.date_to.isoformat()}})
        return {"$and": parts} if parts else {}

    def ordering(self) -> list[tuple[str, int]]:
        direction = 1 if self.order == "asc" else -1
        # The ID settles ties, so no invoice is shown on two pages.
        return [(SORT_FIELDS[self.sort], direction), ("_id", 1)]


class PageFilters(Filters):
    page: Annotated[int, Field(ge=1, le=10_000)] = 1


async def list_page(db: Database, filters: PageFilters) -> tuple[list[dict], int]:
    query = filters.query()
    cursor = db.invoices.find(query, ROW_FIELDS).sort(filters.ordering())
    rows = await cursor.skip((filters.page - 1) * PAGE_SIZE).limit(PAGE_SIZE).to_list()
    return rows, await db.invoices.count_documents(query)


def every_match(db: Database, filters: Filters) -> AsyncIterator[dict]:
    fields = ROW_FIELDS | {"decided_by": 1, "decided_at": 1, "reason": 1}
    return db.invoices.find(filters.query(), fields).sort(filters.ordering())


async def dashboard(db: Database) -> dict:
    """All dashboard numbers from one request to the database, so they always match each other."""
    approved = {"$match": {"status": "approved"}}
    cursor = await db.invoices.aggregate(
        [
            {
                "$facet": {
                    "total": [{"$count": "n"}],
                    "pending": [{"$match": {"status": "needs_review"}}, {"$count": "n"}],
                    "flagged": [{"$match": FLAGGED}, {"$count": "n"}],
                    "gst": [approved, {"$group": {"_id": None, "n": {"$sum": "$gst_total"}}}],
                    "months": [
                        approved,
                        {"$match": {"fields.invoice_date": {"$ne": None}}},
                        {
                            "$group": {
                                "_id": {"$substrBytes": ["$fields.invoice_date", 0, 7]},
                                "gst": {"$sum": "$gst_total"},
                            }
                        },
                        {"$sort": {"_id": -1}},
                        {"$limit": 12},
                        {"$sort": {"_id": 1}},
                    ],
                    "problems": [
                        {"$unwind": "$problems"},
                        # Count an invoice once, even if five of its lines have the same problem.
                        {"$group": {"_id": {"code": "$problems.code", "invoice": "$_id"}}},
                        {"$group": {"_id": "$_id.code", "count": {"$sum": 1}}},
                        {"$sort": {"count": -1, "_id": 1}},
                        {"$limit": 5},
                    ],
                    "recent": [
                        {"$sort": {"created_at": -1}},
                        {"$limit": 5},
                        {"$project": ROW_FIELDS},
                    ],
                }
            }
        ]
    )
    result = (await cursor.to_list())[0]

    def number(name: str) -> int:
        return result[name][0]["n"] if result[name] else 0

    return {
        "total_invoices": number("total"),
        "pending": number("pending"),
        "flagged": number("flagged"),
        "approved_gst": number("gst"),
        "gst_by_month": [{"month": row["_id"], "gst": row["gst"]} for row in result["months"]],
        "common_problems": [
            {"code": row["_id"], "count": row["count"]} for row in result["problems"]
        ],
        "recent": result["recent"],
    }
