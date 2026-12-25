import asyncio
import csv
import io

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from pymongo.errors import ServerSelectionTimeoutError

from app import samples
from app.config import get_settings
from app.main import create_app
from app.routes.invoices import safe_cell
from tests.conftest import TEST_DATABASE, FakeReader, empty
from tests.test_file_check import pdf

SAMPLES = samples.all_samples()


@pytest.fixture(scope="session")
async def app(mongodb_uri, connected, tmp_path_factory):
    settings = get_settings().model_copy(
        update={"mongodb_db": TEST_DATABASE, "gemini_api_key": SecretStr("")}
    )
    app = create_app(settings, FakeReader(), tmp_path_factory.mktemp("uploads"))
    async with app.router.lifespan_context(app):
        yield app


class Api:
    """The API as the web app sees it, with a few shortcuts."""

    def __init__(self, app, http: AsyncClient):
        self.services, self.http = app.state.services, http
        self.get, self.patch = http.get, http.patch

    async def post(self, path: str, **body):
        return await self.http.post(path, json=body)

    async def upload(self, data: bytes, name: str = "bill.pdf"):
        response = await self.http.post("/api/invoices", files={"file": (name, data)})
        await self.services.agent.wait_until_idle()
        return response

    async def sample(self, name: str) -> dict:
        response = await self.http.post(f"/api/samples/{name}")
        assert response.status_code == 201, response.text
        await self.services.agent.wait_until_idle()
        return await self.invoice(response.json()["id"])

    async def invoice(self, invoice_id: str) -> dict:
        return (await self.http.get(f"/api/invoices/{invoice_id}")).json()

    async def approve(self, invoice: dict, **body):
        body = {"version": invoice["version"], "name": "Asha"} | body
        return await self.post(f"/api/invoices/{invoice['id']}/approve", **body)

    async def reject(self, invoice: dict, **body):
        body = {"version": invoice["version"], "name": "Asha"} | body
        return await self.post(f"/api/invoices/{invoice['id']}/reject", **body)


@pytest.fixture
async def api(app):
    await empty(app.state.services.db)
    async with AsyncClient(transport=ASGITransport(app), base_url="http://127.0.0.1") as http:
        yield Api(app, http)


def error_code(response) -> str:
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    return body["error"]["code"]


# --- Uploading ---


async def test_upload_a_sample_file_without_an_ai_key(api):
    response = await api.upload(SAMPLES["06-wrong-tax"].path.read_bytes(), r"C:\bills\june.pdf")
    assert response.status_code == 201
    invoice = await api.invoice(response.json()["id"])
    assert (invoice["status"], invoice["source"]) == ("needs_review", "sample")
    assert invoice["file"]["original_name"] == "june.pdf"
    assert [problem["code"] for problem in invoice["problems"]] == ["TAX_MISMATCH"]
    assert "stored_name" not in invoice["file"]


async def test_own_file_without_an_ai_key_is_refused_and_not_saved(api):
    response = await api.upload(pdf())
    assert (response.status_code, error_code(response)) == (400, "AI_KEY_MISSING")
    assert (await api.get("/api/invoices")).json()["total"] == 0


async def test_own_file_with_an_ai_key_is_read_live(api, monkeypatch):
    with_key = api.services.settings.model_copy(update={"gemini_api_key": SecretStr("key")})
    monkeypatch.setattr(api.services, "settings", with_key)
    monkeypatch.setattr(
        api.services.agent.nodes, "reader", FakeReader(SAMPLES["01-same-state"].fields)
    )
    invoice = await api.invoice((await api.upload(pdf())).json()["id"])
    assert (invoice["status"], invoice["source"]) == ("needs_review", "live")


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"MZ\x90\x00 a program renamed to .pdf", "FILE_TYPE"),
        (b"%PDF-1.7 broken", "FILE_DAMAGED"),
        (b"", "FILE_EMPTY"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024), "FILE_TOO_LARGE"),
        (b"0" * (6 * 1024 * 1024), "FILE_TOO_LARGE"),
        (pdf(11), "TOO_MANY_PAGES"),
        (pdf(password="secret"), "FILE_LOCKED"),
    ],
    ids=["program", "damaged", "empty", "just-over-5mb", "6mb", "11-pages", "locked"],
)
async def test_bad_files(api, data, code):
    response = await api.upload(data)
    assert (response.status_code, error_code(response)) == (400, code)


async def test_page_pictures(api):
    invoice = await api.sample("01-same-state")
    page = await api.get(f"/api/invoices/{invoice['id']}/pages/1")
    assert page.headers["content-type"] == "image/png"
    assert page.content.startswith(b"\x89PNG")
    assert (await api.get(f"/api/invoices/{invoice['id']}/pages/2")).status_code == 404
    photo = await api.sample("03-photo")
    assert (await api.get(f"/api/invoices/{photo['id']}/pages/1")).status_code == 200


