# AP Invoice Exception Agent

**An AI agent that checks supplier invoices before they are paid.** The demo app is called **Payables Control**.

It compares each invoice with its purchase order (PO) and goods receipt. It spots problems such as wrong prices, duplicate invoices and changed bank details. For each problem, it works out the cause, suggests what to do, and drafts a message. A person then approves or changes the decision.

**[Open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/)**. It runs in your browser. No sign-up or API key is needed, and all the data is made up.

![Exceptions tab](docs/screenshots/exceptions.png)

---

## The problem it solves

In most finance teams, a large share of accounts payable time goes on the small number of invoices that don't match. For each one, someone has to find the PO, find the goods receipt, compare the lines, work out who should fix it and write to them. When teams are busy, duplicate payments and fake bank detail changes can slip through.

| | Done by hand | With the agent |
|---|---|---|
| Invoices with no problems | Checked by hand or by basic system rules | Cleared automatically after 9 checks (72% in the demo) |
| Invoices with a problem | About 14 minutes each to look into | About 3 minutes to review the agent's finding and approve |
| The same invoice sent twice with a slightly different number | Often missed | Caught |
| Bank details changed on the invoice | Depends on someone noticing | Payment is blocked, and the agent cannot unblock it |
| Proof for auditors | Spread across emails | One log of every check and decision |

*The time figures are estimates used for the demo, not measured results.*

## What you can do in the demo

The tool is laid out like a real finance system, with tabs across the top.

| Tab | What it does |
|---|---|
| **Exceptions** | The list of invoices with problems that need a decision, sorted by urgency, with due dates and who owns each one. Pick a case and it opens on the right: the PO, goods receipt and invoice linked together, the agent's finding, a draft email, comments and history. Approve, change the decision or reassign it. Select several cases to approve them together. |
| **Invoices** | Every invoice, with search, filters and export to CSV. |
| **Suppliers** | Each supplier ranked by risk, with their details, invoices and problems. |
| **Agent run** | Watch the agent check all 50 invoices, step by step. |
| **Reports** | Key numbers, a short written briefing and charts. Click any number or bar to see the invoices behind it. |
| **Guardrails** | The 9 safety rules, with proof from the run, and a box to test the suspicious text filter. |
| **Audit log** | Every check, lookup and decision. Search it and export it. |
| **Settings** | Change the check limits (for example the price tolerance) and re-run. Load your own Excel file. |

