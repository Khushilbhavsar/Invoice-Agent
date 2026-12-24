"""The only file that talks to the AI. To change provider, change this file."""

from google import genai
from google.genai import types

from app.config import Settings


def make_client(settings: Settings, timeout_seconds: int = 60) -> genai.Client:
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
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