async def test_duplicate_sample_loads_the_first_one_too(api):
    invoice = await api.sample("11-same-file-again")
    assert [problem["code"] for problem in invoice["problems"]] == ["DUP_FILE"]
    first = await api.invoice(invoice["problems"][0]["related_invoice_id"])
    assert first["file"]["original_name"] == "01-same-state.pdf"


# --- Reviewing ---


async def test_edit_then_approve(api):
    invoice = await api.sample("06-wrong-tax")
    fields = invoice["fields"]
    fields["items"][0] |= {"cgst": 90_000, "sgst": 90_000}
    fields["totals"] |= {"cgst": 90_000, "sgst": 90_000, "grand_total": 1_180_000}
    body = {"version": invoice["version"], "name": "Asha", "fields": fields}
    edited = (await api.patch(f"/api/invoices/{invoice['id']}", json=body)).json()
    assert edited["problems"] == [] and edited["version"] > invoice["version"]

    # Someone still looking at the old version cannot approve it.
    stale = await api.approve(invoice)
    assert (stale.status_code, error_code(stale)) == (409, "VERSION_CONFLICT")

    approved = (await api.approve(edited)).json()
    assert (approved["status"], approved["decided_by"]) == ("approved", "Asha")
    history = (await api.get(f"/api/invoices/{invoice['id']}/audit")).json()
    assert [entry["action"] for entry in history] == ["uploaded", "edited", "approved"]


async def test_approval_rules(api):
    invoice = await api.sample("06-wrong-tax")
    assert error_code(await api.approve(invoice)) == "REASON_REQUIRED"
    assert error_code(await api.approve(invoice, reason="  ")) == "INVALID_REQUEST"
    assert error_code(await api.approve(invoice, name="  ")) == "INVALID_REQUEST"
    response = await api.approve(invoice, reason="Supplier confirmed by phone")
    assert response.json()["reason"] == "Supplier confirmed by phone"


async def test_reject_needs_a_reason(api):
    invoice = await api.sample("01-same-state")
    assert error_code(await api.reject(invoice)) == "INVALID_REQUEST"
    assert (await api.reject(invoice, reason="Not ours")).json()["status"] == "rejected"


async def test_two_people_approving_at_once(api):
    invoice = await api.sample("01-same-state")
    replies = await asyncio.gather(api.approve(invoice), api.approve(invoice, name="Ravi"))
    assert sorted(reply.status_code for reply in replies) == [200, 409]


@pytest.mark.parametrize(
    "bad",
    [
        {"totals": {"grand_total": 11800.5}},  # not whole paise
        {"totals": {"grand_total": "100"}},
        {"totals": {"grand_total": 10**20}},
        {"items": [{"quantity": "lots"}]},
        {"items": [{"quantity": "NaN"}]},
        {"invoice_date": "2026-02-31"},
        {"place_of_supply": "Gujarat"},
        {"unknown": 1},
        {"supplier": {"name": {"$gt": ""}}},
    ],
)
async def test_bad_edits_are_refused(api, bad):
    body = {"version": 1, "name": "Asha", "fields": bad}
    response = await api.patch(f"/api/invoices/{'0' * 32}", json=body)
    assert (response.status_code, error_code(response)) == (422, "INVALID_REQUEST")


async def test_unknown_invoices(api):
    missing = f"/api/invoices/{'0' * 32}"
    for path in (missing, f"{missing}/audit", f"{missing}/pages/1"):
        assert (await api.get(path)).status_code == 404
    assert error_code(await api.post(f"{missing}/retry")) == "NOT_FOUND"
    assert error_code(await api.get("/api/invoices/not-an-id")) == "INVALID_REQUEST"
    assert error_code(await api.get("/nothing-here")) == "NOT_FOUND"


async def test_retry_only_for_failed_invoices(api):
    invoice = await api.sample("01-same-state")
    response = await api.post(f"/api/invoices/{invoice['id']}/retry")
    assert (response.status_code, error_code(response)) == (409, "NOT_FAILED")


# --- Lists, filters, CSV and dashboard ---


@pytest.fixture
async def filled(api):
    """01 approved, 04 rejected, 06 and 09 pending. Only 06 has an error."""
    ready = {}
    for name in ("01-same-state", "04-rounded-total", "06-wrong-tax", "09-old-rate"):
        ready[name] = await api.sample(name)
    assert (await api.approve(ready["01-same-state"])).status_code == 200
    assert (await api.reject(ready["04-rounded-total"], reason="=1+1")).status_code == 200
    return api