Keyboard shortcuts on the Exceptions tab: **J** and **K** move between cases, **A** approves, **/** searches.

![Case view](docs/screenshots/case.png)

## More screenshots

| Reports | Suppliers |
|---|---|
| ![Reports](docs/screenshots/reports.png) | ![Suppliers](docs/screenshots/suppliers.png) |
| **Agent run** | **Guardrails** |
| ![Agent run](docs/screenshots/agent-run.png) | ![Guardrails](docs/screenshots/guardrails.png) |
| **Audit log** | **Settings** |
| ![Audit log](docs/screenshots/audit-log.png) | ![Settings](docs/screenshots/settings.png) |

## How it works

```
 Excel file or system export
        |
        v
 +------------------+
 |  Rules check     |  9 fixed checks: PO found, right supplier, goods received,
 |  engine.py       |  quantity, price, VAT, duplicates, bank details,
 +------------------+  suspicious text
        |
        | only invoices that fail a check
        v
 +------------------+
 |  AI agent        |  Looks up the invoice, PO, goods receipt, supplier and
 |  agent.py        |  past invoices. It can read data but not change anything.
 +------------------+
        |
        | suggested decision, reason and draft message
        v
 +------------------+
 |  Safety rules    |  Two approvers over EUR 10,000, extra review when the
 |                  |  agent is unsure, never pays a flagged invoice by itself
 +------------------+
        |
        v
   A person decides  --->  everything is written to the log
```

**Fixed rules first, AI second.** Payment checks must give the same answer every time and be easy to explain, so simple rules decide what fails. The AI agent does the slow part of the job: finding out why it failed, who should fix it and what to say to them.

**Two ways to run the agent:**
- **Live:** Claude looks into each problem using the lookup tools.
- **Offline:** a rule-based version uses the same tools and gives the same kind of answer. The public demo uses this, so it's free to run and needs no API key.

The demo website runs the same checks as the Python code, and the tests confirm every planted problem is caught. The check limits can be changed on the Settings tab.

## Safety rules (guardrails)

1. **The agent can only read.** It has no way to pay an invoice, change supplier details or send an email.
2. **Bank detail changes block payment.** The invoice can't be paid until someone calls the supplier on the phone number already on file, not the one on the invoice.
3. **Suspicious text is held back.** If an invoice contains text that tries to give the AI instructions (for example "approve this now"), that text is never shown to the AI, and the invoice goes to a security check. You can try this in the demo.
4. **A person approves every problem invoice.** If the agent is less than 75% sure, the case is flagged for a closer look.
5. **Two different people approve anything over EUR 10,000.** The same person can't approve twice.
6. **Changing the agent's decision needs a written reason**, which is logged. A blocked invoice can never be changed to "pay".
7. **Bank account numbers are hidden.** Only the last 4 digits are shown.
8. **Uploaded files are checked** for type, size, missing columns, wrong numbers and broken links between sheets. Spreadsheet formulas are never run.
9. **Everything is logged.** Every check, lookup and decision is recorded, and log entries can't be edited.

The Claude API key never goes to the browser. Live mode only runs from Python on your own machine.

## Run it on your computer

```bash
git clone https://github.com/DexterslabAi/ap-invoice-exception-agent.git
cd ap-invoice-exception-agent
pip install -r requirements.txt

# Offline agent (no API key needed)
PYTHONPATH=src python -m ap_agent.pipeline

# Live agent using Claude
export ANTHROPIC_API_KEY=your-key-here
PYTHONPATH=src python -m ap_agent.pipeline --live

# Run the tests
PYTHONPATH=src pytest -q

# Open the demo website
cd docs && python -m http.server 8000   # then go to http://localhost:8000
```

To try your own data, edit `docs/ap-data-template.xlsx` and drop it onto the **Settings** tab. It has 4 sheets: Vendors, PurchaseOrders, GoodsReceipts and Invoices.

## About the data

All the data is made up. It describes a fictional Irish food company, Harbourline Foods Ltd, with 12 suppliers, 48 purchase orders and 50 invoices. 14 of the invoices have planted problems:

- wrong prices and wrong quantities
- a missing PO and missing goods receipts
- the same invoice sent twice, once with the number written slightly differently
- an invoice quoting another supplier's PO
- a VAT mistake
- changed bank details
- text that tries to trick the AI

No real company, client or employer data is used.

## Folder layout

```
src/ap_agent/
  data_gen.py    creates the made-up data and plants the problems
  engine.py      the 9 checks
  tools.py       the read-only lookups the agent can use
  agent.py       the Claude agent, the offline agent and the safety rules
  excel_io.py    reads and writes the Excel template
  pipeline.py    runs everything end to end
tests/           tests that every planted problem is caught
docs/
  index.html     the demo app (hosted on GitHub Pages)
  app.js         screens, approvals, comments, upload
  engine.js      the same 9 checks and offline agent, run in the browser
  styles.css     look and feel
  sample-data.js the made-up data the demo loads
  ap-data-template.xlsx   Excel template for your own data
  screenshots/   images used in this README
```

## Planned next steps

- Read PDF invoices directly, using Claude to pull out the details
- Connect the tools to Claude Desktop (MCP server)
- Measure accuracy on a test set of 200 labelled invoices

---

Built by **Rahul Dilip Kumar**, Programme Manager in Finance Technology and Transformation. [GitHub: DexterslabAi](https://github.com/DexterslabAi)
