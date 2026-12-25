"""Things every route needs: settings, the database, the agent and the upload folder."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, Request

from app import samples
from app.agent.graph import InvoiceAgent
from app.checks.file_check import FileRejected, check_file
from app.config import Settings
from app.db import Database
from app.errors import AppError, not_found

DATABASE_AWAY = (
    "The database cannot be reached. Your IP address may have changed: open Network Access in "
    "MongoDB Atlas, add your current IP address, wait a minute, then press Retry."
)


@dataclass
class Services:
    settings: Settings
    db: Database
    agent: InvoiceAgent
    uploads: Path

    async def upload(self, data: bytes, original_name: str, use_saved_result: bool = False) -> str:
        """Check and store a file, then start the agent. Returns the new invoice's ID."""
        try:
            info = await asyncio.to_thread(check_file, data)
        except FileRejected as error:
            raise AppError(400, error.code, error.message) from None

        source = "live"
        if use_saved_result or not self.settings.has_ai_key:
            if samples.find_by_hash(info.sha256) is None:
                raise AppError(
                    400,
                    "AI_KEY_MISSING",
                    "Add an API key to read your own invoices. Without one, only the sample "
                    "invoices work.",
                )
            source = "sample"

        # A random name, so nothing in the uploaded name can choose where the file is stored.
        stored_name = uuid4().hex + info.extension
        await asyncio.to_thread((self.uploads / stored_name).write_bytes, data)
        invoice = await self.db.add_invoice(stored_name, original_name, info, source)
        self.agent.start(invoice["_id"])
        return invoice["_id"]

    async def invoice(self, invoice_id: str) -> dict:
        invoice = await self.db.get(invoice_id)
        if invoice is None:
            raise not_found()
        return invoice


def _get_services(request: Request) -> Services:
    if request.app.state.services is None:
        raise AppError(503, "DATABASE_UNAVAILABLE", DATABASE_AWAY)
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(_get_services)]
