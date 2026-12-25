"""The shape of every API request and reply."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.db import STEPS
from app.models import InvoiceFields, Problem, StrictModel

Status = Literal["processing", "needs_review", "approved", "rejected", "failed"]


def _printable(value: str) -> str:
    if not all(character.isprintable() for character in value.replace("\n", " ")):
        raise ValueError("Contains characters that are not allowed")
    return value


PersonName = Annotated[str, Field(min_length=1, max_length=80), AfterValidator(_printable)]
Reason = Annotated[str, Field(min_length=3, max_length=500), AfterValidator(_printable)]


# --- Requests ---


class EditRequest(StrictModel):
    version: int
    name: PersonName
    fields: InvoiceFields


class ApproveRequest(StrictModel):
    version: int
    name: PersonName
    reason: Reason | None = None


class RejectRequest(StrictModel):
    version: int
    name: PersonName
    reason: Reason


# --- Replies ---


class Created(BaseModel):
    id: str


class Step(BaseModel):
    key: str
    status: Literal["waiting", "running", "done", "failed"]
    message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class FileDetails(BaseModel):
    original_name: str
    mime_type: str
    size: int
    pages: int


class InvoiceRow(BaseModel):
    """One line in a list."""

    id: str
    status: Status
    source: Literal["live", "sample"]
    file_name: str
    supplier_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    grand_total: int | None
    gst_total: int
    errors: int
    warnings: int
    created_at: datetime


class InvoiceDetails(BaseModel):
    id: str
    status: Status
    version: int
    source: Literal["live", "sample"]
    file: FileDetails
    fields: InvoiceFields | None
    unclear_fields: list[str]
    problems: list[Problem]
    steps: list[Step]
    error: str | None
    read_twice: bool
    decided_by: str | None
    decided_at: datetime | None
    reason: str | None
    created_at: datetime


class InvoicePage(BaseModel):
    rows: list[InvoiceRow]
    total: int
    page: int
    page_size: int


class Change(BaseModel):
    field: str
    before: str | int | bool | None
    after: str | int | bool | None


class AuditEntry(BaseModel):
    action: Literal["uploaded", "retried", "edited", "approved", "rejected"]
    name: str | None
    reason: str | None
    changes: list[Change]
    time: datetime


class MonthGst(BaseModel):
    month: str  # for example "2026-08"
    gst: int


class ProblemCount(BaseModel):
    code: str
    count: int


class DashboardNumbers(BaseModel):
    total_invoices: int
    pending: int
    flagged: int
    approved_gst: int
    gst_by_month: list[MonthGst]
    common_problems: list[ProblemCount]
    recent: list[InvoiceRow]


class SampleDetails(BaseModel):
    name: str
    title: str
    expected_problems: list[str]


class Health(BaseModel):
    server: Literal["ok"]
    database: Literal["ok", "unreachable"]
    ai: Literal["configured", "sample_mode"]
    model: str


# --- From database documents to replies ---


def to_row(invoice: dict) -> InvoiceRow:
    fields = invoice.get("fields") or {}
    severities = [problem["severity"] for problem in invoice["problems"]]
    return InvoiceRow(
        id=invoice["_id"],
        status=invoice["status"],
        source=invoice["source"],
        file_name=invoice["file"]["original_name"],
        supplier_name=(fields.get("supplier") or {}).get("name"),
        invoice_number=fields.get("invoice_number"),
        invoice_date=fields.get("invoice_date"),
        grand_total=(fields.get("totals") or {}).get("grand_total"),
        gst_total=invoice["gst_total"],
        errors=severities.count("error"),
        warnings=severities.count("warning"),
        created_at=invoice["created_at"],
    )


def to_details(invoice: dict) -> InvoiceDetails:
    return InvoiceDetails(
        id=invoice["_id"],
        steps=[Step(key=key, **invoice["steps"][key]) for key in STEPS],
        read_twice=len(invoice["readings"]) > 1,
        decided_by=invoice.get("decided_by"),
        decided_at=invoice.get("decided_at"),
        reason=invoice.get("reason"),
        **{
            key: invoice[key]
            for key in (
                "status",
                "version",
                "source",
                "file",
                "fields",
                "unclear_fields",
                "problems",
                "error",
                "created_at",
            )
        },
    )
