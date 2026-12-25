"""Checks that the values in .env work. Prints OK or a clear problem, never the values."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    InvalidURI,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

from app.agent import extract
from app.config import Settings, get_settings


def check_mongodb(settings: Settings) -> str | None:
    uri = settings.mongodb_uri.get_secret_value()
    if not uri:
        return "MONGODB_URI is empty. Paste your Atlas connection string into .env and save."
    if "<" in uri or ">" in uri:
        return "MONGODB_URI still has a <placeholder>. Replace it, including the < and > signs."
    try:
        with MongoClient(uri, serverSelectionTimeoutMS=15_000) as client:
            client.admin.command("ping")
            # Connecting is not enough: the app also has to be able to save.
            collection = client[settings.mongodb_db]["setup_check"]
            saved = collection.insert_one({"check": True})
            collection.delete_one({"_id": saved.inserted_id})
    except (InvalidURI, ConfigurationError):
        # A password containing @ or / also ends up here, because it breaks the address apart.
        return (
            "The connection string could not be used. Copy it from Atlas again, and use a "
            "database password with only letters and numbers."
        )
    except ServerSelectionTimeoutError:
        return (
            "Could not reach the cluster. In Atlas, open Network Access and add your current "
            "IP address, wait a minute, and check that the cluster is not paused."
        )
    except OperationFailure as error:
        if error.code in (18, 8000):
            return "Wrong database username or password. Reset it in Atlas under Database Access."
        return "The database user cannot write. Give it 'Read and write to any database' in Atlas."
    except PyMongoError as error:
        return f"MongoDB failed ({type(error).__name__})."
    return None


def check_gemini(settings: Settings) -> str | None:
    if not settings.has_ai_key:
        return "GEMINI_API_KEY is empty. The app will run in sample mode."
    try:
        extract.ping(settings)
    except Exception as error:  # any failure here means sample mode, so report it and go on
        status = getattr(error, "status_code", None)
        if "API_KEY_INVALID" in str(error) or status in (401, 403):
            return "The Gemini key was not accepted. Create a new key in Google AI Studio."
        if status == 404:
            return f"The model '{settings.gemini_model}' was not found. Check GEMINI_MODEL."
        if status == 429:
            return "The key works, but its free limit is used up for now."
        if status in (500, 503, 504) or "Timeout" in type(error).__name__:
            return (
                f"The key is fine, but Google's '{settings.gemini_model}' is too busy right now. "
                "Try again later, or set GEMINI_MODEL=gemini-3.5-flash-lite."
            )
        return f"Gemini failed ({type(error).__name__}, status {status})."
    return None


def main() -> int:
    settings = get_settings()
    mongodb_problem = check_mongodb(settings)
    print(f"MongoDB: {mongodb_problem or 'OK'}")
    print(f"Gemini:  {check_gemini(settings) or f'OK ({settings.gemini_model})'}")
    return 1 if mongodb_problem else 0


if __name__ == "__main__":
    sys.exit(main())
