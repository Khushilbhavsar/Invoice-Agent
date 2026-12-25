"""Makes the sample invoices and their answer files.

Every company here is invented, and each page is marked SAMPLE. The PAN inside each GSTIN has the
number 0000, which is never given out. Run it again with:  python samples/make_samples.py
"""

import json
import shutil
import sys
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pypdfium2 as pdfium
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Table, TableStyle

from app.checks.gstin import state_name
from app.models import InvoiceFields
from app.money import format_inr, format_rate, round_half_up

HERE = Path(__file__).resolve().parent
FILES, ANSWERS = HERE / "files", HERE / "answers"
WIDTH, HEIGHT = A4
LEFT, RIGHT = 40, WIDTH - 40
GREY = colors.HexColor("#64748b")

SARVODEEP = {
    "name": "Sarvodeep Hardware Pvt Ltd",
    "gstin": "24AAACS0000A1ZM",
    "address": "Plot 12, Sample Industrial Estate, Rajkot",
    "layout": "modern",
}
KINNARI = {
    "name": "Kinnari Foods Pvt Ltd",
    "gstin": "24AADCK0000C1ZN",
    "address": "Shop 4, Sample Market Yard, Surat",
    "layout": "boxed",
}
MALHAR = {
    "name": "Malhar Components Pvt Ltd",
    "gstin": "27AABCM0000B1ZJ",
    "address": "Unit 7, Sample Tech Park, Pune",
    "layout": "modern",
}
BHOOMIKA = {
    "name": "Bhoomika Textiles Pvt Ltd",
    "gstin": "29AAECB0000D1ZJ",
    "address": "No. 21, Sample Textile Road, Bengaluru",
    "layout": "plain",
}
BUYER = {
    "name": "Vrundavan Stores Pvt Ltd",
    "gstin": "24AAFCV0000E1Z6",
    "address": "Ground Floor, Sample Plaza, Ahmedabad, Gujarat",
}


def line(description: str, hsn: str, quantity: str, price: str, rate: str) -> dict:
    return {
        "description": description,
        "hsn": hsn,
        "quantity": quantity,
        "unit_price": int(Decimal(price) * 100),
        "rate": int(Decimal(rate) * 100),
    }


