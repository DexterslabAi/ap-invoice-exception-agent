# AP Invoice Exception Agent

**An AI agent that checks supplier invoices before they are paid.** It runs a three-way match against the purchase order and goods receipt, catches duplicates, VAT errors and bank detail fraud, investigates each exception with read-only tools, and proposes a decision for a person to approve.

**[Open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/)**. It runs in your browser with no sign-up or API key, on synthetic data.

![Executive summary](docs/screenshots/overview.png)

---

## The business problem

In a typical shared services centre, accounts payable teams spend most of their effort on the 20 to 30% of invoices that fail matching. Each exception means pulling the PO, finding the receipt, comparing lines, working out who owns the problem and writing to them. Meanwhile, duplicate payments and invoice redirection fraud slip through when teams are under pressure at month end.

| | Manual review | With the agent |
|---|---|---|
| Clean invoices | Checked by hand or by basic ERP rules | Cleared automatically after nine controls (72% touchless in the demo) |
| Exceptions | About 14 minutes each to investigate | About 3 minutes to review the agent's finding and approve |
| Duplicate with a reformatted number | Often missed | Caught by normalised number and amount matching |
| Bank details changed on an invoice | Depends on the clerk spotting it | Hard block, and the agent cannot release it |
| Evidence for audit | Spread across email | One append-only log of every check, tool call and decision |

*The time figures are planning assumptions used for the demo, not measured results.*

## What the demo shows

| Screen | What you can do |
|---|---|
| **Executive summary** | A written briefing, RAG status, and KPI cards that each open the matching invoices |
| **Analytics** | Daily intake by outcome, exceptions by type, value at risk by decision, top risk suppliers, control failure rates. Select any bar to filter the queue. |
| **Agent run** | Watch all 50 invoices being processed, with every tool call and guardrail action logged as it happens |
| **Exception queue** | Search, filter and sort. Open a case to see the PO, receipt and invoice side by side, the agent's reasoning, and a draft email. Approve or override it. |
| **Guardrails and audit** | Nine guardrails with live evidence, a prompt-injection tester, and an exportable audit log |
| **Data** | Drag and drop your own Excel file. It is validated and processed in the browser, and nothing is uploaded. |

## Architecture

```
 Excel / ERP extract
        |
        v
 +------------------+     9 deterministic controls (explainable, auditable)
 |  Rules engine    |---> PO found, supplier match, GRN found, quantity, price tolerance,
 |  engine.py       |     VAT, duplicates, bank details, prompt-injection scan
 +------------------+
        | exceptions only
        v
 +------------------+     read-only tools: get_invoice, get_purchase_order,
 |  Triage agent    |---> get_goods_receipt, get_vendor, search_invoice_history,
 |  agent.py        |     search_open_pos
 +------------------+
        | recommendation + draft message + trace
        v
 +------------------+
 |  Guardrails      |---> dual approval over EUR 10k, low-confidence escalation,
 |  with_guardrails |     never auto-release, hard block on bank change
 +------------------+
        |
        v
   Human decision  --->  append-only audit log
```

**Rules first, AI second.** Payment controls must be deterministic and explainable, so the rules engine decides what fails. The agent's job is to work out why, who owns it and what to do, which is the slow, manual part of AP work.

**Two agent modes, one contract.**
- `live`: Claude investigates with tool use (`ClaudeAgent`).
- `offline`: a deterministic playbook agent calls the same tools and returns the same JSON. It powers the public demo and CI, so the repo runs at no cost and with no API key.

The browser demo (`docs/engine.js`) is a direct port of the Python engine. The same rules run in both places, and the test suite checks the injected scenarios.

## Security guardrails

1. **Read-only agent.** The model has no tool that can release a payment, edit supplier data or send email.
2. **Bank change hard block.** Release is locked until the change is verified by phone, using the number on the master file and never the one on the invoice.
3. **Prompt-injection quarantine.** Invoice free text that tries to instruct an AI is withheld from the model (`tools.get_invoice`) and routed to security review. Try it in the demo.
4. **Human approval on every exception**, with escalation under 75% confidence.
5. **Segregation of duties.** Two different approvers are needed above EUR 10,000.
6. **Overrides need a reason**, which is logged against the user. A blocked invoice cannot be overridden to Release.
7. **Data masking.** Bank account numbers are masked everywhere.
8. **Safe file input.** Type, size, schema, number and reference checks. Formulas are never run, and CSV exports neutralise formula injection.
9. **Append-only audit log** of every control result, tool call, guardrail action and decision.

The API key is never sent to the browser. Live mode runs only from Python.

## Run it locally

```bash
git clone https://github.com/DexterslabAi/ap-invoice-exception-agent.git
cd ap-invoice-exception-agent
pip install -r requirements.txt

# Offline agent: no key needed
PYTHONPATH=src python -m ap_agent.pipeline

# Live Claude agent
export ANTHROPIC_API_KEY=sk-ant-...
PYTHONPATH=src python -m ap_agent.pipeline --live

# Tests
PYTHONPATH=src pytest -q

# Web demo
cd docs && python -m http.server 8000   # open http://localhost:8000
```

To use your own data, edit `docs/ap-data-template.xlsx` (four sheets: Vendors, PurchaseOrders, GoodsReceipts, Invoices) and drop it onto the Data screen.

## Synthetic data

`data_gen.py` creates a fictional Irish food manufacturer, Harbourline Foods Ltd, with 12 suppliers, 48 purchase orders and 50 invoices. Fourteen invoices carry injected exceptions: price and quantity variances, a missing PO, missing receipts, an exact and a reformatted duplicate, a wrong supplier on a PO, a VAT error, a bank detail change and a prompt-injection attempt. All names, numbers and bank references are invented. No client or employer data is used.

## Project structure

```
src/ap_agent/
  data_gen.py    synthetic P2P data with injected exceptions
  engine.py      three-way match and control checks
  tools.py       read-only tools (shared by Claude and the offline agent)
  agent.py       ClaudeAgent, OfflineAgent and the guardrail wrapper
  excel_io.py    Excel template export and import
  pipeline.py    end-to-end run, writes results and demo data
tests/           control tests for every injected scenario
docs/            the web demo (GitHub Pages)
```

## Roadmap

- PDF invoice extraction with Claude vision, feeding the same engine
- MCP server exposing the tools to Claude Desktop
- Accuracy evaluation on a labelled set of 200 invoices

---

Built by **Rahul Dilip Kumar**, Programme Manager in Finance Technology and Transformation. [GitHub: DexterslabAi](https://github.com/DexterslabAi)
