"""Uploading, listing, reviewing and exporting invoices."""

import asyncio
import csv
import io
from datetime import date
from pathlib import PurePosixPath
from typing import Annotated

import pypdfium2 as pdfium
from fastapi import APIRouter, Path, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps

from app.checks.file_check import MAX_BYTES, pdfium_lock
from app.errors import AppError
from app.queries import PAGE_SIZE, Filters, PageFilters, every_match, list_page
from app.schemas import (
    ApproveRequest,
    AuditEntry,
    Created,
    EditRequest,
    InvoiceDetails,
    InvoicePage,
    RejectRequest,
    to_details,
    to_row,
)
from app.services import ServicesDep

router = APIRouter(prefix="/api/invoices", tags=["Invoices"])
InvoiceId = Annotated[str, Path(pattern="^[0-9a-f]{32}$")]


def _clean_file_name(name: str | None) -> str:
    """The name is only shown on screen, so keep the last part and drop control characters."""
    last = PurePosixPath((name or "").replace("\\", "/")).name
    return "".join(character for character in last if character.isprintable())[:150] or "invoice"


@router.post("", status_code=201)
async def upload(file: UploadFile, services: ServicesDep) -> Created:
    # Read one byte more than allowed. That is enough to know that a file is too large.
    data = await file.read(MAX_BYTES + 1)
    return Created(id=await services.upload(data, _clean_file_name(file.filename)))


@router.get("")
async def list_invoices(
    filters: Annotated[PageFilters, Query()], services: ServicesDep
) -> InvoicePage:
    rows, total = await list_page(services.db, filters)
    return InvoicePage(
        rows=[to_row(row) for row in rows], total=total, page=filters.page, page_size=PAGE_SIZE
    )


# --- CSV export. This path must stay above "/{invoice_id}", or "export.csv" is read as an ID. ---

COLUMNS = (
    "Supplier",
    "Supplier GSTIN",
    "Invoice number",
    "Invoice date",
    "Taxable value",
    "GST",
    "Grand total",
    "Status",
    "Errors",
    "Warnings",
    "Decided by",
    "Reason",
    "File",
)


def safe_cell(value) -> str:
    """Excel runs cells that start with these signs as formulas. A ' in front stops that."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def rupees(paise: int | None) -> str:
    """A plain number that Excel can add up. Only our own whole numbers get here."""
    if paise is None:
        return ""
    whole, rest = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{whole}.{rest:02d}"


def csv_cells(invoice: dict) -> list:
    row = to_row(invoice)
    fields = invoice["fields"] or {}
    texts = [
        row.supplier_name,
        (fields.get("supplier") or {}).get("gstin"),
        row.invoice_number,
        f"{row.invoice_date:%d/%m/%Y}" if row.invoice_date else "",
    ]
    ending = [row.status, row.errors, row.warnings, invoice.get("decided_by")]
    ending += [invoice.get("reason"), row.file_name]
    taxable = (fields.get("totals") or {}).get("taxable")
    amounts = [rupees(taxable), rupees(row.gst_total), rupees(row.grand_total)]
    return [*map(safe_cell, texts), *amounts, *map(safe_cell, ending)]


@router.get("/export.csv", response_class=StreamingResponse)
async def export_csv(filters: Annotated[Filters, Query()], services: ServicesDep):
    def line(cells) -> str:
        buffer = io.StringIO()
        csv.writer(buffer).writerow(cells)
        return buffer.getvalue()

    async def lines():
        # The invisible mark at the start tells Excel that the file is UTF-8.
        yield "\ufeff" + line(COLUMNS)
        async for invoice in every_match(services.db, filters):
            yield line(csv_cells(invoice))

    name = f"invoices-{date.today():%Y-%m-%d}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return StreamingResponse(lines(), media_type="text/csv; charset=utf-8", headers=headers)


# --- One invoice ---


@router.get("/{invoice_id}")
async def get_invoice(invoice_id: InvoiceId, services: ServicesDep) -> InvoiceDetails:
    return to_details(await services.invoice(invoice_id))


def draw_page(data: bytes, mime_type: str, number: int) -> bytes:
    if mime_type == "application/pdf":
        with pdfium_lock:
            # Everything PDFium made must also be freed inside the lock. Left to Python, that would
            # happen later, while another thread draws, and it can crash the server.
            document = pdfium.PdfDocument(data)
            page = document[number - 1]
            # Very large pages are drawn smaller, so they cannot use up the memory.
            bitmap = page.render(scale=min(2.0, 2400 / max(page.get_size())))
            image = bitmap.to_pil().copy()
            bitmap.close()
            page.close()
            document.close()
    else:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))  # turn phone photos upright
        image.thumbnail((2400, 2400))
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "PNG")
    return buffer.getvalue()


@router.get("/{invoice_id}/pages/{number}", response_class=Response)
async def get_page(
    invoice_id: InvoiceId, number: Annotated[int, Path(ge=1)], services: ServicesDep
):
    file = (await services.invoice(invoice_id))["file"]
    if number > file["pages"]:
        raise AppError(404, "NOT_FOUND", "This page does not exist.")
    try:
        data = await asyncio.to_thread((services.uploads / file["stored_name"]).read_bytes)
    except FileNotFoundError:
        raise AppError(404, "FILE_MISSING", "The invoice file is missing.") from None
    picture = await asyncio.to_thread(draw_page, data, file["mime_type"], number)
    # The file never changes, so the browser may keep the picture.
    headers = {"Cache-Control": "private, max-age=86400"}
    return Response(picture, media_type="image/png", headers=headers)


@router.get("/{invoice_id}/audit")
async def get_history(invoice_id: InvoiceId, services: ServicesDep) -> list[AuditEntry]:
    await services.invoice(invoice_id)
    return [AuditEntry.model_validate(entry) for entry in await services.db.history(invoice_id)]


@router.patch("/{invoice_id}")
async def edit(invoice_id: InvoiceId, body: EditRequest, services: ServicesDep) -> InvoiceDetails:
    decision = {"action": "edit", **body.model_dump(mode="json")}
    await services.agent.decide(invoice_id, decision)
    return to_details(await services.invoice(invoice_id))


@router.post("/{invoice_id}/approve")
async def approve(
    invoice_id: InvoiceId, body: ApproveRequest, services: ServicesDep
) -> InvoiceDetails:
    await services.agent.decide(invoice_id, {"action": "approve", **body.model_dump()})
    return to_details(await services.invoice(invoice_id))


@router.post("/{invoice_id}/reject")
async def reject(
    invoice_id: InvoiceId, body: RejectRequest, services: ServicesDep
) -> InvoiceDetails:
    await services.agent.decide(invoice_id, {"action": "reject", **body.model_dump()})
    return to_details(await services.invoice(invoice_id))


@router.post("/{invoice_id}/retry")
async def retry(invoice_id: InvoiceId, services: ServicesDep) -> InvoiceDetails:
    await services.agent.retry(invoice_id)
    return to_details(await services.invoice(invoice_id))