BRACKETS = line("Steel shelf bracket 10 inch", "7326", "40", "85.00", "18")
HINGES = line("Brass door hinge 4 inch", "8302", "60", "42.50", "18")
SAMPLES = [
    {
        "name": "01-same-state",
        "title": "Correct bill, same state",
        "supplier": SARVODEEP,
        "number": "SH/26-27/0141",
        "date": date(2026, 8, 12),
        "items": [BRACKETS, HINGES],
        "problems": [],
    },
    {
        "name": "02-other-state",
        "title": "Correct bill, other state (IGST)",
        "supplier": MALHAR,
        "number": "MC-2026-118",
        "date": date(2026, 9, 5),
        "items": [
            line("LED driver module 24 W", "8504", "25", "310.00", "18"),
            line("Copper cable 2.5 sq mm, 90 m", "8544", "6", "1840.00", "18"),
        ],
        "problems": [],
    },
    {
        "name": "03-mixed-rates",
        "title": "Correct bill, 5% and 18%",
        "supplier": KINNARI,
        "number": "KF-0452",
        "date": date(2026, 10, 18),
        "items": [
            line("Assam tea leaves 1 kg", "0902", "20", "380.00", "5"),
            line("Roasted cashew 500 g", "2008", "15", "465.00", "5"),
            line("Steel storage container 5 L", "7323", "10", "549.00", "18"),
            line("Paper carry bag, pack of 100", "4819", "8", "210.00", "5"),
        ],
        "problems": [],
    },
    {
        "name": "04-rounded-total",
        "title": "Correct bill, rounded total",
        "supplier": BHOOMIKA,
        "number": "BT/0877",
        "date": date(2026, 11, 7),
        "items": [
            line("Cotton fabric, metres", "5208", "42.5", "163.40", "5"),
            line("Bed sheet, double", "6302", "12", "487.25", "5"),
        ],
        "round_total": True,
        "problems": [],
    },
    {
        "name": "05-bad-gstin",
        "title": "Wrong supplier GSTIN",
        "supplier": SARVODEEP | {"gstin": "24AAACS0000A1ZK"},
        "number": "SH/26-27/0186",
        "date": date(2026, 11, 21),
        "items": [line("Adjustable spanner 12 inch", "8204", "18", "365.00", "18")],
        "problems": ["GSTIN_CHECKSUM"],
    },
    {
        "name": "06-wrong-tax",
        "title": "Wrong GST amount",
        "supplier": KINNARI,
        "number": "KF-0419",
        "date": date(2026, 10, 3),
        "items": [
            line("Stainless steel serving tray", "7323", "20", "500.00", "18")
            | {"cgst": 95_000, "sgst": 95_000}
        ],
        "problems": ["TAX_MISMATCH"],
    },
    {
        "name": "07-wrong-total",
        "title": "Grand total does not add up",
        "supplier": MALHAR,
        "number": "MC-2026-164",
        "date": date(2026, 12, 2),
        "items": [
            line("Terminal block 12-way", "8536", "50", "96.00", "18"),
            line("Panel indicator lamp", "8531", "30", "74.00", "18"),
        ],
        "grand_total_error": 90_000,
        "problems": ["TOTAL_MISMATCH"],
    },
    {
        "name": "08-wrong-tax-type",
        "title": "CGST and SGST on an interstate sale",
        "supplier": BHOOMIKA,
        "number": "BT/0793",
        "date": date(2026, 9, 24),
        "items": [line("Cotton towel, large", "6302", "36", "225.00", "5")],
        "split_tax": True,
        "problems": ["WRONG_TAX_TYPE"],
    },
    {
        "name": "09-old-rate",
        "title": "12% after the rate change",
        "supplier": SARVODEEP,
        "number": "SH/25-26/0098",
        "date": date(2025, 10, 10),
        "items": [line("Wooden handle for tools", "4417", "80", "55.00", "12")],
        "problems": ["RATE_NOT_STANDARD"],
    },
    {
        "name": "10-no-number",
        "title": "No invoice number",
        "supplier": BHOOMIKA,
        "number": None,
        "date": date(2026, 11, 28),
        "items": [line("Table linen set", "6302", "15", "640.00", "5")],
        "problems": ["INVOICE_NUMBER_MISSING"],
    },
]


def fill_in(sample: dict) -> InvoiceFields:
    """Work out every printed amount, including the deliberate mistakes."""
    supplier = sample["supplier"]
    seller_state, place = supplier["gstin"][:2], BUYER["gstin"][:2]
    split = seller_state == place or sample.get("split_tax", False)
    taxes = ("cgst", "sgst") if split else ("igst",)
    tax_on_lines = supplier["layout"] != "plain"

    items, tax_totals = [], dict.fromkeys(taxes, 0)
    for source in sample["items"]:
        item = dict(source)
        item["taxable_value"] = round_half_up(Decimal(item["quantity"]) * item["unit_price"])
        for tax in taxes:
            part = Decimal(item["taxable_value"]) * item["rate"] / 10_000 / len(taxes)
            amount = item.setdefault(tax, round_half_up(part))
            tax_totals[tax] += amount
            if not tax_on_lines:
                del item[tax]
        items.append(item)

    totals = {"taxable": sum(item["taxable_value"] for item in items)} | tax_totals
    grand_total = sum(totals.values())
    if sample.get("round_total"):
        rounded = round_half_up(Decimal(grand_total) / 100) * 100
        totals["round_off"] = rounded - grand_total
        grand_total = rounded
    totals["grand_total"] = grand_total + sample.get("grand_total_error", 0)

    return InvoiceFields.model_validate(
        {
            "supplier": {
                "name": supplier["name"],
                "gstin": supplier["gstin"],
                "state_code": seller_state,
            },
            "buyer": {"name": BUYER["name"], "gstin": BUYER["gstin"]},
            "document_type": "tax_invoice",
            "invoice_number": sample["number"],
            "invoice_date": sample["date"],
            "place_of_supply": place,
            "reverse_charge": False,
            "items": items,
            "totals": totals,
        }
    )


