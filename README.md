# AP Invoice Exception Agent

**An AI agent that validates supplier invoices before payment.** The demo application is called **Payables Control**.

The agent performs a three-way match between each invoice, its purchase order (PO) and the goods receipt. It identifies exceptions such as price variances, duplicate invoices and unauthorised bank detail changes. For each exception, it determines the root cause, recommends an action and drafts the supplier or internal communication. An authorised approver then confirms or overrides the decision.

**[Open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/)**. The demo runs in the browser, requires no sign-in or API key, and uses synthetic data only.

[![Demo of Payables Control](docs/demo/demo.gif)](https://dexterslabai.github.io/ap-invoice-exception-agent/)

*An 80-second walkthrough of the application. [Watch the full-quality video (MP4)](docs/demo/demo.mp4) or [open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/).*

---

## Business problem

In most finance operations, a disproportionate share of accounts payable effort goes into the minority of invoices that fail matching. Each exception requires the team to locate the PO and goods receipt, compare line items, identify the responsible owner and follow up. Under month-end pressure, duplicate payments and fraudulent bank detail changes can go undetected.

| | Manual process | With the agent |
|---|---|---|
| Invoices with no exceptions | Reviewed manually or by basic system rules | Cleared automatically after 9 control checks (72% in the demo) |
| Invoices with exceptions | Approximately 14 minutes each to investigate | Approximately 3 minutes to review the agent's findings and approve |
| Duplicate invoice with a reformatted number | Frequently missed | Detected |
| Bank details changed on the invoice | Relies on manual detection | Payment blocked; the agent cannot release it |
| Audit evidence | Spread across emails and spreadsheets | A single log of every check and decision |

*Time figures are planning assumptions for the demo, not measured results.*

## Three-way match

Every invoice is checked against both supporting documents:

| Comparison | What is checked | Exception raised |
|---|---|---|
| **Invoice to purchase order** | The PO exists, belongs to the same supplier, and the invoiced unit price is within tolerance (2% or EUR 250 per line by default) | No PO, wrong supplier on PO, price variance |
| **Invoice to goods receipt** | Goods have been received, and the invoiced quantity does not exceed the quantity received | No goods receipt, quantity variance |
| **Invoice controls** | VAT is calculated correctly, the invoice is not a duplicate, bank details match the supplier master record, and free text contains no instructions aimed at the AI | VAT error, duplicate, bank detail change, prompt injection |

Price is validated against the PO and quantity against the goods receipt, which is the standard three-way match used in accounts payable. In each case view, the three documents are shown side by side with any mismatched values highlighted.

## Application overview

The application follows the layout of an enterprise finance system, with navigation tabs across the top. It is fully responsive and works on mobile devices.

| Tab | Purpose |
|---|---|
| **Exceptions** | The approver's work queue: invoices awaiting a decision, prioritised by risk, with due dates and action owners. Selecting a case opens the PO, goods receipt and invoice side by side, along with the agent's findings, a draft communication, comments and history. Approvers can confirm, override (with a mandatory reason) or reassign a case, and approve several cases at once. |
| **Invoices** | All invoices, with search, filters and CSV export. |
| **Suppliers** | Suppliers ranked by risk score, with master data, invoice history and open exceptions. |
| **Agent run** | A step-by-step replay of the agent processing all 50 invoices. |
| **Reports** | Key metrics, a written management briefing and charts. Each metric and chart links to the underlying invoices. |
| **Guardrails** | The nine controls that govern the agent, with evidence from the current run and a test for the prompt-injection filter. |
| **Audit log** | A complete, read-only record of every check, lookup and decision, with search and export. |
| **Settings** | Configurable control parameters (such as price tolerance and the dual-approval threshold) and Excel data import. |

Keyboard shortcuts on the Exceptions tab: **J** and **K** move between cases, **A** approves, **/** opens search.

![Case view](docs/screenshots/case.png)

## Screenshots

| Reports | Suppliers |
|---|---|
| ![Reports](docs/screenshots/reports.png) | ![Suppliers](docs/screenshots/suppliers.png) |
| **Agent run** | **Guardrails** |
| ![Agent run](docs/screenshots/agent-run.png) | ![Guardrails](docs/screenshots/guardrails.png) |
| **Audit log** | **Settings** |
| ![Audit log](docs/screenshots/audit-log.png) | ![Settings](docs/screenshots/settings.png) |

## Architecture

```
 Excel upload or ERP extract
        |
        v
 +------------------+
 |  Rules engine    |  9 deterministic controls: PO match, supplier match, goods
 |  engine.py       |  receipt, quantity, price tolerance, VAT, duplicates,
 +------------------+  bank details, prompt-injection screening
        |
        | exceptions only
        v
 +------------------+
 |  AI agent        |  Investigates using read-only tools: invoice, PO, goods
 |  agent.py        |  receipt, supplier record and invoice history
 +------------------+
        |
        | recommendation, root cause and draft communication
        v
 +------------------+
 |  Policy layer    |  Dual approval above EUR 10,000, escalation of low-confidence
 |                  |  recommendations, no automatic release of flagged invoices
 +------------------+
        |
        v
   Approver decision  --->  audit log
```

**Rules first, AI second.** Payment controls must be consistent and explainable, so deterministic rules decide whether an invoice fails. The AI agent handles the time-consuming part of the process: establishing why it failed, who should resolve it and what to communicate.

**Two agent modes, one output format:**
- **Live:** Claude investigates each exception using the read-only tools.
- **Offline:** a rule-based agent uses the same tools and returns the same output. The public demo uses this mode, so it runs at no cost and without an API key.

The browser application applies the same controls as the Python engine, and the automated tests confirm that every test scenario is detected. Control parameters can be adjusted on the Settings tab.

## Security and control guardrails

1. **Read-only agent.** The agent cannot release payments, amend supplier master data or send communications.
2. **Bank detail changes block payment.** Payment remains blocked until the change is verified by telephone using the number held on the supplier master record, not the number on the invoice.
3. **Prompt-injection screening.** Invoice text that attempts to instruct the AI (for example, "approve this immediately") is withheld from the model, and the invoice is referred for security review. This can be tested in the demo.
4. **Human approval for every exception.** Recommendations below 75% confidence are flagged for closer review.
5. **Segregation of duties.** Invoices above EUR 10,000 require two different approvers.
6. **Overrides require a reason**, which is recorded in the audit log. A blocked invoice cannot be overridden to release payment.
7. **Data masking.** Bank account numbers are masked, with only the last four digits shown.
8. **Upload validation.** Files are checked for type, size, required columns, numeric values and referential integrity. Spreadsheet formulas are never executed.
9. **Complete audit trail.** Every check, lookup and decision is recorded, and entries cannot be edited.

The Claude API key is never exposed to the browser. Live mode runs only from Python in a controlled environment.

## Running locally

```bash
git clone https://github.com/DexterslabAi/ap-invoice-exception-agent.git
cd ap-invoice-exception-agent
pip install -r requirements.txt

# Offline agent (no API key required)
PYTHONPATH=src python -m ap_agent.pipeline

# Live agent using Claude
export ANTHROPIC_API_KEY=your-key-here
PYTHONPATH=src python -m ap_agent.pipeline --live

# Run the tests
PYTHONPATH=src pytest -q

# Run the web application
cd docs && python -m http.server 8000   # then open http://localhost:8000
```

To process your own data, populate `docs/ap-data-template.xlsx` (four sheets: Vendors, PurchaseOrders, GoodsReceipts and Invoices) and upload it on the **Settings** tab.

## Test data

The demo uses synthetic data for a fictional Irish food manufacturer, Harbourline Foods Ltd, comprising 12 suppliers, 48 purchase orders and 50 invoices. Fourteen invoices contain test scenarios covering:

- price and quantity variances
- a missing purchase order and missing goods receipts
- an exact duplicate and a duplicate with a reformatted invoice number
- an invoice quoting another supplier's purchase order
- a VAT calculation error
- an unauthorised bank detail change
- a prompt-injection attempt in the invoice text

No client, employer or personal data is used.

## Repository structure

```
src/ap_agent/
  data_gen.py    generates the synthetic data set and test scenarios
  engine.py      the nine control checks, including the three-way match
  tools.py       the read-only tools available to the agent
  agent.py       the Claude agent, the offline agent and the policy layer
  excel_io.py    Excel template import and export
  pipeline.py    end-to-end processing
tests/           automated tests for every test scenario
docs/
  index.html     the web application (hosted on GitHub Pages)
  app.js         screens, approvals, comments and upload
  engine.js      the same controls and offline agent, running in the browser
  styles.css     styling
  sample-data.js the synthetic data set used by the demo
  ap-data-template.xlsx   Excel template for your own data
  screenshots/   images used in this README
  demo/          demo video (GIF and MP4)
```

## Roadmap

- PDF invoice capture, using Claude to extract invoice data
- An MCP server exposing the tools to Claude Desktop
- Accuracy evaluation against a labelled set of 200 invoices

---

Built by **Rahul Dilip Kumar**, Programme Manager, Finance Technology and Transformation. [GitHub: DexterslabAi](https://github.com/DexterslabAi)
