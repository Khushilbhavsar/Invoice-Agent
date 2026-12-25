"""Measures how well the AI reads the sample invoices, and writes EVAL.md.

    python scripts/evaluate.py             reads the files that have no saved result yet
    python scripts/evaluate.py --fresh     reads all of them again

Each file is read once, live. Every result is saved at once, so if the daily limit is reached the
same command continues tomorrow. This only works for the samples, because only they have answers.
"""

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import samples
from app.agent.extract import GeminiReader, ReadingFailed
from app.agent.nodes import flatten, list_changes
from app.checks.duplicates import EarlierInvoice, find_duplicates
from app.checks.gst_rules import check_invoice
from app.config import BACKEND_DIR, PROJECT_DIR, get_settings
from app.models import InvoiceFields

RESULTS = BACKEND_DIR / "data" / "evaluation.json"
AT_THE_SAME_TIME = 2  # stay below the free limit for one minute


async def read_files(names: list[str], results: dict, model: str) -> None:
    reader = GeminiReader(get_settings())
    turn = asyncio.Semaphore(AT_THE_SAME_TIME)

    async def read(name: str) -> None:
        sample = samples.all_samples()[name]
        kind = "image/png" if sample.path.suffix == ".png" else "application/pdf"
        async with turn:
            started = time.monotonic()
            try:
                reading = await reader(sample.path.read_bytes(), kind, [])
            except ReadingFailed as error:
                print(f"{name}: not read. {error}", flush=True)
                return
            seconds = round(time.monotonic() - started, 1)
        results[name] = {
            "model": model,
            "date": datetime.now().strftime("%d/%m/%Y"),
            "seconds": seconds,
            "fields": reading.fields.model_dump(mode="json"),
            "unclear_fields": reading.unclear_fields,
        }
        RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{name}: read in {seconds} s", flush=True)

    await asyncio.gather(*(read(name) for name in names))


def problems_in(name: str, results: dict) -> set[str]:
    """Run the same checks as the app. A sample that needs an earlier one is compared with it."""
    sample = samples.all_samples()[name]
    fields = InvoiceFields.model_validate(results[name]["fields"])
    found = check_invoice(fields, results[name]["unclear_fields"])
    if sample.load_first:
        first = samples.all_samples()[sample.load_first]
        if sample.load_first in results:
            earlier = InvoiceFields.model_validate(results[sample.load_first]["fields"])
            found += find_duplicates(
                sample.sha256, fields, [EarlierInvoice("first", first.sha256, earlier)]
            )
    return {problem.code for problem in found}


def report(results: dict, model: str) -> str:
    everything = samples.all_samples()
    rows, mistakes = [], []
    printed = printed_right = empty = invented = expected = found_right = false_alarms = 0
    for name, sample in everything.items():
        if name not in results:
            continue
        answer = flatten(sample.fields.model_dump(mode="json"))
        given = InvoiceFields.model_validate(results[name]["fields"])
        wrong = {change["field"]: change for change in list_changes(sample.fields, given)}
        here = [path for path, value in answer.items() if value is not None]
        right = sum(path not in wrong for path in here)
        extra = [path for path in wrong if answer.get(path) is None]
        printed, printed_right = printed + len(here), printed_right + right
        empty, invented = empty + len(answer) - len(here), invented + len(extra)

        want, got = set(sample.expected_problems), problems_in(name, results)
        expected, found_right = expected + len(want), found_right + len(want & got)
        false_alarms += len(got - want)
        rows.append(
            f"| `{sample.path.name}` | {right} / {len(here)} | {', '.join(sorted(want)) or 'None'} "
            f"| {', '.join(sorted(got)) or 'None'} | {results[name]['seconds']} s |"
        )
        mistakes += [
            f"- `{sample.path.name}`, `{path}`: printed `{change['before']}`, "
            f"the AI gave `{change['after']}`"
            for path, change in wrong.items()
        ]
        mistakes += [f"- `{sample.path.name}`: missed `{code}`" for code in sorted(want - got)]
        mistakes += [f"- `{sample.path.name}`: false alarm `{code}`" for code in sorted(got - want)]

    if not rows:
        return "# Evaluation\n\nThe live evaluation has not been run. There are no results yet.\n"
    seconds = [result["seconds"] for result in results.values()]
    dates = ", ".join(sorted({result["date"] for result in results.values()}))
    missing = [sample.path.name for name, sample in everything.items() if name not in results]
    note = f"\n**Not complete.** Not read yet: {', '.join(missing)}.\n" if missing else ""
    return f"""# Evaluation

Written by `backend/scripts/evaluate.py`. Every number comes from live calls to the AI.
{note}
| | |
|---|---|
| Date | {dates} |
| Model | `{model}` |
| Files read | {len(rows)} of {len(everything)} |
| Printed fields read correctly | {printed_right} of {printed} ({printed_right / printed:.1%}) |
| Values given for fields that are not printed | {invented} (of {empty} empty fields) |
| Expected problems found | {found_right} of {expected} |
| False alarms | {false_alarms} |
| Average time for each file | {sum(seconds) / len(seconds):.1f} s |

## Each file

| File | Fields correct | Problems expected | Problems found | Time |
|---|---|---|---|---|
{chr(10).join(rows)}

## Every mistake

{chr(10).join(mistakes) or "None."}

## What this does and does not show

- The samples are clean, invented bills in 3 layouts, and one slightly rotated picture of a bill.
  They were made for this project. Real bills with stamps, handwriting, folds or poor light are
  harder, so expect lower numbers for them.
- Each file was read once. In the app, the agent reads a file a second time if its numbers do not
  agree with each other. That second look is not part of this test.
- A field counts as correct only if it is exactly equal to the answer file.
- `11-same-file-again.pdf` is the same file as `01-same-state.pdf`, so it is read twice here.
- The AI only reads. The problems are found by plain code from what the AI read.
"""


async def main(fresh: bool) -> None:
    settings = get_settings()
    if not settings.has_ai_key:
        sys.exit("GEMINI_API_KEY is empty, so there is nothing to measure.")
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    # Results of another model are not mixed in.
    model = settings.gemini_model
    results = {} if fresh else {k: v for k, v in saved.items() if v["model"] == model}

    await read_files(
        [name for name in samples.all_samples() if name not in results], results, model
    )
    (PROJECT_DIR / "EVAL.md").write_text(report(results, model), encoding="utf-8", newline="\n")
    print(f"{len(results)} of {len(samples.all_samples())} files read. EVAL.md is written.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fresh", action="store_true", help="read every file again")
    asyncio.run(main(parser.parse_args().fresh))