# --- Drawing -----------------------------------------------------------------------------------


def amount(paise: int | None) -> str:
    # The built-in PDF fonts have no rupee sign.
    return "" if paise is None else format_inr(paise).replace("₹", "")


def place_text(code: str) -> str:
    return f"{state_name(code)} ({code})"


def draw_table(canvas: Canvas, rows, widths, top: float, style: list, x: float = LEFT) -> float:
    table = Table(rows, colWidths=widths)
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), *style]))
    _, height = table.wrapOn(canvas, WIDTH, HEIGHT)
    table.drawOn(canvas, x, top - height)
    return top - height


def item_rows(fields: InvoiceFields) -> tuple[list[list[str]], list[float]]:
    """The item table. Tax columns appear only if the invoice prints tax on each line."""
    taxes = [
        tax
        for tax in ("cgst", "sgst", "igst")
        if any(getattr(item, tax) is not None for item in fields.items)
    ]
    head = ["#", "Description", "HSN", "Qty", "Rate (Rs)", "Taxable (Rs)", "GST %"]
    rows = [head + [f"{tax.upper()} (Rs)" for tax in taxes]]
    for number, item in enumerate(fields.items, 1):
        rows.append(
            [
                str(number),
                item.description,
                item.hsn,
                item.quantity,
                amount(item.unit_price),
                amount(item.taxable_value),
                format_rate(item.rate),
                *(amount(getattr(item, tax)) for tax in taxes),
            ]
        )
    fixed = [20, 38, 36, 56, 66, 38] + [58] * len(taxes)
    description = RIGHT - LEFT - sum(fixed)
    return rows, [fixed[0], description, *fixed[1:]]


def total_rows(fields: InvoiceFields) -> list[list[str]]:
    totals = fields.totals
    rows = [["Taxable value", amount(totals.taxable)]]
    for tax in ("cgst", "sgst", "igst"):
        if getattr(totals, tax) is not None:
            rows.append([tax.upper(), amount(getattr(totals, tax))])
    if totals.round_off is not None:
        rows.append(["Round off", amount(totals.round_off)])
    return [*rows, ["Grand total (Rs)", amount(totals.grand_total)]]


def details(fields: InvoiceFields) -> list[list[str]]:
    rows = []
    if fields.invoice_number:
        rows.append(["Invoice No.", fields.invoice_number])
    return [
        *rows,
        ["Invoice Date", f"{fields.invoice_date:%d/%m/%Y}"],
        ["Place of Supply", place_text(fields.place_of_supply)],
        ["Reverse Charge", "No"],
    ]


def party_lines(party, address: str, state: str | None = None) -> list[str]:
    lines = [address, f"GSTIN: {party.gstin}"]
    return [*lines, f"State: {place_text(state)}"] if state else lines


def write_lines(canvas: Canvas, lines: list[str], x: float, y: float, size=9, gap=13) -> float:
    canvas.setFont("Helvetica", size)
    for text in lines:
        canvas.drawString(x, y, text)
        y -= gap
    return y


def mark_as_sample(canvas: Canvas) -> None:
    canvas.saveState()
    canvas.setFillColor(colors.HexColor("#eef2f6"))
    canvas.setFont("Helvetica-Bold", 96)
    canvas.translate(WIDTH / 2, HEIGHT / 2 - 60)
    canvas.rotate(35)
    canvas.drawCentredString(0, 0, "SAMPLE")
    canvas.restoreState()
    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(WIDTH / 2, 30, "SAMPLE - not a real invoice. All names are invented.")
    canvas.setFillColor(colors.black)