async def numbers(api, query: str) -> list[str]:
    response = await api.get(f"/api/invoices?{query}")
    assert response.status_code == 200, response.text
    return [row["invoice_number"] for row in response.json()["rows"]]


async def test_filters_and_sorting(filled):
    async def find(query):
        return await numbers(filled, query)

    # Newest upload first.
    assert await find("") == ["SH/25-26/0098", "KF-0419", "BT/0877", "SH/26-27/0141"]
    assert await find("search=kinnari") == ["KF-0419"]
    assert await find("search=bt/08") == ["BT/0877"]
    assert await find("search=.*") == [] and await find("search=(") == []
    assert await find("status=approved") == ["SH/26-27/0141"]
    assert await find("flagged=true") == ["KF-0419"]
    assert await find("date_from=2026-10-03&date_to=2026-10-03") == ["KF-0419"]
    assert (await find("sort=invoice_date&order=asc"))[0] == "SH/25-26/0098"
    assert (await find("sort=grand_total&order=desc"))[0] == "BT/0877"
    for bad in ("page=0", "sort=password", "status[$ne]=approved"):
        assert (await filled.get(f"/api/invoices?{bad}")).status_code == 422


async def test_pages_of_20(api):
    row = await api.sample("01-same-state")
    document = await api.services.db.get(row["id"])
    copies = [document | {"_id": f"{number:032x}"} for number in range(24)]
    await api.services.db.invoices.insert_many(copies)
    pages = [(await api.get(f"/api/invoices?page={page}")).json() for page in (1, 2)]
    assert [len(page["rows"]) for page in pages] == [20, 5]
    assert len({row["id"] for page in pages for row in page["rows"]}) == 25


async def test_csv_has_the_same_rows_as_the_list(filled):
    for query in ("", "status=rejected", "flagged=true", "sort=grand_total&order=asc"):
        response = await filled.get(f"/api/invoices/export.csv?{query}")
        rows = list(csv.DictReader(io.StringIO(response.text.removeprefix("\ufeff"))))
        assert [row["Invoice number"] for row in rows] == await numbers(filled, query)


async def test_csv_contents(filled):
    response = await filled.get("/api/invoices/export.csv?status=rejected")
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    [row] = csv.DictReader(io.StringIO(response.text.removeprefix("\ufeff")))
    assert (row["Grand total"], row["GST"]) == ("13431.00", "639.58")
    assert row["Invoice date"] == "07/11/2026"
    assert row["Reason"] == "'=1+1"


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_csv_cells_cannot_be_formulas(start):
    assert safe_cell(f"{start}cmd") == f"'{start}cmd"
    assert safe_cell("Safe = text") == "Safe = text"


async def test_dashboard(filled):
    numbers = (await filled.get("/api/dashboard")).json()
    assert (numbers["total_invoices"], numbers["pending"], numbers["flagged"]) == (4, 2, 1)
    assert numbers["approved_gst"] == SAMPLES["01-same-state"].fields.totals.cgst * 2
    assert numbers["gst_by_month"] == [{"month": "2026-08", "gst": numbers["approved_gst"]}]
    assert numbers["common_problems"] == [
        {"code": "RATE_NOT_STANDARD", "count": 1},
        {"code": "TAX_MISMATCH", "count": 1},
    ]
    assert len(numbers["recent"]) == 4


async def test_empty_dashboard(api):
    numbers = (await api.get("/api/dashboard")).json()
    assert numbers["total_invoices"] == numbers["approved_gst"] == 0
    assert numbers["gst_by_month"] == numbers["recent"] == []


# --- Safety ---


async def test_health_shows_no_secrets(api, mongodb_uri):
    response = await api.get("/api/health")
    assert response.json() | {"model": ""} == {
        "server": "ok",
        "database": "ok",
        "ai": "sample_mode",
        "model": "",
    }
    assert mongodb_uri not in response.text


async def test_other_websites_are_refused(api):
    response = await api.http.post(
        "/api/samples/01-same-state", headers={"Origin": "https://example.com"}
    )
    assert (response.status_code, error_code(response)) == (403, "ORIGIN_NOT_ALLOWED")
    assert (await api.get("/api/health", headers={"Host": "example.com"})).status_code == 400


async def test_database_problem_gives_a_clear_message(api, monkeypatch):
    async def broken(*args):
        raise ServerSelectionTimeoutError("cluster0.secret-address.mongodb.net")

    monkeypatch.setattr(api.services.db, "get", broken)
    response = await api.get(f"/api/invoices/{'0' * 32}")
    assert (response.status_code, error_code(response)) == (503, "DATABASE_UNAVAILABLE")
    assert "secret-address" not in response.text
