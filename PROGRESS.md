# Progress

## Status

| Phase | State |
|---|---|
| 0. Setup | Done. Node.js 26.15.1 LTS is installed and `npm run dev` starts |
| 1. Checks | Done |
| 2. Data and samples | Done |
| 3. Agent | Done. Live Gemini reading works, including the second look |
| 4. API | Done. 254 backend tests passed. 3 startup tests were added later |
| 5. Upload and Review | Done. A sample goes from upload to approval in Chrome |
| 6. Dashboard and History | Done. Every number and CSV count matches a direct database count |
| 7. Polish and test | Done. 35 web tests and 7 browser tests pass. `ci.yml` has not run yet |
| 8. Prove and explain | Done. See `EVAL.md` |

## Next step

MongoDB Atlas closes the connection from this computer (25/12/2026, evening). The most likely reason is
a changed IP address. Khushil adds the current one in Atlas under Network Access. Then run the 64
agent and API tests and the browser tests once more, because the startup code has changed.

With Node.js 26.15.1 and the project's own Vite 8 and Vitest 5, the 35 web tests, lint, types and build
all pass. The GitHub Actions file can only be tested after the project is on GitHub.

## Decisions

- **Node.js 22.22.2 or newer is required** (24 LTS recommended). The installed 20.11.1 reached end
  of life on 30 April 2026, and Vite stops with an error on it. Not worked around with old packages.
- **Default model: `gemini-3.5-flash-lite`.** `gemini-3.8-flash` was the first choice, but it often
  answered "busy" or too slowly. The lighter model read every test file correctly.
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
- **The app opens even when the database is away.** It explains the fix and keeps trying to connect,
  so nobody sees a dead page because their IP address changed.
- **If the database goes away while an invoice is read, the app keeps trying to mark it as failed**,
  so it does not stay on "Reading" for ever.
- **`TEST_MONGODB_DB`** can rename the test database, so test files can run at the same time.
- **TanStack Query polls once a second** while an invoice is read. Simpler than WebSockets.
- **Leaving Review with unsaved changes asks first**, and Approve is disabled until they are saved.
- **CI uses the `mongodb-atlas-local` image**, because transactions need a replica set.
- **Browser tests use the Chrome that is installed**, so nothing has to be downloaded.

## Problems found

- AVG Antivirus on this computer replaces HTTPS certificates with its own, so the pip that came with
  Python 3.11.5 could not download anything. Fixed by upgrading pip inside `backend/.venv` only.
  Certificate checking stayed on.
- `gemini-3.8-flash` returned 503 "high demand" and time-outs on 25 Dec 2026. The key is fine:
  `gemini-3.6-flash` and `gemini-3.5-flash-lite` answered.
- Page pictures sometimes stalled for about 20 seconds when many were loaded at once. A plain Python
  server without this app stalled in the same way (24 of 168 requests), so the cause is on this
  computer. AVG is suspected, not proven. The viewer now offers Retry after 15 seconds.
- While looking for that, one real risk was fixed: PDFium objects are now freed inside their lock.