def draw_modern(canvas: Canvas, fields: InvoiceFields, address: str) -> None:
    accent = colors.HexColor("#1e3a5f")
    canvas.setFillColor(accent)
    canvas.rect(0, HEIGHT - 84, WIDTH, 84, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 17)
    canvas.drawString(LEFT, HEIGHT - 50, fields.supplier.name)
    canvas.setFont("Helvetica", 13)
    canvas.drawRightString(RIGHT, HEIGHT - 50, "TAX INVOICE")
    canvas.setFillColor(colors.black)

    write_lines(
        canvas,
        party_lines(fields.supplier, address, fields.supplier.state_code),
        LEFT,
        HEIGHT - 112,
    )
    plain = [("FONTSIZE", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 1)]
    bold = [("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold")]
    draw_table(canvas, details(fields), [84, 126], HEIGHT - 98, plain + bold, x=RIGHT - 210)

    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(LEFT, HEIGHT - 196, "BILL TO")
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(LEFT, HEIGHT - 212, fields.buyer.name)
    write_lines(canvas, party_lines(fields.buyer, BUYER["address"]), LEFT, HEIGHT - 226)

    rows, widths = item_rows(fields)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), accent),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    bottom = draw_table(canvas, rows, widths, HEIGHT - 262, style)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, accent),
    ]
    draw_table(canvas, total_rows(fields), [120, 90], bottom - 16, style, x=RIGHT - 210)


