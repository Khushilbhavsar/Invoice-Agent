"""What happens when the app starts and MongoDB does not answer. No database is needed here."""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr
from pymongo.errors import AutoReconnect

from app import main
from app.config import Settings
from app.db import Database


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CONNECT_TIMEOUT_MS", 100)
    monkeypatch.setattr(main, "RECONNECT_WAIT", 0.01)
    # Nothing listens on port 1, so this address never answers.
    settings = Settings(
        _env_file=None, mongodb_uri=SecretStr("mongodb://127.0.0.1:1"), gemini_api_key=SecretStr("")
    )
    return main.create_app(settings, uploads=tmp_path)


async def test_the_app_opens_and_explains_that_the_database_is_away(app):
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app), base_url="http://127.0.0.1") as http,
    ):
        for path in ("/api/dashboard", "/api/invoices", "/api/health"):
            response = await http.get(path)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
            assert "Network Access" in response.json()["error"]["message"]


async def test_the_app_connects_by_itself_when_the_database_is_back(app, monkeypatch):
    tries = []

    async def away_twice(self):
        tries.append(1)
        if len(tries) < 3:
            raise AutoReconnect("away")

    async def nothing(self):
        pass

    monkeypatch.setattr(Database, "create_indexes", away_twice)
    monkeypatch.setattr(Database, "fail_interrupted", nothing)
    monkeypatch.setattr(main, "MongoDBSaver", lambda client, name: InMemorySaver())
    async with app.router.lifespan_context(app):
        async with asyncio.timeout(5):
            while app.state.services is None:
                await asyncio.sleep(0.01)
    assert len(tries) == 3


async def test_a_mistake_in_the_code_still_stops_the_start(app, monkeypatch):
    async def broken(self):
        raise TypeError("a mistake")

    monkeypatch.setattr(Database, "create_indexes", broken)
    with pytest.raises(TypeError):
        async with app.router.lifespan_context(app):
            pass
