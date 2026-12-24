# Progress

## Status

| Phase | State |
|---|---|
| 0. Setup | Files and packages done. Waiting for Node.js update and `.env` |
| 1. Checks | Not started |
| 2. Data and samples | Not started |
| 3. Agent | Not started |
| 4. API | Not started |
| 5. Upload and Review | Not started |
| 6. Dashboard and History | Not started |
| 7. Polish and test | Not started |
| 8. Prove and explain | Not started |

## Next step

After "done": check `node --version` (22.22.2 or newer), run `npm ci` here and in `web/`, start the
web app once, then run `npm run check-setup`.

## Decisions

- **Node.js 22.22.2 or newer is required** (24 LTS recommended). The installed 20.11.1 reached end
  of life on 30 April 2026, and Vite stops with an error on it. Not worked around with old packages.
- **Default model: `gemini-3.8-flash`.** Google's docs list it as stable, with PDF and image input
  and structured output.
- **Gemini calls use `interactions.create` with `store=False`.** This is the call in Google's current
  docs. It keeps requests on Google's side by default, which is wrong for invoices.
- **TypeScript 6.0.3, not 7.** `typescript-eslint` does not support 7 yet.
- **`scripts/python.mjs`** picks the right Python path on Windows, macOS and Linux.

## Problems found

- AVG Antivirus on this computer replaces HTTPS certificates with its own, so the pip that came with
  Python 3.11.5 could not download anything. Fixed by upgrading pip inside `backend/.venv` only.
  Certificate checking stayed on.