def draw_boxed(canvas: Canvas, fields: InvoiceFields, address: str) -> None:
    """Everything in ruled boxes, like the bills many accounting programs print."""
    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawCentredString(WIDTH / 2, HEIGHT - 50, "Tax Invoice")
    half = (RIGHT - LEFT) / 2
    seller = [fields.supplier.name]
    seller += party_lines(fields.supplier, address, fields.supplier.state_code)
    buyer = ["Buyer (Bill to)", fields.buyer.name, *party_lines(fields.buyer, BUYER["address"])]
    right = "\n\n".join(f"{label}:  {value}" for label, value in details(fields))
    grid = [("GRID", (0, 0), (-1, -1), 0.7, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 9)]
    top = draw_table(
        canvas,
        [["\n".join(seller), right], ["\n".join(buyer), ""]],
        [half, half],
        HEIGHT - 64,
        [*grid, ("SPAN", (1, 0), (1, 1)), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        + [("LEADING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)],
    )
    rows, widths = item_rows(fields)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
    ]
    top = draw_table(canvas, rows, widths, top, style)
    style = [*grid, ("ALIGN", (0, 0), (-1, -1), "RIGHT")]
    style.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
    top = draw_table(canvas, total_rows(fields), [RIGHT - LEFT - 100, 100], top, style)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(RIGHT, top - 40, f"For {fields.supplier.name}")
    canvas.drawRightString(RIGHT, top - 72, "Authorised Signatory")


def draw_plain(canvas: Canvas, fields: InvoiceFields, address: str) -> None:
    """A simple serif bill that prints GST only at the bottom, not on each line."""
    canvas.setFont("Times-Bold", 19)
    canvas.drawCentredString(WIDTH / 2, HEIGHT - 58, fields.supplier.name)
    canvas.setFont("Times-Roman", 10)
    canvas.drawCentredString(WIDTH / 2, HEIGHT - 74, address)
    state = place_text(fields.supplier.state_code)
    text = f"GSTIN: {fields.supplier.gstin}     State: {state}"
    canvas.drawCentredString(WIDTH / 2, HEIGHT - 88, text)
    canvas.line(LEFT, HEIGHT - 98, RIGHT, HEIGHT - 98)
    canvas.setFont("Times-Bold", 12)
    canvas.drawCentredString(WIDTH / 2, HEIGHT - 116, "TAX INVOICE")

    serif = [("FONTNAME", (0, 0), (-1, -1), "Times-Roman"), ("FONTSIZE", (0, 0), (-1, -1), 10)]
    tight = [("TOPPADDING", (0, 0), (-1, -1), 1), ("LEFTPADDING", (0, 0), (0, -1), 0)]
    buyer = [["To:"], [fields.buyer.name]]
    buyer += [[text] for text in party_lines(fields.buyer, BUYER["address"])]
    draw_table(canvas, buyer, [280], HEIGHT - 130, serif + tight)
    draw_table(canvas, details(fields), [90, 110], HEIGHT - 130, serif + tight, x=RIGHT - 200)

    rows, widths = item_rows(fields)
    style = [
        *serif,
        ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black),
    ]
    bottom = draw_table(canvas, rows, widths, HEIGHT - 214, style)
    style = [*serif, ("ALIGN", (1, 0), (1, -1), "RIGHT")]
    style.append(("FONTNAME", (0, -1), (-1, -1), "Times-Bold"))
    draw_table(canvas, total_rows(fields), [120, 90], bottom - 12, style, x=RIGHT - 210)


LAYOUTS = {"modern": draw_modern, "boxed": draw_boxed, "plain": draw_plain}


def draw_pdf(path: Path, fields: InvoiceFields, supplier: dict) -> None:
    # invariant=1 leaves out the time, so the file and its hash are the same on every run.
    canvas = Canvas(str(path), pagesize=A4, invariant=1)
    canvas.setTitle("Sample invoice")
    mark_as_sample(canvas)
    LAYOUTS[supplier["layout"]](canvas, fields, supplier["address"])
    canvas.save()


# --- Saving ------------------------------------------------------------------------------------


def save_answer(path: Path, title: str, fields: InvoiceFields, problems, load_first=None) -> None:
    answer = {
        "title": title,
        "file": path.name,
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "load_first": load_first,
        "expected_problems": problems,
        "fields": fields.model_dump(mode="json"),
    }
    text = json.dumps(answer, indent=2, ensure_ascii=False) + "\n"
    (ANSWERS / f"{path.stem}.json").write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    FILES.mkdir(exist_ok=True)
    ANSWERS.mkdir(exist_ok=True)
    made: dict[str, tuple[Path, InvoiceFields]] = {}
    for sample in SAMPLES:
        path, fields = FILES / f"{sample['name']}.pdf", fill_in(sample)
        draw_pdf(path, fields, sample["supplier"])
        save_answer(path, sample["title"], fields, sample["problems"])
        made[sample["name"]] = (path, fields)

    first, fields = made["01-same-state"]
    path = FILES / "11-same-file-again.pdf"
    shutil.copyfile(first, path)
    save_answer(path, "The same file as 01", fields, ["DUP_FILE"], first.stem)

    first, fields = made["02-other-state"]
    path = FILES / "12-similar-number.pdf"
    fields = fields.model_copy(update={"invoice_number": "MC/2026/118"})
    draw_pdf(path, fields, MALHAR)
    save_answer(path, "Almost the same number as 02", fields, ["DUP_SIMILAR_NUMBER"], first.stem)

    # A slightly crooked picture of 03, to test photos.
    first, fields = made["03-mixed-rates"]
    path = FILES / "03-photo.png"
    with pdfium.PdfDocument(first) as document:
        page = document[0].render(scale=2).to_pil().convert("RGB")
    page.rotate(1.5, expand=True, fillcolor="#d6d3cd").save(path, optimize=True)
    save_answer(path, "Photo of 03, slightly rotated", fields, [])

    print(f"Made {len(list(FILES.iterdir()))} files in {FILES}")


if __name__ == "__main__":
    main()
