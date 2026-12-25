# Invoice Agent

An AI agent that reads Indian GST invoices, checks them, and asks a person to approve or reject
each one.

**The AI reads. Plain code checks. A person decides.**

![Review screen: the invoice on the left, its fields on the right, and the GST error explained](docs/review.png)

> **Do not put this app online, and do not use real bills with it yet.** This version has no login.
> The reviewer types a name, and nobody checks it. On Google's free tier, what you send may also be
> used to improve Google's products. Use the sample invoices.

## The problem

Small businesses in India check supplier bills by hand. A wrong GST amount, a mistyped GSTIN or a
bill entered twice is easy to miss, and can cost input tax credit or a double payment.

## What it does

- Reads PDF, JPG and PNG invoices with Gemini, and shows every step live.
- Checks GSTINs, GST amounts, tax type, rates for the invoice date, and totals, to the paisa.
- Finds duplicates: the same file, the same number, a similar number, or a lookalike bill.
- Explains each problem next to its field: "18% of ₹10,000.00 is ₹1,800.00, but the invoice says
  ₹1,900.00."
- Lets a person correct fields. Every save runs all checks again and says what was solved.
- Needs a written reason to reject, or to approve with an open error.
- Keeps a history of every edit and decision, with name, time, and old and new values.
- Shows a dashboard, a searchable history, and a CSV export of the filtered list.
- Works without an AI key for the 12 sample invoices.

| Dashboard | Upload |
|---|---|
| ![Dashboard](docs/dashboard.png) | ![Upload with live steps](docs/upload.png) |
| **History** | **On a phone** |
| ![History](docs/history.png) | <img src="docs/review-phone.png" alt="Review on a phone" width="260"> |

## How the agent works

```mermaid
flowchart TD
    A[Check the file] --> B[Read the invoice<br/>Gemini]
    B --> C{Do the numbers<br/>agree?}
    C -- "no, first time only" --> B
    C -- "yes, or already read twice" --> D[Check the GST<br/>plain Python]
    D --> E[Look for duplicates<br/>plain Python]
    E --> F[/Pause for a person/]
    F -- edit --> G[Save the edit]
    G --> D
    F -- approve or reject --> H[Final check and save]
    H -- "a new problem was found" --> F
    H --> I([Done])
```

LangGraph runs these steps and saves its state in MongoDB after each one. An invoice can wait for
days, and can still be approved after the server restarts.

The AI has no tools and does no maths. It copies printed text, and `convert.py` turns that into exact
values. So text hidden inside an invoice cannot make it approve anything.

## Results

Measured on 25/12/2026 with `gemini-3.5-flash-lite`, reading all 13 sample files live:

| | |
|---|---|
| Printed fields read correctly | 363 of 363 |
| Expected problems found | 8 of 8, with no false alarms |
| Average reading time | 4.7 s for each file |

These are clean, invented bills in three layouts, made for this project. Expect lower numbers on real
bills with stamps, folds or handwriting. Details are in [EVAL.md](EVAL.md).

## Built with

Python, FastAPI, LangGraph, Pydantic, MongoDB Atlas, Gemini, React, TypeScript, Tailwind CSS,
TanStack Query, Recharts, pytest, Vitest and Playwright.

## Setup

You need Python 3.11 or newer, [Node.js 24 LTS](https://nodejs.org/en/download), Git, and a free
[MongoDB Atlas](https://www.mongodb.com/products/platform/atlas-database) cluster. A
[Gemini API key](https://aistudio.google.com/apikey) is needed only to read your own files.

**1. Install.** On Windows (PowerShell):

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt
npm ci
npm --prefix web ci
Copy-Item .env.example .env
```

On macOS or Linux:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm ci
npm --prefix web ci
cp .env.example .env
```

**2. Fill in `.env`.** `MONGODB_URI` is the Python connection string from Atlas, with your database
user's password in it. In Atlas, also allow your current IP address. `GEMINI_API_KEY` can stay empty.

**3. Check it, then start the app.**

```
npm run check-setup
npm run dev
```

Open **http://127.0.0.1:5173**.

To fill the app with the 12 samples, run the reset script. **It deletes every invoice in the app's
database.** Without `--yes` it only shows what it would delete.

```
node scripts/python.mjs scripts/reset_demo.py --yes
```

## Tests

| Command | What it runs |
|---|---|
| `npm run test:api` | 257 backend tests. The database tests use `invoice_agent_test` and refuse any name that does not end in `_test` |
| `npm run test:web` | 35 web tests |
| `npm --prefix web run e2e` | 7 browser tests in Chrome. These use the app's own database and leave one approved sample in it |
| `npm run lint:api`, `npm --prefix web run lint` | Code style |
| `node scripts/python.mjs scripts/evaluate.py` | Reads the samples live and writes `EVAL.md` |

GitHub Actions runs the lint, backend, web and build checks without any secrets.

## Limits

- **No login.** The server only answers this computer (`127.0.0.1`).
- **The GST rules have not been reviewed by a chartered accountant.** Ask one before relying on them.
  The rate table is in `backend/app/checks/gst_rates.py`.
- A GSTIN is checked for its format and check digit, not on the government portal. A well-formed
  GSTIN can still be cancelled or belong to someone else.
- Unit prices are kept in whole paise. A price such as ₹0.125 is rounded, which can cause a false
  "item value" error.
- Only one server process may run at a time, because the live steps run inside it.
- Only regular invoices are supported, not credit notes, debit notes or foreign currency.

## Next steps

Login, separate accounts for each business, a public demo with samples only, checking GSTINs on the
government portal, GSTR-2B matching, Tally export, and email import.

## If something does not work

- **"The database cannot be reached":** your IP address has probably changed. Add it in Atlas under
  Network Access, wait a minute, and press Retry. The app connects by itself.
- **"The AI service is busy":** wait a few minutes and press Retry. Finished steps are not repeated.
- **The invoice page does not appear:** press Retry. On one test computer, large replies from
  `127.0.0.1` sometimes stalled, even from a plain Python server without this app.
