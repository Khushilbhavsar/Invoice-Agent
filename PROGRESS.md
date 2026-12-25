# Progress

## Status

| Phase | State |
|---|---|
| 0. Setup | Done, except: Node.js must be updated to 24 LTS and the web app started once |
| 1. Checks | Done. 140 tests pass, `ruff` clean |
| 2. Data and samples | Done |
| 3. Agent | Done with saved results, 212 tests pass. Live Gemini reading being tested |
| 4. API | Not started |
| 5. Upload and Review | Not started |
| 6. Dashboard and History | Not started |
| 7. Polish and test | Not started |
| 8. Prove and explain | Not started |

## Next step

Phase 4 (API). Node.js 24 LTS is needed from Phase 5. After it is updated, run `npm ci` here and in
`web/`, and start the web app once to finish Phase 0.

## Decisions

- **Node.js 22.22.2 or newer is required** (24 LTS recommended). The installed 20.11.1 reached end
  of life on 30 April 2026, and Vite stops with an error on it. Not worked around with old packages.
- **Default model: `gemini-3.8-flash`.** Google's docs list it as stable, with PDF and image input
  and structured output.
- **Gemini calls use `interactions.create` with `store=False`.** This is the call in Google's current
  docs. It keeps requests on Google's side by default, which is wrong for invoices.
- **TypeScript 6.0.3, not 7.** `typescript-eslint` does not support 7 yet.
- **`scripts/python.mjs`** picks the right Python path on Windows, macOS and Linux.
- **Phases 1 and 2 were started before MongoDB worked**, because the rules and samples do not need it.
- **Problem messages use the rupee sign**, to match the amounts on the screens.
- **A lookalike or similar number needs the same financial year**; a missing date is already an error.
- **Extra safety in `FIELD_UNCLEAR`:** if GST is charged but a line has no rate or taxable value, the
  tax cannot be checked, so the line gets this warning and never passes silently.
- **Bills that print GST only in the totals** are supported: the tax rules then check the totals.
- **Unit prices are whole paise**, as the plan says. A price printed with more than two decimals
  (Rs 0.125) is rounded, which can cause a false `LINE_TOTAL_MISMATCH`. Listed as a limit.
- **Sample bills print "Rs"**, because the built-in PDF fonts have no rupee sign.
- **The third sample layout prints GST only in the totals**, so that kind of bill is tested too.
- **`03-photo.png` is an extra file** with its own answer. It is left out when all 12 samples are
  loaded together, because it is the same bill as 03.
- **Saving an edit is its own graph step (`save_edit`)**, between `human_review` and `check_gst`.
  LangGraph runs the paused step again from its top, so nothing is saved inside it.
- **A decision and its audit entry are saved in one MongoDB transaction**, so an approval can never
  exist without its log. This needs a replica set, which Atlas always is.
- **The self-check also looks at GSTINs**, because one misread character breaks the check digit.
- **Samples are not read twice**, because a saved result would be the same again.
- **An approved copy counts as a duplicate even if it was uploaded later**, so the original cannot
  be approved as well.
- **A problem found only at the moment of approval blocks it, even if a reason was typed**, because
  the person has not seen that problem yet (`NEW_PROBLEMS`).
- **Retry continues from the step that failed**, so a finished AI reading is not paid for twice.
- **The AI returns printed text only.** `agent/convert.py` turns it into paise and dates.

## Problems found

- AVG Antivirus on this computer replaces HTTPS certificates with its own, so the pip that came with
  Python 3.11.5 could not download anything. Fixed by upgrading pip inside `backend/.venv` only.
  Certificate checking stayed on.
- `gemini-3.8-flash` returned 503 "high demand" and time-outs on 25 Dec 2026. The key is fine:
  `gemini-3.6-flash` and `gemini-3.5-flash-lite` answered.
