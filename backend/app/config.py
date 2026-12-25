"""Settings, read from the .env file in the project folder."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class Settings(BaseSettings):
    # utf-8-sig also accepts files saved by Windows Notepad.
    model_config = SettingsConfigDict(
        env_file=PROJECT_DIR / ".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    # SecretStr hides the value if the settings are ever printed or logged.
    mongodb_uri: SecretStr = SecretStr("")
    mongodb_db: str = "invoice_agent"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = DEFAULT_GEMINI_MODEL

    @field_validator("mongodb_uri", "gemini_api_key", mode="before")
    @classmethod
    def strip_secret(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("mongodb_db", mode="after")
    @classmethod
    def default_database(cls, value: str) -> str:
        return value.strip() or "invoice_agent"

    @field_validator("gemini_model", mode="after")
    @classmethod
    def default_model(cls, value: str) -> str:
        return value.strip() or DEFAULT_GEMINI_MODEL

    @property
    def has_ai_key(self) -> bool:
        return bool(self.gemini_api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
