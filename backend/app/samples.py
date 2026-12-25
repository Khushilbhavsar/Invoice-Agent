"""The sample invoices and their saved results, so the app works without an AI key."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import BACKEND_DIR
from app.models import InvoiceFields

FOLDER = BACKEND_DIR / "samples"


@dataclass(frozen=True)
class Sample:
    name: str
    title: str
    path: Path
    sha256: str
    load_first: str | None
    expected_problems: list[str]
    fields: InvoiceFields


@lru_cache
def all_samples() -> dict[str, Sample]:
    samples = {}
    for path in sorted((FOLDER / "answers").glob("*.json")):
        answer = json.loads(path.read_text(encoding="utf-8"))
        samples[path.stem] = Sample(
            name=path.stem,
            title=answer["title"],
            path=FOLDER / "files" / answer["file"],
            sha256=answer["sha256"],
            load_first=answer["load_first"],
            expected_problems=answer["expected_problems"],
            fields=InvoiceFields.model_validate(answer["fields"]),
        )
    return samples


def find_by_hash(sha256: str) -> Sample | None:
    return next((sample for sample in all_samples().values() if sample.sha256 == sha256), None)
