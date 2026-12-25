"""Starts the API: connects to MongoDB, builds the agent, and turns errors into clear messages."""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import AsyncMongoClient, MongoClient
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.agent.extract import GeminiReader
from app.agent.graph import InvoiceAgent
from app.agent.nodes import Reader
from app.checks.file_check import MAX_BYTES
from app.config import BACKEND_DIR, Settings, get_settings
from app.db import Database
from app.errors import AppError
from app.routes import dashboard, health, invoices, samples
from app.services import DATABASE_AWAY, Services

log = logging.getLogger("invoice_agent")

# The web address, and the API's own address for its /docs page.
ALLOWED_ORIGINS = {
    f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (5173, 8000)
}
CONNECT_TIMEOUT_MS = 5_000
RECONNECT_WAIT = 5  # seconds


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def _describe_invalid(error: RequestValidationError) -> str:
    """Name the first wrong field, for example "invoice_date"."""
    first = error.errors()[0]
    skip = {"body", "query", "path", "fields"}
    where = ".".join(str(part) for part in first["loc"] if part not in skip)
    if first["type"] == "string_too_short" and where in ("name", "reason"):
        return "Please enter your name." if where == "name" else "Please write a longer reason."
    return f"This value is not valid: {where}." if where else "This request is not valid."


def create_app(
    settings: Settings, reader: Reader | None = None, uploads: Path | None = None
) -> FastAPI:
    uploads = uploads or BACKEND_DIR / "data" / "uploads"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        uri = settings.mongodb_uri.get_secret_value()
        if not uri:
            raise RuntimeError("MONGODB_URI is empty. Follow the setup steps in README.md.")
        uploads.mkdir(parents=True, exist_ok=True)
        # LangGraph's checkpointer needs the ordinary client. Everything else uses the async one.
        with MongoClient(uri, serverSelectionTimeoutMS=CONNECT_TIMEOUT_MS) as saver_client:
            async with AsyncMongoClient(
                uri, tz_aware=True, serverSelectionTimeoutMS=CONNECT_TIMEOUT_MS
            ) as client:
                db = Database(client, settings.mongodb_db)
                first_try_over = asyncio.Event()

                async def connect() -> None:
                    """Without the database the app still opens and says what is wrong. This keeps
                    trying, so everything works as soon as the database can be reached."""
                    while app.state.services is None:
                        try:
                            await db.create_indexes()
                            await db.fail_interrupted()
                            saver = MongoDBSaver(saver_client, db.name)
                            agent = InvoiceAgent(
                                db, reader or GeminiReader(settings), uploads, saver
                            )
                            app.state.services = Services(settings, db, agent, uploads)
                            log.info("Connected to MongoDB.")
                        except PyMongoError as error:
                            log.error("%s (%s)", DATABASE_AWAY, type(error).__name__)
                            first_try_over.set()
                            await asyncio.sleep(RECONNECT_WAIT)
                    first_try_over.set()

                connecting = asyncio.create_task(connect())
                await asyncio.wait(
                    [connecting, asyncio.create_task(first_try_over.wait())],
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if connecting.done():
                    connecting.result()  # a mistake in the code must still stop the start
                yield
                connecting.cancel()

    app = FastAPI(title="Invoice Agent", version="1.0.0", lifespan=lifespan)
    app.state.services = None  # filled in when the database answers

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Another website open in the same browser must not be able to use this server.
        origin = request.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return _error(403, "ORIGIN_NOT_ALLOWED", "This request is not allowed.")
        # Refuse a huge upload before reading it. A little extra room is for the form around it.
        size = request.headers.get("content-length", "0")
        if size.isdigit() and int(size) > MAX_BYTES + 100_000:
            return _error(400, "FILE_TOO_LARGE", "This file is over 5 MB. Upload a smaller one.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(AppError)
    async def app_error(request: Request, error: AppError):
        return _error(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError):
        return _error(422, "INVALID_REQUEST", _describe_invalid(error))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        if error.status_code == 404:
            return _error(404, "NOT_FOUND", "This page does not exist.")
        return _error(error.status_code, "REQUEST_FAILED", "This request could not be handled.")

    @app.exception_handler(PyMongoError)
    async def database_error(request: Request, error: PyMongoError):
        log.error("Database problem: %s", type(error).__name__)
        return _error(503, "DATABASE_UNAVAILABLE", "The database cannot be reached. Try again.")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        return _error(500, "SERVER_ERROR", "Something went wrong. Please try again.")

    for module in (invoices, dashboard, samples, health):
        app.include_router(module.router)
    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
for noisy in ("httpx", "httpx2", "pymongo"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

app = create_app(get_settings())
