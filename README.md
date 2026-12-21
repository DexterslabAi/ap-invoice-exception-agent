# AP Control Centre

[![Tests](https://github.com/DexterslabAi/ap-invoice-exception-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/DexterslabAi/ap-invoice-exception-agent/actions/workflows/tests.yml)
[![Quality gates](https://github.com/DexterslabAi/ap-invoice-exception-agent/actions/workflows/quality.yml/badge.svg)](https://github.com/DexterslabAi/ap-invoice-exception-agent/actions/workflows/quality.yml)
![Accessibility: WCAG 2.2 AA](https://img.shields.io/badge/accessibility-WCAG%202.2%20AA-1D8150)
![Lighthouse accessibility 100](https://img.shields.io/badge/Lighthouse%20accessibility-100-1D8150)
![Data: synthetic](https://img.shields.io/badge/data-synthetic-2453C6)

**An AI agent that checks every supplier invoice, vendor master change and payment run before money leaves the bank.** AP Control Centre is the web app built on this agent, covering the Procure to Pay (P2P) process from invoice receipt to the released payment file.

A rules engine screens each open invoice against 24 controls (two-way and three-way match, duplicates, bank details, VAT, Relevant Contracts Tax, payment terms, withholding tax) and each vendor master change against 8 more, including Verification of Payee. Failed invoices go on an automatic payment block. For each exception, the agent investigates with read-only tools, finds the root cause, recommends an action, drafts the supplier or internal message and routes it to the owner. A person approves, overrides or reassigns the decision. The weekly payment run is then proposed, approved and released by three different people.

**[Open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/)**. The demo runs in the browser, requires no sign-in or API key, and uses synthetic data only.

[![Demo of AP Control Centre](docs/demo/ap-control-centre-3.6.gif)](https://dexterslabai.github.io/ap-invoice-exception-agent/)

*A 111-second walkthrough of version 3.6: Home with the agent investigating every exception live, the agent log, a bank details mismatch, two-way matching for services and non-stock items (delivery not confirmed, billed above the PO quantity, a price outside the two-way tolerance and a stock item set to two-way), the match type filter and settings, a duplicate, a vendor bank change with no callback, an impersonation request, sanctions screening, non-PO approval limits, the supplier query desk, an OCR capture check, invoice intake, intercompany netting, GR/IR accruals, duplicate recovery, early payment offers, payment practices, team KPIs and the payment proposal. [Watch the full-quality video (MP4)](docs/demo/ap-control-centre-3.6.mp4) or [open the live demo](https://dexterslabai.github.io/ap-invoice-exception-agent/).*

---

## Business problem

Most accounts payable effort goes into the minority of invoices that fail matching, and most payment losses come from a handful of events: a duplicate paid twice, a bank account changed by a fraudulent email, an overcharge nobody spotted. Teams find these late, chase them by email and approve the payment run without a clear view of what is held back and why.

| | Manual process | With AP Control Centre |
|---|---|---|
| Clean invoices | Reviewed by basic system rules, often by hand | Cleared after 24 control checks (94% first-pass match rate in the demo) |
| Invoice exceptions | Locate the PO, receipt and supplier record, then chase the owner | Three-way match evidence, root cause, owner and draft message, ready to approve |
| Duplicate invoices | Exact matches only; reformatted numbers and second supplier records are missed | Same supplier, reformatted number and cross-supplier (same VAT number) duplicates are held for review |
| Bank details | Relies on someone noticing the change | Any mismatch with the supplier master blocks payment; changes need a callback to the number on file and a 14-day cooling-off |
| Payment run | One approval, limited view of blocked items | Proposal with discounts, credit notes, withholding tax and every blocked invoice listed; proposer, approvers and treasury release are separate people |
| Audit evidence | Spread across email, spreadsheets and the ERP | One log of every check, lookup and decision, exported as an Excel evidence pack with a SHA-256 fingerprint |

*Figures come from the synthetic demo data set, not from a live client.*

## What the controls check

| Area | Checks | Example exceptions in the demo |
|---|---|---|
| **Three-way match** | PO found, supplier matches the PO, price within tolerance (2% or EUR 250 per line, or the supplier's tolerance group: commodity ingredients 3% or EUR 400, capital and construction items 0%), goods receipt or service entry posted, and quantity within what has been received across every receipt on the PO, net of goods returned, less what earlier invoices have already billed | Sunflower oil billed at EUR 1,612 against EUR 1,480 on the PO; oats 2.6% above the PO accepted in the commodity band; a conveyor guard panel 1.5% above the PO blocked in the capital band; a short delivery; cartons billed beyond the second delivery when the first is already invoiced; cleaning services with no service entry |
| **Two-way match** | Services and non-stock items can be set to two-way match (PO and invoice, no receipt) per PO line by the buyer. Two-way lines use a tighter price tolerance (1% or EUR 100 per line), cannot be billed above the PO quantity less what is already invoiced, and need the requester to confirm delivery above EUR 5,000. The requester records the confirmation in the app; the AP processor cannot, and the invoice cannot be released until it is recorded. Stock items are always matched three-way | A call-out rate billed 1.6% above the PO, inside the three-way tolerance but outside the two-way one; fuses billed beyond the quantity left on the PO; a EUR 10,553 software subscription with no confirmation; a stock item set to two-way by mistake |
| **Duplicates** | Same supplier and amount within 45 days, reformatted invoice numbers, a second supplier record with the same VAT number. A recurring fee billed for a new service period on the same PO line is a separate charge, not a duplicate | A paid invoice sent again as a reminder; 07-48216 resent as 0748216; the same invoice billed through a duplicate supplier record |
| **Bank and fraud** | Bank details match the supplier master, no payment inside the cooling-off period after a bank change, no instruction-like text | An invoice asking for payment to a new GB account; free text telling an AI reviewer to approve it |
| **Tax and terms** | VAT arithmetic, VAT treatment (reverse charge for EU goods and non-EU services), payment terms match the master and run from the baseline date (by default the later of the invoice date and the date AP received it, so back-dated invoices do not shorten the terms; set in Settings), withholding tax certificate valid | 25% VAT charged; Irish VAT on an EU reverse charge supplier; 14-day terms on a NET30 supplier; an expired US treaty certificate |
| **Relevant Contracts Tax** | Construction work under a contract notified to Revenue is reverse charged for VAT (the supplier charges none), and each payment is made net of RCT at the rate on Revenue's deduction authorisation (0%, 20% or 35%), paid to Revenue on the supplier's behalf | Stage 2 of a hopper line installation paid net of EUR 3,720 RCT; a welding contractor charging 13.5% VAT on relevant contract work |
| **Charges not on the PO** | Freight, fuel surcharges and other charges not on the PO are accepted up to the unplanned delivery cost limit (EUR 50 per invoice, set in Settings) and posted to freight inwards; above it they are blocked for the buyer | A EUR 35 delivery charge accepted; a EUR 185 fuel and energy surcharge held for the buyer |
| **Verification of Payee** | Every new supplier bank account and urgent payment is checked with the payee's bank under the EU Instant Payments Regulation: the account holder's name must match the supplier. A close match is held for a callback; no match is rejected | A bank change where the bank holds the account under a slightly different trading name; an urgent payment to an account held by a different company |
| **Final invoices and closed POs** | A final invoice closes the PO and releases the rest of the commitment; any later invoice against a closed PO is blocked for the buyer. The Purchase orders screen shows ordered, invoiced and open value per PO | A fourth inspection visit billed after the final invoice closed a four-visit order |
| **Supplier onboarding** | New suppliers need an EU VAT number that is valid on VIES and a bank letter on headed paper; bank changes need the bank letter too. Suppliers with no activity for 18 months (set in Settings) are blocked until their bank details, VAT number and screening are re-verified | A German supplier whose VAT number fails VIES; a bank change by email with no bank letter; a stainless steel supplier reactivated after 18 months |
| **Holiday cover** | Approval authority is delegated for a fixed period of up to 30 days, with the delegator's limits, logged on every approval as on behalf of the delegator. Cover cannot go to someone whose duties conflict (for example, a treasury releaser covering a run approver) | Legal fees approved by the AP manager on behalf of the financial controller during her leave pass; the same delegate's approval a week before the cover started does not |
| **Posting preview** | Each invoice shows the journal AP will post: GR/IR at PO price with purchase price variance, expense account by supplier category, freight inwards, input VAT or reverse charge self-accounting, and the creditor. Every journal balances. Capital lines post to assets under construction against the asset number on the PO, not to an expense account | A hopper line stage payment posted to asset AUC-26004, with 13.5% VAT self-accounted on both sides |
| **Vendor master changes** | Approver is not the requester, request from a verified channel, callback to the number held on file, no existing supplier with the same VAT number, supplier screened against the watch list | A bank change by email with no callback; a terms change approved by the person who requested it |
| **Sanctions screening** | Every supplier name compared with a watch list after legal forms (Ltd, LLC, UAB) are removed; 80% similarity or more is a potential match and blocks payment | A freight forwarder set up in November without screening, 86% similar to a watch list entry (the list is fictional) |
| **Bank returns** | pain.002 acknowledgement and camt.054 settlement for every payment file; a returned payment blocks the invoice until it is reissued to a verified account | A payment returned with reason AC04 (account closed) while the supplier's new account is awaiting approval |
| **Non-PO approval** | Invoices without a PO need approval under the delegation of authority matrix (budget holder EUR 5,000, department head EUR 25,000, financial controller EUR 100,000, CFO above); the processor cannot approve their own invoice | EUR 18,450 of legal fees approved only by a budget holder |
| **Foreign currency** | Invoice currency matches the supplier master and PO; GBP and USD converted to EUR at the reference rate for approval limits, the payment run and reports | A GBP supplier billing in EUR against a GBP purchase order |
| **IBAN and BIC** | New bank details pass the IBAN length and ISO 13616 check digit test, and the BIC matches the IBAN country, before a change can be approved | A bank change with two digits swapped in the IBAN |
| **Supplier query desk** | Each supplier email, portal message or statement is classified, matched to the ledger and answered with a draft reply in supplier-safe wording (no fraud, duplicate or screening reasons disclosed); a person approves every reply; senders not on file and bank change requests are stopped | A statement with an invoice we never received; an email from a lookalike domain asking to change bank details; a supplier message telling the AI to approve all invoices |
| **Payment execution** | Each payment is routed by currency and urgency (SEPA, SEPA Instant up to EUR 100,000, or SWIFT) from the matching house bank account; down payments are cleared against the final invoice; a settled payment can be voided only by treasury with a reason and is reissued through a new approved run | A payment sent to the wrong account, voided and reissued; a 30% down payment deducted from the final invoice |
| **Credit notes and returns** | Credit notes are matched to the invoice line they correct, so a price credit clears the price block and the invoice is paid net of it. Goods returned to the supplier reduce the quantity received; AP raises a debit note for the returned quantity, which clears the quantity block | A handrail price variance cleared by the supplier's credit note; pipette tips returned with a broken seal and still billed |
| **Period end** | Goods received not invoiced are accrued at PO price with a reversing journal; monthly services with no invoice for the period are accrued at the PO price; invoices in hand that belong to the next period (dated after the period end, or billing a later service month) post to the next period; invoices with no receipt are listed; supplier statements are reconciled line by line | A service entry posted on 25 November with no invoice; November contract cleaning not yet invoiced (EUR 3,180 accrued); a December managed print invoice received on 25 November; a supplier statement that omits an invoice on our ledger |
| **Invoice capture** | PEPPOL e-invoices (UBL, PEPPOL BIS Billing 3.0) are read field by field; PDF and paper invoices are read by OCR with a confidence score per field, and any field below 85% blocks payment until a person checks the image | A paper invoice where OCR read the gross amount at 58% confidence |
| **Intercompany** | Invoices from group companies stay out of the supplier run and are netted monthly by company code, only once the partner's receivable agrees with our payable | A Dutch group company booked an IT recharge at EUR 9,540; our invoice says EUR 9,450 |
| **VAT return** | Input VAT for the VAT3 return from AP postings in the period: deductible VAT by rate, reverse charge self-accounted on both sides (T1 and T2), EU goods (E2) and services (ES2) received. Invoices with an open VAT finding are held from the return until corrected | A VAT calculation error, wrong VAT treatment and VAT charged under RCT held back |
| **Retentions** | Construction stage payments hold back 5% until completion (half at practical completion, half after the defects liability period). Retention is deducted before RCT, so RCT applies to the amount paid | EUR 930 held on hopper line stage 2, EUR 1,860 held to date |
| **Credit requests** | A "Request credit note" decision opens a request; a credit note quoting the invoice closes it, and a chase is drafted after 14 days (set in Settings) | One credit received, one overdue with a drafted chase, one recent |
| **Supplier risk** | One score per supplier from screening, bank changes, Verification of Payee, onboarding checks, dormancy and open findings, banded high, medium and low for review before the run. The score informs review; it never releases or blocks a payment | A supplier targeted by a bank change fraud rated high 100 |
| **Payment file integrity** | The payment file carries every payment and every credit note, down payment and duplicate offset netted against it, so its control total equals the approved run. It is fingerprinted with SHA-256 at approval and rebuilt at release; any change to a bank account or amount blocks the release. Credits and offsets are never netted below zero; the balance is carried to the next run | A beneficiary account altered in the file after the run was approved |
| **Cash and recovery** | Dynamic discounting offers early payment on approved invoices at an annual rate, pro rata to the days paid early; paid history is re-checked for duplicates that got through, with a drafted claim and an offset against the next payment | An invoice paid twice, the second time with its number keyed as 0472070 instead of 04-72070 |
| **Urgent payments** | Request from the company email domain, account on the supplier master, a posted and payable invoice, not already due in the regular run; two approvers, then treasury release | A genuine request when a supplier puts the account on stop; an email from a lookalike domain asking for EUR 48,650 to be paid today to a new account |

Every threshold can be changed on the **Settings** tab, and the controls re-run immediately.

### Outcomes

| Finding | Payment block | Agent recommendation | Owner |
|---|---|---|---|
| Bank details mismatch | Yes | Keep blocked, verify by callback | Treasury and fraud team |
| Suspected duplicate | Yes | Reject as duplicate (or Release if a person confirms a false positive, with a written reason) | AP team |
| Price or quantity variance | Yes (price block, quantity block) | Request credit note, or await receipt | Buyer, goods-in |
| No PO, supplier mismatch on PO | Yes | Hold for PO confirmation | Buyer |
| VAT error or wrong VAT treatment | Yes | Return to supplier | AP team, tax team |
| Payment terms differ | Yes | Release on master terms | AP team |
| Withholding tax certificate expired | Yes | Release net of withholding tax | Tax team |
| Recent bank change | Yes | Hold until cooling-off ends | Treasury |
| VAT charged under RCT | Yes | Return to supplier | Tax team |
| Charge not on the PO above the limit | Yes (price block) | Hold for buyer approval | Buyer |
| Payee name close match or no match | Change not approved | Hold for callback (close match); Reject change (no match) | Vendor master team, treasury and fraud team |
| Payment returned by the bank | Yes | Hold for new bank details, then Reissue payment | Treasury |
| Watch list match | Yes | Hold for compliance review (invoice); Block supplier, refer to compliance (supplier record) | Compliance |
| Urgent payment request | Not paid until approved | Approve urgent payment (two approvers, then treasury release), or Reject request | AP manager, treasury and fraud team |

The agent never auto-rejects. A suspected duplicate stays on payment block until a person decides.

## Application overview

The application is built as a working tool rather than a dashboard. It follows familiar enterprise finance patterns: a shell bar with six areas, a context line that always shows the company, period, payment run status, open payables and period lock, worklists, object pages with header facts, sections and an action toolbar, and list reports with filter bars and an export toolbar. It is fully responsive and works on mobile devices.

| Area | Screen | Purpose |
|---|---|---|
| **Home** | Home | Payables position: open and overdue payables, days payable outstanding (DPO), first-pass match rate, open exceptions, the payment run, cash requirement by payment run, ageing, exceptions by type, savings (duplicates stopped, overcharges held, discounts captured and at risk) and the items that need attention. A **Run agent** button on every screen replays the agent. |
| **My work** | My work | The exception queue, prioritised by severity and value. Each item opens an object page with the agent's recommendation, control results, the two-way or three-way match (PO, receipt or requester confirmation, invoice and line comparison), the draft message, the agent's steps, related items, comments and history. |
| | Supplier queries | The AP mailbox: every supplier query with its category, sender check, two working day reply target and the agent's recommendation. Each opens with the message, the ledger lookup and the draft reply. |
| **Payables** | Invoices | Every invoice with its lifecycle stage (received, parked, posted, blocked, approved, in run, paid), payment status and control results. |
| | Purchase orders | Ordered, invoiced and open value per PO, the final invoice that closed it, invoices received after close and the asset on capital orders. |
| | Suppliers | The vendor master with terms, VAT treatment, masked bank account, last bank change, last activity (dormant suppliers flagged), open balance and risk. |
| | Vendor master changes | Bank, terms, address and new supplier requests with channel, callback and approver. |
| | Sanctions screening | Every supplier with its closest watch list entry, similarity score and result. |
| | Supplier risk | A risk score and band per supplier with the reasons behind it. |
| | Credit notes | Credit and debit notes, the invoice line each is matched to, and whether they are applied in the run. |
| | Credit requests | Credit notes requested from suppliers: received, awaiting, or due for a chase with a drafted reminder. |
| | Debit balances | Suppliers whose open credits exceed their open invoices, with a refund request drafted for review. |
| | Returns and debit notes | Goods returned to suppliers after receipt, their value at PO price, the invoice that still bills them, and the debit note AP raises to clear the quantity block. |
| | Statement reconciliation | Supplier statements of account matched to the ledger: invoices we never received, items missing from the statement, amount differences and credit notes. |
| | Invoice intake | Invoices by channel (PEPPOL, email PDF, paper scan) with the touchless rate and OCR confidence, and the open invoices with the weakest captured fields. |
| | Intercompany | Company codes, intercompany payables and receivables against the partner's books, differences held, and the net settlement for monthly netting. |
| | Duplicate recovery | Invoices paid twice, a drafted claim to the supplier, and an offset against the supplier's next payment. |
| | GR/IR and accruals | Goods received not invoiced at the period end, accrued at PO price, with the reversing accrual journal (CSV export) and invoices received with no goods receipt. |
| **Payments** | Payment proposal | The current run: included invoices, early payment discounts, credit notes, withholding tax, net payment, and every blocked invoice with its block reason. AP can hold an invoice or block a supplier for the run with a written reason; any edit clears approvals already given, and whoever edits cannot approve. Approve and release with segregation of duties. Each payment shows its method (SEPA, SEPA Instant or SWIFT) and house bank; payment files are grouped by method and currency, and down payments are cleared against the final invoice. |
| | Retentions | Retention held on construction contracts, stage by stage, and the release terms. |
| | Urgent payments | Off-cycle payment requests with their checks: sender domain, bank account, invoice and the regular run. Two approvers to pay, one to reject, then treasury release. |
| | Early payment offers | Dynamic discounting: approved invoices due later that suppliers can choose to have paid now for a pro rata discount; accepted offers join the run. |
| | Payment runs and bank status | Released runs with proposer, approvers and releaser, the bank acknowledgement (pain.002) and settlement (camt.054), and returned payments with the bank reason code. Treasury can void a settled payment with a reason and reissue it in the next run. Remittance advices are drafted per supplier for review before sending. |
| | Payment calendar | Weekly runs and AP close milestones, moved before Irish public holidays. |
| **Reports** | AP report | RAG-rated headline figures, a written AP manager briefing, ageing by supplier and open items by owner. |
| | Payment practices | Average days to pay, the share paid within 30 and 60 days, invoices paid late, and the statutory interest and fixed compensation under the EU Late Payment Directive. |
| | Realised FX | Exchange gains and losses on paid GBP and USD invoices (rate at posting against rate at payment) and the settlement journal. |
| | VAT return | The AP side of the VAT3 return: T1, T2, E2 and ES2, input VAT by rate and invoices held back. |
| | Team KPIs | Touchless rate, exception ageing against a 5 working day service level, escalated items and volume per processor. |
| | Root causes | Exceptions since September by cause and by supplier, with the cumulative share and the upstream fix for the main causes. |
| | Audit evidence pack | One Excel workbook for audit (decisions, control results, payment run, vendor changes, settings and the full log) with a SHA-256 fingerprint of the audit log. |
| | Agent activity | A replay of the agent reviewing every flagged item, tool call by tool call. |
| | Agent accuracy | The agent's recommendation against the final human decision on closed exceptions: agreement rate by type and month, and every override with its reason. |
| | Audit log | Every rule result, lookup, recommendation and human decision, with CSV export. |
| **Admin** | Period close | AP close checks, the invoice cut-off (invoices for the next period and service accruals with their reversing journal), then close and reopen with a written reason. |
| | Users and roles | Users, a permissions matrix and the segregation of duties rules. |
| | Integrations | ERP extract, invoice capture, bank payment files (ISO 20022 pain.001 and camt.054), vendor portal, identity provider and Claude API. Simulated in the demo. |
| | Delegation of authority | Approval limits for invoices without a PO, holiday cover (add, revoke, with segregation of duties checks), the result for each invoice, and the exchange rates used for foreign currency invoices. |
| | Controls | The guardrails that govern the agent, with live evidence and a test for the prompt-injection filter. |
| | Settings | Control parameters (including the payment terms baseline date), price tolerance groups, and Excel or CSV upload. |

Keyboard shortcuts: **Ctrl+K** opens the command palette; in My work, **J** and **K** move between items, **A** approves and **/** filters.

![Home](docs/screenshots/00-home.png)

## Screenshots

| My work: bank details mismatch | Three-way match: price and quantity variance |
|---|---|
| ![Work queue](docs/screenshots/01-work-queue.png) | ![Three-way match](docs/screenshots/02-three-way-match.png) |
| **Duplicate held for review** | **Vendor bank change with no callback** |
| ![Duplicate review](docs/screenshots/03-duplicate-review.png) | ![Vendor change](docs/screenshots/04-vendor-change-callback.png) |
| **Payment proposal** | **Payment runs** |
| ![Payment proposal](docs/screenshots/05-payment-proposal.png) | ![Payment runs](docs/screenshots/06-payment-runs.png) |
| **Payment calendar** | **AP report** |
| ![Payment calendar](docs/screenshots/07-payment-calendar.png) | ![AP report](docs/screenshots/08-ap-report.png) |
| **Invoices** | **Suppliers** |
| ![Invoices](docs/screenshots/09-invoices.png) | ![Suppliers](docs/screenshots/10-suppliers.png) |
| **Vendor master changes** | **Agent activity** |
| ![Vendor master changes](docs/screenshots/11-vendor-master-changes.png) | ![Agent activity](docs/screenshots/12-agent-activity.png) |
| **Audit evidence pack** | **Period close** |
| ![Audit evidence pack](docs/screenshots/13-audit-evidence-pack.png) | ![Period close](docs/screenshots/14-period-close.png) |
| **Users and roles** | **Controls** |
| ![Users and roles](docs/screenshots/15-users-and-roles.png) | ![Controls](docs/screenshots/16-controls.png) |
| **Settings and Excel upload** | |
| ![Settings](docs/screenshots/17-settings-excel-upload.png) | ![Urgent payment fraud](docs/screenshots/21-urgent-payment-fraud.png) |
| ![Sanctions screening](docs/screenshots/22-sanctions-screening.png) | ![Bank returns](docs/screenshots/23-bank-status-and-returns.png) |
| ![Hold from the run](docs/screenshots/24-proposal-hold.png) | ![Delegation of authority](docs/screenshots/25-delegation-of-authority.png) |
| ![Non-PO approval](docs/screenshots/26-non-po-approval.png) | ![Invalid IBAN](docs/screenshots/27-invalid-iban.png) |
| ![Supplier query desk](docs/screenshots/28-supplier-query-desk.png) | ![Supplier query draft reply](docs/screenshots/29-supplier-query-draft.png) |
| ![Statement reconciliation](docs/screenshots/30-statement-reconciliation.png) | ![Bank change request stopped](docs/screenshots/31-query-bank-change-fraud.png) |
| ![GR/IR and accruals](docs/screenshots/32-grir-accruals.png) | ![Payment practices](docs/screenshots/33-payment-practices.png) |
| ![Team KPIs](docs/screenshots/34-team-kpis.png) | ![Void and reissue](docs/screenshots/35-void-and-reissue.png) |
| ![Remittance advice](docs/screenshots/36-remittance-advice.png) | ![Payment files and down payments](docs/screenshots/37-payment-files.png) |
| ![Invoice intake](docs/screenshots/38-invoice-intake.png) | ![Capture check](docs/screenshots/39-capture-check.png) |
| ![Intercompany](docs/screenshots/40-intercompany.png) | ![Early payment offers](docs/screenshots/41-early-payment-offers.png) |
| ![Duplicate recovery](docs/screenshots/42-duplicate-recovery.png) | ![Payment file integrity](docs/screenshots/43-payment-file-integrity.png) |
| ![Two-way match, delivery not confirmed](docs/screenshots/44-two-way-match.png) | ![Two-way match, billed above PO quantity](docs/screenshots/45-two-way-po-quantity.png) |
| ![Stock item set to two-way](docs/screenshots/47-stock-set-to-two-way.png) | ![Invoices filtered by match type](docs/screenshots/48-invoices-two-way-filter.png) |
| ![Relevant Contracts Tax and the posting preview](docs/screenshots/49-rct-posting-preview.png) | ![Verification of Payee](docs/screenshots/50-verification-of-payee.png) |
| ![Charge not on the PO](docs/screenshots/51-unplanned-delivery-cost.png) | ![Invoice lifecycle](docs/screenshots/52-invoice-lifecycle.png) |
| ![Purchase orders](docs/screenshots/53-purchase-orders.png) | ![Holiday cover](docs/screenshots/54-holiday-cover.png) |
| ![Debit balances](docs/screenshots/55-debit-balances.png) | ![Realised FX](docs/screenshots/56-realised-fx.png) |
| ![Agent accuracy](docs/screenshots/57-agent-accuracy.png) | ![VIES check on a new supplier](docs/screenshots/58-vies-check.png) |
| ![Payment terms baseline date](docs/screenshots/59-baseline-date-setting.png) | ![VAT return](docs/screenshots/60-vat-return.png) |
| ![Retentions](docs/screenshots/61-retentions.png) | ![Credit requests](docs/screenshots/62-credit-requests.png) |
| ![Root causes](docs/screenshots/63-root-causes.png) | ![Supplier risk](docs/screenshots/64-supplier-risk.png) |
| ![Cut-off and service accruals](docs/screenshots/65-cut-off-and-accruals.png) | ![Tolerance group](docs/screenshots/66-tolerance-group.png) |
| ![Returns and debit notes](docs/screenshots/67-returns-and-debit-notes.png) | ![Credit note matching](docs/screenshots/68-credit-note-matching.png) |

| Mobile home | Mobile work queue | Mobile payment proposal |
|---|---|---|
| <img src="docs/screenshots/18-mobile-home.png" width="260" alt="Mobile home"> | <img src="docs/screenshots/19-mobile-queue.png" width="260" alt="Mobile work queue"> | <img src="docs/screenshots/20-mobile-payment-proposal.png" width="260" alt="Mobile payment proposal"> |

## Architecture

```
 Excel or CSV upload, or ERP extract (vendors, POs, receipts, invoices, credit notes, vendor changes)
        |
        v
 +------------------+
 |  Rules engine    |  24 invoice checks and 8 vendor change checks; automatic payment blocks
 |  engine.py       |
 +------------------+
        |
        | exceptions only
        v
 +------------------+
 |  AI agent        |  Investigates with read-only tools: invoice, PO, receipt, supplier master,
 |  agent.py        |  invoice history, open POs, vendor changes, payment history
 +------------------+
        |
        | root cause, recommendation, owner, draft message
        v
 +------------------+
 |  Policy layer    |  Allowed actions only, never releases on bank, duplicate or injection findings,
 |                  |  two approvers to release or reject above EUR 10,000, closer review below 75% confidence
 +------------------+
        |
        v
 +------------------+
 |  Web application |  Role permissions, segregation of duties, dual approval, payment run
 |  docs/app.js     |  proposal, approval and release, period close and reopen
 +------------------+
        |
        v
   Decisions  --->  payment proposal  --->  released payment file (simulated pain.001)  --->  audit log and evidence pack
```

**Rules first, AI second.** Whether a control fails must be consistent and explainable, so fixed rules decide it. The agent does the slow part: working out why, who should fix it and what to tell the supplier.

**Two agent modes, one output format:**
- **Live:** Claude investigates each exception through the read-only tools, using a tool-use loop.
- **Offline:** a rule-based version calls the same tools and returns the same fields. The public demo uses this mode, so it runs at no cost and without an API key.

The browser engine (`docs/engine.js`) is a copy of the Python engine and offline agent written in JavaScript. An automated test runs both on the same data and confirms that every check, finding, recommendation, draft message, payment proposal and headline figure matches word for word.

## Security and control guardrails

1. **Read-only agent.** The agent has no tool that releases a payment, changes a block, edits the vendor master or sends a message.
2. **Automatic payment block.** Any failed control blocks the invoice from the payment run until a person decides.
3. **Human approval for every exception.** The agent recommends; a person decides. Duplicates are never rejected automatically.
4. **Segregation of duties.** The processor of an invoice cannot approve its decision; the requester of a vendor change cannot approve it; the proposer of a payment run cannot approve it; and treasury releases only runs it did not propose or approve. Try it in the demo by switching user in the top bar.
5. **Dual approval.** Releasing or rejecting an invoice above EUR 10,000, and payment runs above EUR 50,000 (both adjustable in Settings), need two approvers. Keeping an invoice on hold needs one, because no money moves.
6. **Bank change verification.** Verification uses only the phone number on the supplier master, never one from the invoice or an email. Payments to a new account are held for a 14-day cooling-off period.
7. **No release on high-risk findings.** Release is not offered on a bank details mismatch or instruction-like text, even by override.
8. **Prompt-injection screening.** Invoice text that tries to instruct the AI is withheld from the model and shown only to the human reviewer.
9. **Overrides need a reason**, which is written to the audit log. If an override changes a decision that already has a first approval, that approval is cleared.
10. **Complete audit trail.** Every rule result, lookup, recommendation and decision is recorded and cannot be edited.
11. **Period close.** Closing the AP period stops approvals and payment run changes; closing with open exceptions, and every reopening, needs a written reason.
12. **Audit evidence pack.** The full state exports to one Excel workbook, with a SHA-256 fingerprint of the audit log.
13. **Data stays in the browser.** Uploaded files are processed on the device; spreadsheet formulas are neutralised on export. The Claude API key is never exposed to the browser.

## Running locally

```bash
git clone https://github.com/DexterslabAi/ap-invoice-exception-agent.git
cd ap-invoice-exception-agent
pip install -r requirements.txt

# Offline agent (no API key required)
PYTHONPATH=src python -m ap_agent.pipeline

# Live agent using Claude (model set by AP_AGENT_MODEL)
export ANTHROPIC_API_KEY=your-key-here
PYTHONPATH=src python -m ap_agent.pipeline --live

# Run the tests
pytest -q

# Run the web application
cd docs && python -m http.server 8000   # then open http://localhost:8000
```

To use your own data, fill in `docs/ap-data-template.xlsx` (sheets Vendors, PurchaseOrders, Receipts, Invoices, CreditNotes, VendorChanges, BankReturns, PaymentRequests, SupplierQueries, SupplierStatements, Prepayments, GoodsReturns, Delegations, ToleranceGroups and CreditRequests) and upload it on the **Settings** tab, or upload a CSV with the Invoices columns.

## Tests and quality gates

`pytest -q` runs 121 tests:

- **Engine:** every planted scenario is caught exactly once, clean invoices pass every check, invoice totals agree with their lines, the payment proposal never pays a blocked invoice, a rejected duplicate leaves the run, withholding tax is deducted on release, and no date falls on the 13th.
- **Agent:** complete recommendations for every exception, no release on bank, duplicate or injection findings, duplicates routed for human review, dual approval above the limit, the callback number comes from the supplier master, and the tools are read only.
- **Payments:** a hold or supplier block moves invoices out of the run but never releases a blocked one, a returned payment stays blocked until reissued, screening flags only the close match and its threshold is a setting, a genuine urgent request passes, a lookalike-domain request is rejected, and a request for an invoice already in the run is caught.
- **Approvals, currency and bank details:** non-PO invoices pass or fail against the approval limits, foreign currency invoices are converted for the run, a currency mismatch is blocked, and IBAN and BIC checks catch a transposed IBAN.
- **Payment execution and period end:** payment method and house bank by currency and urgency, a voided payment reissued in the run, a down payment cleared against the final invoice, remittance advice content, late payment interest and compensation, KPI ageing, and a balanced GR/IR accrual journal.
- **Capture, intercompany and cash:** a low-confidence OCR capture is blocked, PEPPOL invoices need no capture check, intercompany invoices are netted and never paid in the supplier run, early payment offers apply only to clean invoices and reduce the payment, a duplicate paid twice is found and offset, and a changed payment file no longer matches.
- **Tax, postings and payee checks:** an RCT stage payment is paid net of RCT with the deduction on the remittance, VAT charged on RCT work is returned, every invoice posting balances with reverse charge VAT self-accounted, small charges not on the PO are accepted and larger ones blocked, and Verification of Payee holds a close match and blocks no match.
- **Lifecycle, POs, onboarding, cover, FX and accuracy:** an invoice after a final invoice is blocked as PO closed, a supplier with no activity for 18 months is blocked, a failed VIES check and a missing bank letter are returned to vendor master, an approval on behalf of a holder counts only inside a delegation on file, a debit balance gets a refund draft, realised FX gain or loss posts to the right accounts, capex lines post to assets under construction, and the agent accuracy figures agree with the decision history.
- **Logic audit:** each baseline date setting moves open invoices only, an extract without a baseline date runs from the invoice date, back-dated invoices leave the run under the later baseline, a credit larger than the supplier's payment is carried rather than netted, and payment files are net of credits, down payments and offsets.
- **Period end, VAT, retention and risk:** a December invoice posts to December and a missing monthly service is accrued with a balanced journal, T2 equals input VAT plus reverse charge and VAT findings are held back, retention is held before RCT, credit requests are received, awaiting or due for a chase, the root-cause Pareto reaches 100%, supplier risk ranks fraud targets high, tolerance groups widen commodity and tighten capital items, and a reminder copy keeps the original due date.
- **Excel:** the template round trip gives the same exceptions, and exports neutralise formula injection.
- **Browser and Python match:** the browser engine and the Python engine produce identical findings, agent output, payment proposal (including an edited proposal) and position.
- **Browser end to end:** 33 checks in headless Chromium cover Home, every screen on desktop and phone with no sideways scroll, no text overflowing its box and no menu tab hidden under the search button at eight screen widths from 360 to 1440 px, phone links to items, the work queue, object page sections, segregation of duties, a duplicate reviewed and rejected, a false positive released by override, no release on a bank mismatch, dual approval, the payment run from proposal to release and bank acknowledgement, holding an invoice and blocking a supplier with approvals cleared, an urgent payment through two approvals and treasury release, an impersonation request rejected, screening and returned payments kept out of the run, the audit log and evidence pack, the command palette, list paging with full CSV export, non-PO approval limits, foreign currency and IBAN validation, the supplier query desk, a payment voided and reissued with remittance advices, the statement, GR/IR, payment practices and KPI screens, an OCR capture check and intercompany netting, early payment and duplicate offsets in a run whose changed payment file is blocked at release, delivery confirmed by the requester only, cumulative receipts with a goods return cleared by a debit note, and a balanced posting preview, Verification of Payee evidence and RCT withheld in the run, holiday cover granting and limiting approval rights, and the PO consumption, lifecycle, debit balance, realised FX and agent accuracy screens, and the payment terms baseline date setting moving due dates and the run, and the cut-off, VAT return, retention, credit request, root cause, supplier risk and tolerance group screens.
- **Accessibility:** axe-core scans every screen, the item drawer and a dialog on desktop and phone against WCAG 2.2 level AA. Any violation fails the build.

Every push and pull request runs two GitHub Actions workflows:

| Workflow | Job | Fails when |
|---|---|---|
| Tests | Unit, parity, browser and accessibility tests | Any test fails |
| Quality gates | Lint | ESLint (JavaScript) or Ruff (Python) reports an issue |
| | Accessibility | axe-core finds a WCAG 2.2 AA violation on any screen |
| | Lighthouse | Accessibility is below 100, best practices below 95, SEO below 90 or performance below 60 (median of three runs) |

Run them locally with `npm ci`, then `npx eslint .`, `ruff check src tests`, `node tests/ui/a11y_check.js` and `npx lhci autorun`.

## Test data

The demo uses synthetic data for a fictional Irish food manufacturer, **Harbourline Foods Ltd** (IE01), in EUR. The position is shown on payment day, Thursday 26 November 2026, 10:00. The data set holds 23 supplier records, 308 purchase orders, 324 invoices received since 1 September (143 open), 8 released weekly payment runs, 6 credit and debit notes, 3 credit requests, 2 price tolerance groups, 10 vendor master changes, 2 urgent payment requests, 11 supplier queries, 156 closed exception decisions and a fictional 7-entry watch list, with planted scenarios including:

- an invoice asking for payment to a bank account that is not on the supplier master, and a matching bank change requested by email with no callback
- an exact duplicate of a paid invoice, a duplicate with a reformatted number, and a duplicate billed through a second supplier record with the same VAT number
- price, quantity, and price and quantity variances, plus a 1% uplift that must pass
- no goods receipt, no service entry, no PO, and an invoice quoting another supplier's PO
- a VAT calculation error, Irish VAT charged by an EU reverse charge supplier, and terms that differ from the master
- an expired withholding tax certificate on a US royalty invoice
- a first payment to a recently changed bank account inside the cooling-off period
- invoice text that tries to instruct the AI, and a terms change approved by its own requester
- Relevant Contracts Tax on a construction stage payment, a charge not on the PO, a bank change with a Verification of Payee close match, a PO closed by a final invoice and billed again, a dormant supplier, a new supplier failing VIES, holiday cover, a supplier in debit and realised exchange differences on GBP and USD payments
- an invoice for December received before the cut-off, a monthly service not yet invoiced at the period end, retention on the hopper line stage payments, commodity and capital tolerance groups, and credit notes requested from suppliers (one overdue for a chase)
- a payment returned by the bank (AC04, account closed), a supplier that is a close match to a watch list entry, a genuine urgent payment request and an impersonation request from a lookalike email domain

No client, employer or personal data is used.

## Repository structure

```
src/ap_agent/
  data_gen.py    generates the synthetic data set and planted scenarios
  engine.py      the control checks, payment proposal, posting preview and payables position
  tools.py       the read-only tools available to the agent
  agent.py       the Claude agent, the offline agent and the policy layer
  excel_io.py    Excel template import and export
  pipeline.py    end-to-end processing
tests/           engine, agent, Excel, matching, browser and accessibility tests
.github/         GitHub Actions: tests and quality gates (lint, accessibility, Lighthouse)
package.json     ESLint, axe-core and Lighthouse CI for the quality gates
CHANGELOG.md     release notes
docs/
  index.html     the web application (hosted on GitHub Pages)
  app.js         screens, approvals, payment run, upload and audit log
  engine.js      the same controls and offline agent, running in the browser
  styles.css     styling
  sample-data.js the synthetic data set used by the demo
  vendor/        SheetJS for reading Excel in the browser
  ap-data-template.xlsx   Excel template for your own data
  screenshots/   images used in this README
  demo/          demo video (GIF and MP4)
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Current version: **3.11.0**.

## E-invoicing readiness

Mandatory e-invoicing is coming to Irish payables. Revenue's VAT modernisation timeline ([Revenue](https://www.revenue.ie/en/vat/vida-vat-modernisation/vat-modernisation-timeline.aspx)):

| Phase | From | Who |
|---|---|---|
| 1 | November 2028 | Large corporates: structured e-invoices and real-time reporting for domestic B2B |
| 2 | November 2029 | Businesses trading cross-border in the EU, for domestic B2B |
| 3 | July 2030 | Everyone: EU VAT in the Digital Age (ViDA) e-invoicing and digital reporting for intra-EU B2B |

Every phase requires businesses to receive and process e-invoices from suppliers who must issue them. AP Control Centre already reads PEPPOL BIS Billing 3.0 invoices field by field, with no OCR risk, and shows the touchless rate by channel on the Invoice intake screen. The next steps for a production roll-out are an EN 16931 validation report on each structured invoice, matching on the PEPPOL invoice line rather than on keyed values, and moving paper and PDF suppliers onto PEPPOL before Phase 1.

## Roadmap

- E-invoicing intake through PEPPOL and direct extracts from SAP S/4HANA, Oracle and Dynamics through read-only APIs
- Supplier statement reconciliation
- An MCP server exposing the tools to Claude Desktop

---

Built by Rahul Dilip Kumar ([DexterslabAi](https://github.com/DexterslabAi)). Synthetic data only.
