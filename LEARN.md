# Understand your own project

Read this with the code open next to it. It follows one invoice through the app, then helps you
prepare for interviews.

## 1. The idea in three sentences

The AI reads the bill and copies what is printed. Normal Python code checks the GST and looks for
duplicates. A person makes the final decision, and the app writes down who did what.

## 2. What each folder does

| Folder or file | What it does |
|---|---|
| `backend/app/main.py` | Starts the server, connects to MongoDB, and turns errors into clear messages |
| `backend/app/routes/` | The web addresses (API). They receive a request and hand it to the right code |
| `backend/app/agent/` | The agent. `graph.py` is the order of steps, `nodes.py` is the work inside each step, `extract.py` talks to Gemini, `convert.py` turns text into exact values |
| `backend/app/checks/` | The GST rules, GSTIN check, duplicate search and file check. No AI and no database |
| `backend/app/db.py`, `queries.py` | Everything that saves to MongoDB, and everything that searches it |
| `backend/app/money.py` | Rupees to paise and back |
| `backend/samples/` | The invented bills and their correct answers |
| `backend/tests/` | Tests. Read `test_gst_rules.py` first: it is the clearest description of the rules |
| `web/src/pages/` | The four screens |
| `web/src/components/` | Pieces the screens share, such as buttons and the invoice form |
| `web/src/api/` | How the screens talk to the server |

## 3. The journey of one invoice

You upload sample 06. Its bill says the GST on ₹10,000 is ₹1,900.

1. **The browser sends the file.** `UploadPage.tsx` calls `useUpload` in `web/src/api/hooks.ts`.
2. **The server looks inside the file.** `check_file` in `checks/file_check.py` reads the first
   bytes, so a program renamed to `.pdf` is refused. The file is saved under a random name.
3. **The server answers at once** with an ID. The agent keeps working in the background
   (`InvoiceAgent.start` in `agent/graph.py`). The screen asks for news every second.
4. **Gemini reads the bill.** `agent/extract.py` sends the file and asks for JSON in a fixed shape.
   The amounts come back as text, such as `"10,000.00"`.
5. **`agent/convert.py` makes exact values.** `"10,000.00"` becomes `1000000` paise.
6. **The agent doubts itself.** `self_check` in `agent/nodes.py` sees that the numbers do not agree.
   Maybe the AI misread them, so it asks for one more careful reading. Only one.
7. **The rules run.** `tax_mismatch` in `checks/gst_rules.py` finds that 18% of ₹10,000 is ₹1,800, not
   ₹1,900, and writes that sentence.
8. **The duplicate search runs** in `checks/duplicates.py`.
9. **The agent pauses** in `human_review`. Nothing happens until you decide.
10. **You correct the amounts and save.** The agent wakes up, saves the edit, and runs steps 7 and 8
    again. The problem is gone, and the agent pauses again.
11. **You approve.** `finalize` checks everything once more, then saves the decision and its history
    entry together.

One detail: when you click "Try a sample invoice", step 4 uses a saved result, and step 6 does not
read again, because the saved result would be the same.

## 4. Why the AI does not do the maths

An AI model predicts text. It is very good at reading a messy bill, but it can make a small mistake
in a sum and still sound sure. Python gets 18% of 10,000 right every time. Rules in code can also be
tested, and they can explain exactly why they complained.

## 5. What LangGraph's pause does

A normal function runs to its end. Here, the end depends on a person who may answer tomorrow.

`interrupt()` in `human_review` stops the graph and saves its state in MongoDB. When you click
Approve, `Command(resume=...)` in `agent/graph.py` loads that state and continues with your decision.
The server can restart in between. `test_agent.py` has a test for exactly this.

One trap: after a pause, LangGraph runs the paused step again **from its top**. If that step saved
something, it would be saved twice. That is why `human_review` saves nothing, and `save_edit` and
`finalize` are separate steps.

## 6. Why money is stored in paise

Computers store decimals such as 0.1 in a slightly inexact way. In Python, `0.1 + 0.2` gives
`0.30000000000000004`. With many bills, such tiny errors would create false GST problems. Whole
numbers are always exact, so ₹1,234.50 is stored as `123450`. The screen turns it back into rupees.

## 7. Fifteen interview questions

**1. Why is this an agent and not just one AI call?**
It has steps, a decision (read again or go on), memory that survives a restart, and a pause for a
person. See `build_graph` in `backend/app/agent/graph.py`.

**2. What stops the AI from inventing numbers?**
The prompt asks only for printed text and `null` for anything missing (`agent/prompts.py`). The rules
then compare the numbers with each other, and a person has the last word.

**3. Can text inside an invoice trick the AI?**
It can try, but the AI has no tools and cannot approve anything. The worst result is a wrong field,
which the rules or the reviewer can catch. See `agent/extract.py`.

**4. How do you check a GSTIN?**
First the format and state code, then the last character, which is calculated from the other 14. One
wrong character almost always breaks it. See `check_digit` in `checks/gstin.py`.

**5. How do you decide between CGST + SGST and IGST?**
Compare the supplier's state with the place of supply. The same state means CGST + SGST, and another
state means IGST. See `wrong_tax_type` in `checks/gst_rules.py`.

**6. GST rates change. How do you handle that?**
The rates are in one table with dates, and the invoice date picks the row. See `checks/gst_rates.py`.

**7. Two people approve the same invoice at the same moment. What happens?**
Every invoice has a version number. The update only works if the version is still the one the person
saw. The second person gets a message to refresh. See `_change` in `db.py`.

**8. Why do you use a MongoDB transaction?**
The decision and its history entry must be saved together or not at all. See `_change` in `db.py`.

**9. What if Gemini is down or slow?**
Each call has a limit of 60 seconds. Busy errors are tried again after 2, 5 and 12 seconds. Then the
invoice is marked as failed with a clear reason, and Retry continues from the failed step. See
`_call` in `agent/extract.py`.

**10. How do you test without paying for the AI?**
The tests use `FakeReader` in `tests/conftest.py`, which returns prepared readings. The real AI is
measured separately with `scripts/evaluate.py`.

**11. How accurate is it?**
On 13 sample files it read 363 of 363 printed fields correctly and found all 8 expected problems. Say
the next part too: they are clean bills made for this project, so real bills will be harder.

**12. How do you find duplicates?**
By the file's hash, then by supplier, invoice number and financial year. `INV-001` and `INV/1` are
treated as similar. See `compare` in `checks/duplicates.py`.

**13. What is dangerous about a CSV export?**
Excel runs a cell that starts with `=`. A bad supplier name could be a formula, so such cells get a
`'` in front. See `safe_cell` in `routes/invoices.py`.

**14. How does the screen show live progress?**
It asks the server every second while the invoice is being read, then stops. That is simpler than
WebSockets and good enough here. See `useInvoice` in `web/src/api/hooks.ts`.

**15. What would you do before real customers use it?**
Add login and separate accounts, use a paid AI plan with suitable data terms, have a chartered
accountant review the rules, and measure accuracy on real bills.

## 8. Try this yourself

You will understand the project much faster if you break it.

1. In `checks/gst_rules.py`, change `ITEM_TOLERANCE` to `0` and run `npm run test:api`. Which tests
   fail, and why? Change it back.
2. Upload the same sample twice. Read the reason, then find the line in `duplicates.py` that wrote it.
3. Start the app, upload a sample, stop the server, start it again, and approve the invoice.
