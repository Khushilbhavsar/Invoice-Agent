# Evaluation

Written by `backend/scripts/evaluate.py`. Every number comes from live calls to the AI.

| | |
|---|---|
| Date | 25/12/2026 |
| Model | `gemini-3.5-flash-lite` |
| Files read | 13 of 13 |
| Printed fields read correctly | 363 of 363 (100.0%) |
| Values given for fields that are not printed | 0 (of 146 empty fields) |
| Expected problems found | 8 of 8 |
| False alarms | 0 |
| Average time for each file | 4.7 s |

## Each file

| File | Fields correct | Problems expected | Problems found | Time |
|---|---|---|---|---|
| `01-same-state.pdf` | 30 / 30 | None | None | 4.8 s |
| `02-other-state.pdf` | 27 / 27 | None | None | 6.7 s |
| `03-mixed-rates.pdf` | 46 / 46 | None | None | 3.5 s |
| `03-photo.png` | 46 / 46 | None | None | 3.8 s |
| `04-rounded-total.pdf` | 26 / 26 | None | None | 2.3 s |
| `05-bad-gstin.pdf` | 22 / 22 | GSTIN_CHECKSUM | GSTIN_CHECKSUM | 2.4 s |
| `06-wrong-tax.pdf` | 22 / 22 | TAX_MISMATCH | TAX_MISMATCH | 2.0 s |
| `07-wrong-total.pdf` | 27 / 27 | TOTAL_MISMATCH | TOTAL_MISMATCH | 13.6 s |
| `08-wrong-tax-type.pdf` | 20 / 20 | WRONG_TAX_TYPE | WRONG_TAX_TYPE | 3.3 s |
| `09-old-rate.pdf` | 22 / 22 | RATE_NOT_STANDARD | RATE_NOT_STANDARD | 5.8 s |
| `10-no-number.pdf` | 18 / 18 | INVOICE_NUMBER_MISSING | INVOICE_NUMBER_MISSING | 3.0 s |
| `11-same-file-again.pdf` | 30 / 30 | DUP_FILE | DUP_FILE | 5.4 s |
| `12-similar-number.pdf` | 27 / 27 | DUP_SIMILAR_NUMBER | DUP_SIMILAR_NUMBER | 3.9 s |

## Every mistake

None.

## What this does and does not show

- The samples are clean, invented bills in 3 layouts, and one slightly rotated picture of a bill.
  They were made for this project. Real bills with stamps, handwriting, folds or poor light are
  harder, so expect lower numbers for them.
- Each file was read once. In the app, the agent reads a file a second time if its numbers do not
  agree with each other. That second look is not part of this test.
- A field counts as correct only if it is exactly equal to the answer file.
- `11-same-file-again.pdf` is the same file as `01-same-state.pdf`, so it is read twice here.
- The AI only reads. The problems are found by plain code from what the AI read.
