"""The only file that talks to the AI. To change provider, change this file."""

import asyncio
import base64
import logging
import time
from dataclasses import dataclass

from google import genai
from google.genai import _interactions_errors as ai_errors
from google.genai import types
from pydantic import ValidationError

from app.agent.convert import PrintedInvoice, to_fields
from app.agent.prompts import SYSTEM, reading_prompt
from app.config import Settings
from app.models import InvoiceFields

log = logging.getLogger("invoice_agent.ai")

TIME_LIMIT = 60  # seconds for each call
RETRY_WAITS = (2, 5, 12)  # seconds before the first, second and third retry


class ReadingFailed(Exception):
    """The AI could not read the invoice. The message is shown to the person."""


@dataclass(frozen=True)
class Reading:
    fields: InvoiceFields
    unclear_fields: list[str]


def make_client(settings: Settings, timeout_seconds: int = TIME_LIMIT) -> genai.Client:
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=timeout_seconds * 1000,
            # We decide ourselves what to retry, so the SDK must not retry as well.
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def ping(settings: Settings) -> None:
    """Make one very small call. Raises an SDK error if the key or model does not work."""
    # "with" keeps the client open until the reply arrives, then closes it.
    with make_client(settings, timeout_seconds=30) as client:
        client.interactions.create(
            model=settings.gemini_model,
            input="Reply with the word OK.",
            store=False,  # do not keep our requests on Google's side
        )


async def _call(client: genai.Client, model: str, request: list[dict]):
    """Call the AI, trying again only when the service is busy."""
    for wait in (*RETRY_WAITS, None):
        try:
            return await client.aio.interactions.create(
                model=model,
                input=request,
                system_instruction=SYSTEM,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": PrintedInvoice.model_json_schema(),
                },
                store=False,  # do not keep invoices on Google's side
            )
        except ai_errors.RateLimitError as error:
            if "perday" in str(error).lower().replace(" ", ""):
                raise ReadingFailed(
                    "Daily AI limit reached. Try again tomorrow or use sample invoices."
                ) from None
            problem = "The AI service is getting too many requests. Try again in a minute."
        except ai_errors.InternalServerError:
            problem = "The AI service is busy right now. Try again in a few minutes."
        except ai_errors.APITimeoutError:
            raise ReadingFailed("The AI took too long to answer. Please try again.") from None
        except ai_errors.APIConnectionError:
            raise ReadingFailed(
                "The AI service could not be reached. Check your internet connection."
            ) from None
        except (ai_errors.AuthenticationError, ai_errors.PermissionDeniedError):
            raise ReadingFailed("The AI key was not accepted. Check GEMINI_API_KEY.") from None
        except ai_errors.APIStatusError as error:
            if "API_KEY_INVALID" in str(error):
                raise ReadingFailed("The AI key was not accepted. Check GEMINI_API_KEY.") from None
            log.warning("AI refused the request: status %s", error.status_code)
            raise ReadingFailed("The AI could not process this file.") from None
        if wait is None:
            raise ReadingFailed(problem)
        await asyncio.sleep(wait)


class GeminiReader:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(self, data: bytes, mime_type: str, recheck_fields: list[str]) -> Reading:
        request = [
            {
                "type": "document" if mime_type == "application/pdf" else "image",
                "data": base64.b64encode(data).decode(),
                "mime_type": mime_type,
            },
            {"type": "text", "text": reading_prompt(recheck_fields)},
        ]
        started = time.monotonic()
        client = make_client(self.settings)
        try:
            reply = await _call(client, self.settings.gemini_model, request)
        finally:
            await client.aio.aclose()
            client.close()

        # Log what the call cost, but never what the invoice says.
        usage = reply.usage
        log.info(
            "AI reading: model=%s seconds=%.1f input_tokens=%s output_tokens=%s thought_tokens=%s",
            self.settings.gemini_model,
            time.monotonic() - started,
            getattr(usage, "total_input_tokens", None),
            getattr(usage, "total_output_tokens", None),
            getattr(usage, "total_thought_tokens", None),
        )
        if reply.status != "completed" or not reply.output_text:
            raise ReadingFailed("The AI did not finish reading this invoice. Please try again.")
        try:
            fields, unclear_fields = to_fields(
                PrintedInvoice.model_validate_json(reply.output_text)
            )
        except ValidationError:
            raise ReadingFailed("The AI gave an unusable answer. Please try again.") from None
        return Reading(fields, unclear_fields)
