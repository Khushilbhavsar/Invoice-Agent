"""Shared test setup. Database tests use their own database, which is emptied before each test."""

import asyncio
import os
from pathlib import Path

import pytest
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import AsyncMongoClient, MongoClient

from app import samples
from app.agent.extract import Reading
from app.agent.graph import InvoiceAgent
from app.checks.file_check import check_file
from app.config import get_settings
from app.db import Database

# Two test runs at the same time need two names. Both must end in _test.
TEST_DATABASE = os.environ.get("TEST_MONGODB_DB", "invoice_agent_test")


async def empty(database: Database) -> None:
    if not database.name.endswith("_test"):
        raise RuntimeError("Refusing to clear a database whose name does not end in _test")
    names = await database.db.list_collection_names()
    await asyncio.gather(*(database.db[name].delete_many({}) for name in names))


@pytest.fixture(scope="session")
def mongodb_uri() -> str:
    uri = get_settings().mongodb_uri.get_secret_value()
    if not uri:
        pytest.skip("MONGODB_URI is not set")
    return uri


@pytest.fixture(scope="session")
async def connected(mongodb_uri):
    if not TEST_DATABASE.endswith("_test"):
        pytest.exit("Refusing to run: the test database name must end in _test", returncode=2)
    async with AsyncMongoClient(mongodb_uri, tz_aware=True) as client:
        database = Database(client, TEST_DATABASE)
        await database.create_indexes()
        yield database


@pytest.fixture
async def db(connected):
    await empty(connected)
    return connected


@pytest.fixture(scope="session")
def checkpointer(mongodb_uri):
    with MongoClient(mongodb_uri) as client:
        yield MongoDBSaver(client, TEST_DATABASE)


class FakeReader:
    """Stands in for Gemini. Gives the readings in order and remembers what it was asked."""

    def __init__(self, *readings):
        self.readings = list(readings)
        self.asked: list[list[str]] = []

    async def __call__(self, data, mime_type, recheck_fields) -> Reading:
        self.asked.append(recheck_fields)
        reading = self.readings.pop(0)
        if isinstance(reading, Exception):
            raise reading
        return Reading(reading, [])


class Bench:
    """An agent, plus shortcuts for putting invoices into it."""

    def __init__(self, db: Database, checkpointer, uploads: Path):
        self.db, self.checkpointer, self.uploads = db, checkpointer, uploads
        self.use(FakeReader())

    def use(self, reader) -> None:
        self.reader = reader
        self.agent = InvoiceAgent(self.db, reader, self.uploads, self.checkpointer)

    async def add(self, name: str, source: str = "sample") -> str:
        """Upload a sample file and wait until the agent pauses or fails."""
        sample = samples.all_samples()[name]
        data = sample.path.read_bytes()
        (self.uploads / sample.path.name).write_bytes(data)
        invoice = await self.db.add_invoice(
            sample.path.name, sample.path.name, check_file(data), source
        )
        self.agent.start(invoice["_id"])
        await self.agent.wait_until_idle()
        return invoice["_id"]

    async def decide(self, invoice_id: str, action: str, **values) -> dict:
        invoice = await self.db.get(invoice_id)
        decision = {"action": action, "version": invoice["version"], "name": "Asha"} | values
        await self.agent.decide(invoice_id, decision)
        return await self.db.get(invoice_id)


@pytest.fixture
def bench(db, checkpointer, tmp_path):
    return Bench(db, checkpointer, tmp_path)


def codes(invoice: dict) -> list[str]:
    return [problem["code"] for problem in invoice["problems"]]
