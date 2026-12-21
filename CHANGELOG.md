# Changelog

## 3.11.0 (21 December 2026)

Remaining items from the second senior AP audit.
- **Period-end cut-off:** invoices for services in a later period are deferred, and monthly recurring services received but not invoiced are accrued to 220100 Accruals with an automatic reversal on 1 December. The posting preview shows the posting period.
- **VAT return:** an input VAT report for the VAT3 return, by rate, with reverse charge on EU purchases and RCT, and a list of items held back because of open VAT findings.
- **Retentions:** construction contracts can hold a retention percentage. The run deducts it, posts it to 220500 Retentions payable and shows it on the remittance. A Retentions screen lists held amounts by contract.
- **Credit note chase:** approving "Request credit note" opens a credit request. Requests not answered within the chase period (14 days, set in Settings) are flagged with a chase draft ready to copy.
- **Root causes:** a Pareto of exceptions by cause and by supplier, with the upstream team that owns each cause, so AP can fix problems at source.
- **Supplier risk rating:** a points-based rating (High, Medium, Low) from screening, bank changes, payee checks, onboarding gaps and open findings, shown on the Suppliers list and its own screen.
- **Tolerance groups:** price tolerances can be set per material category or supplier, for example 3% on commodity ingredients and zero on capital and construction.
- **Fix:** a reminder copy of an invoice now keeps the original invoice's baseline and due date.
- README: screenshot gallery refreshed for all screens.
- Tests: 121 tests and 33 browser end-to-end checks.

## 3.10.0 (21 December 2026)

Logic fixes from a full audit.
- **Payment terms baseline date:** a new setting chooses the date terms run from: the invoice date, the date AP received the invoice, or the later of the two (default). Back-dated invoices no longer shorten the terms, in line with the Late Payment Directive. Open invoices show the baseline date next to their terms; paid invoices keep the due date they were paid against. Master terms on a release and discount dates use the same baseline.
- **Credits never net a supplier below zero:** a credit note larger than the supplier's payment in the run is carried to the next run instead of being netted.
- **Down payments and duplicate offsets:** deducted in turn from what is left after credits, never below zero. A recovery that cannot be fully offset shows the balance as carried.
- **Payment files net of deductions:** the payment file now lists each credit note, down payment and duplicate offset, so its control total equals the approved run total. File totals by method and currency are net too.
- Demo data: two invoices received on their invoice date so the debit note and recurring fee stories stay in the current run.
- Tests: 112 tests and 32 browser end-to-end checks.

## 3.9.0 (21 December 2026)

Good-to-have features from the senior AP review.
- **Invoice lifecycle:** every invoice shows its stage (Received, Parked, Blocked, Approved, Posted, In run, Paid, Rejected) as a column and filter on the Invoices list and as a step tracker on the object page.
- **PO consumption and final invoice:** a Purchase orders screen shows ordered, received and invoiced value per PO. An invoice flagged as final closes the PO; a later invoice is blocked as PO closed for the buyer.
- **Supplier onboarding:** new EU suppliers need a valid VAT number on VIES, and new or changed bank details need a bank letter on supplier headed paper. A supplier with no activity for 18 months (set in Settings) is blocked as dormant until re-verified.
- **Holiday cover:** approvers can delegate approval rights for a date range. Approvals on behalf of a holder count only inside a delegation on file; the delegate cannot approve their own work, and conflicting delegations are blocked.
- **Debit balances:** suppliers in debit are listed with a refund request draft ready to copy.
- **Realised FX:** GBP and USD invoices paid at a different rate from posting show the realised gain or loss and its journal.
- **Capex:** PO lines with asset account assignment post to assets under construction with the asset number.
- **Agent accuracy:** agreement between the agent's recommendation and the final human decision, by exception type and by month, with every override listed.
- README: e-invoicing readiness note (Irish VAT modernisation phases from November 2028).
- Tests: 105 Python tests and 31 browser end-to-end checks.

## 3.8.0 (21 December 2026)

Must-have controls from the senior AP review.
- **Relevant Contracts Tax (RCT):** construction suppliers carry the contract notified to Revenue and the deduction rate (0%, 20% or 35%). Invoices under a relevant contract must not charge VAT; VAT charged is blocked and returned to the supplier. The payment run pays net of RCT, shows the RCT withheld, and the remittance advice states the deduction.
- **Posting preview:** every invoice shows the journal AP will post: GR/IR at PO price with purchase price variance, the expense account for the supplier category, freight inwards for charges not on the PO, input VAT or reverse charge self-accounting, and the creditor. Every journal balances; nothing is posted from the demo.
- **Unplanned delivery costs:** charges not on the PO (freight, surcharges) are accepted up to EUR 50 per invoice (set in Settings) and posted to freight inwards. Above the limit the invoice is blocked for the buyer.
- **Verification of Payee:** every bank change and urgent payment records the payee's bank name check. A close match is held for a callback; no match is rejected. A missing check is treated as no match.
- New synthetic data: hopper line installation under RCT (stage 1 paid, stage 2 in the run), a welding contractor charging VAT on RCT work, a fuel and energy surcharge not on the PO, a delivery charge within the limit, and a bank change with a close match. 31 invoice exceptions.
- Excel template: Vendors columns rct_contract and rct_rate, Invoices column relevant_contract, VendorChanges and PaymentRequests columns vop_result, vop_name and vop_on.
- README: control counts corrected (24 invoice checks, 8 vendor change checks).
- Tests: 95 Python tests and 29 browser end-to-end checks.

## 3.7.0 (18 December 2026)

Fixes and additions from a senior AP review.
- **Cumulative three-way match:** received quantity is now the sum of every goods receipt or service entry on the PO, net of goods returned, and quantity already billed on earlier invoices is deducted. Before, only one receipt per PO was read and earlier invoices were ignored, so a second invoice could pay for the same goods twice. Exact duplicates now also fail the quantity check.
- **Recurring fees:** PO lines can be flagged as a recurring fee (for example monthly), and invoices carry a service period. The same amount billed for a new period on the same recurring line is no longer flagged as a duplicate. The same invoice number still is.
- **Approvals:** two approvers are needed only to release or reject an invoice above EUR 10,000. Keeping an invoice on hold needs one.
- **Release guard:** a two-way invoice above the confirmation limit cannot be released, by recommendation or by override, until the requester's delivery confirmation is recorded.
- **Requester confirmation in the app:** new requester user (Declan Ryan, department head) with a Record delivery confirmation action on the invoice. Only the requester on the PO can confirm, never the processor; the confirmation is logged and the controls re-run.
- **Credit note matching:** credit and debit notes can be matched to an invoice line. A price credit clears the price block and the invoice is paid net of it. The Credit notes screen shows what each note is matched to.
- **Goods returns and debit notes:** new goods returns register and a Returns and debit notes screen. AP raises a debit note for the returned quantity, which clears the quantity block.
- New synthetic data: split deliveries, a second delivery invoiced beyond what remains, a monthly managed print fee, a handrail price variance with a matched credit note, and two goods returns (one with a debit note, one awaiting it). 306 invoices, 29 invoice exceptions.
- Excel template: new GoodsReturns sheet, PurchaseOrders column recurring, Invoices column service_period and CreditNotes columns for type and line matching.
- Tests: 89 Python tests and 28 browser end-to-end checks.

## 3.6.0 (15 December 2026)

Two-way matching for services and non-stock items.
- **Two-way match:** the buyer sets the match type per PO line. Services and non-stock items can be matched two-way (PO and invoice, no goods receipt or service entry); stock items are always matched three-way. Invoices that mix both are matched line by line.
- **Own tolerance rules:** two-way lines use a tighter price tolerance (1% or EUR 100 per line, set in Settings), because no receipt confirms the value. A line cannot be billed above the PO quantity less what earlier invoices have already billed.
- **Requester confirmation:** two-way invoices above EUR 5,000 (set in Settings) need the requester to confirm delivery before payment. A confirmation by the AP processor who keyed the invoice does not count.
- **New exceptions:** two-way price variance, billed above PO quantity, delivery not confirmed, and stock item set to two-way (a PO set-up error, which still needs a goods receipt). Each has its own payment block, owner, supplier-safe wording and agent investigation.
- The object page shows a Two-way match section with the requester confirmation in place of the receipt, and the match type and quantity already invoiced on each line. The Invoices list has a Match filter. GR/IR no longer lists two-way invoices as invoiced without a receipt.
- New synthetic data: a facilities maintenance supplier on a 12-month service PO, a software subscription, non-stock PPE, electrical and laboratory consumables, and a laboratory calibration service.
- Excel template: new PurchaseOrders columns (item_category, match, requested_by) and Invoices columns (confirmed_by, confirmed_on).
- Demo video re-recorded for 3.6.
- Tests: 82 Python tests and 26 browser end-to-end checks.

## 3.5.0 (4 December 2026)

Invoice intake, group companies and cash controls.
- **PEPPOL e-invoice intake with capture confidence:** every invoice records its channel. PEPPOL e-invoices (UBL, PEPPOL BIS Billing 3.0) are read field by field with no keying. PDF and paper invoices carry an OCR confidence per field; a field below the threshold (85%, set in Settings) blocks payment until a person compares it with the image. New Invoice intake screen with the touchless rate by channel, and a capture card on each invoice.
- **Company codes and intercompany:** the ledger now holds three company codes (IE01, NL01, UK01). Invoices from group companies are kept out of the supplier payment run and settled through monthly netting. Each charge must agree with the partner's receivable; a difference is held for group reporting. New Intercompany screen with the net settlement per partner.
- **Dynamic discounting:** approved invoices due after the next run can be offered for early payment at an annual rate (8%, set in Settings), pro rata to the days paid early. Accepted offers join the run and clear approvals already given.
- **Post-payment duplicate recovery:** paid history is re-checked for invoices paid twice (same number once formatting is removed, or the same amount within 7 days). The agent drafts a claim to the supplier, and AP can offset the amount against the supplier's next payment.
- **Payment file integrity:** the payment file is fingerprinted with SHA-256 when the run is approved and rebuilt at release. A changed bank account or amount blocks the release and is logged; a test button on the proposal shows the check working.
- Fix: the approved proposal now carries voided payments for reissue.
- Fix: Excel upload now reads the SupplierQueries, SupplierStatements and Prepayments sheets.
- New controls, evidence pack sheets (invoice capture, intercompany, duplicate recovery) and Excel template columns (company code, channel, capture confidence, intercompany partner).
- Tests: 72 Python tests and 25 browser end-to-end checks.

## 3.4.0 (3 December 2026)

Payment execution and period-end controls.
- **Payment method and bank determination:** each payment is routed by currency and urgency: SEPA credit transfer for euro, SEPA Instant for urgent euro payments up to EUR 100,000, and SWIFT for GBP and USD, each from the matching house bank account with its value date. Payment files are grouped by method and currency on the proposal.
- **Void and reissue:** treasury can void a settled payment with a reason (wrong account, lost, wrong amount). The bank is asked to recall it, and the invoice is reissued in the next run, which clears approvals already given.
- **Down payments:** a down payment against a PO is deducted from the final invoice in the run and marked cleared on release. Open down payments with no final invoice are listed.
- **Remittance advice:** after release, the agent drafts a remittance advice for each supplier (invoices, discounts, credit notes and down payments applied). A person previews and sends it to the address on file.
- **Payment practices:** days to pay, the share paid within 30 and 60 days, invoices paid late, and the statutory interest and fixed compensation under the EU Late Payment Directive.
- **Team KPIs:** touchless rate, exception ageing against a 5 working day service level, escalated items and volume per processor.
- **GR/IR and accruals:** goods and services received but not invoiced are accrued at PO price with a reversing journal (CSV export); invoices with no goods receipt are listed.
- **Statement reconciliation:** a new screen for supplier statements. Negative lines are matched to credit notes, and open invoices on our ledger that are missing from the statement are flagged.
- New controls on the Controls page, and new evidence pack sheets: payment files, down payments, GR/IR accrual, late payments, plus descriptions for every sheet. New Excel template sheet: Prepayments.
- Tests: 66 Python tests and 23 browser end-to-end checks.

## 3.3.0 (3 December 2026)

Supplier query desk, the most common AI use case in AP shared services.
- **Supplier queries:** a new screen under My work for supplier emails, vendor portal messages and statements of account. The agent classifies each query (payment status, remittance advice, statement reconciliation, payment not received, account balance, bank details change), looks up every invoice quoted on the ledger and drafts a reply.
- **Supplier-safe wording:** replies say what the supplier can act on (price differs from the PO, VAT incorrect, send a corrected invoice, paid on a date in a named run) and never disclose fraud, duplicate or screening reviews.
- **Controls:** a person approves every reply, which goes only to the address on file. A sender whose domain is not on the supplier master is stopped until verified by callback. An email asking to change bank details is referred to the fraud team with no reply. Instruction-like text in a message is withheld from the agent.
- **Statement reconciliation:** each statement line is matched to the ledger, showing paid, scheduled and held items, amount differences and invoices we never received.
- Reply target of two working days, with overdue queries shown on the desk. New permission to send supplier replies (AP processor and AP manager), a new sheet in the audit evidence pack, and two new Excel template sheets (SupplierQueries, SupplierStatements).
- Tests: 56 Python tests and 21 browser end-to-end checks.

## 3.2.0 (3 December 2026)

Approvals, currency and bank detail controls from the same AP review.
- **Non-PO approval under a delegation of authority matrix:** invoices without a PO (utilities, legal fees) need approval by someone whose limit covers the amount: budget holder EUR 5,000, department head EUR 25,000, financial controller EUR 100,000, chief financial officer above. An invoice above its approver's limit is blocked and routed to the next level. The processor's own approval does not count. New Admin screen: Delegation of authority.
- **Multi-currency:** suppliers, POs and invoices carry a currency. A UK supplier bills in GBP; amounts show in the document currency with the EUR equivalent, and approval limits, the payment run, open payables and reports use EUR at a reference rate. An invoice whose currency differs from the supplier master or PO is blocked.
- **IBAN and BIC validation:** every supplier holds an IBAN and BIC. New bank details on a vendor master change are checked for IBAN length by country, the ISO 13616 check digits and a BIC that matches the IBAN country. A change with two digits transposed is returned for correction.
- Excel template: new columns for currency, IBAN, BIC, non-PO category, cost centre and approval.
- Tests: 51 Python tests and 20 browser end-to-end checks.

## 3.1.0 (3 December 2026)

Payments controls expected of an SAP or Oracle grade AP tool, from an AP payments review.
- **Payment proposal editing:** hold an invoice or block a supplier for the run with a written reason, and re-include it. Any edit clears approvals already given, and whoever edits the proposal cannot approve it. Holds never release a blocked invoice.
- **Bank acknowledgements and returns:** every run shows its pain.002 acknowledgement and camt.054 settlement. A payment returned by the bank (reason code AC04, account closed) blocks the invoice until it is reissued to a verified account; the agent links it to the pending bank change. Released runs wait for a bank acknowledgement, imported on the Payment runs screen (simulated).
- **Urgent payments:** off-cycle requests are checked for the sender's email domain (including lookalike domains), the account on the supplier master, a posted and payable invoice, and whether the invoice is already in the regular run. Paying needs two approvers other than the requester, then treasury release; rejecting needs one.
- **Sanctions screening:** every supplier is screened against a fictional watch list using name similarity after legal forms are removed. A match at or above the threshold (80%, set in Settings) blocks payment until compliance clears it, and flags a new supplier set up without screening.
- New screens: Urgent payments, Sanctions screening, and Payment runs and bank status with returned payments. New controls on the Controls page, new sheets in the audit evidence pack, and two new Excel template sheets (BankReturns, PaymentRequests).
- Tests: 44 Python tests, including parity for an edited proposal, and 19 browser end-to-end checks.

## 3.0.1 (3 December 2026)

Mobile and tablet audit fixes.
- Payment run steps (Proposed, Approved, Released) on the Home card no longer overflow their boxes on phones; the icon sits above the label.
- Top bar on laptops and tablets (761 to 1366 px): the search box no longer covers the Reports and Admin tabs. Labels collapse in order (search text, then the Run agent label, then the app name), and between 761 and 900 px the tabs move to their own row.
- Object page header and agent recommendation no longer squeeze on tablets (768 to 1380 px): actions wrap below the title and the recommendation stacks.
- On phones, a link to an item in My work (for example from a supplier page) now opens the item instead of showing the list only.
- Supplier and item panels: the close button stays top right, and header figures sit in a tidy two-column grid on phones.
- Overriding a suspected duplicate now offers Release for payment first, as a false positive is the usual reason to override.
- The prompt-injection test on the Controls page shows the phrases it found, not the technical patterns.
- New browser checks: no text overflows its box and the menu tabs never run under the search button, at eight widths from 360 to 1440 px, and phone links open the item. Browser end-to-end checks grow to 15.

## 3.0.0 (3 December 2026)

Rebuilt as **AP Control Centre**, to the same enterprise standard as R2R Control Centre, after an end-to-end review of the Procure to Pay process.

### Layout
- Shell bar with six areas (Home, My work, Payables, Payments, Reports, Admin), each with section tabs, and a context line showing company, period, payment run status, open payables and period lock on every screen.
- **Home** gives the holistic payables position: open and overdue payables, DPO, first-pass match rate, open exceptions, the payment run, cash requirement by payment run, ageing, exceptions by type, savings and the items that need attention.
- Worklist and object page for every exception, with a three-way match view (PO, goods receipt or service entry, invoice and line comparison).

### Terminology and outcomes
- "Bank details changed" on an invoice is now **Bank details mismatch** (the invoice account differs from the supplier master). A genuine, verified change shows separately as **Recent bank change** with a 14-day cooling-off period.
- Duplicates go on payment block and are **held for review**. The outcome is Reject as duplicate, or Release when a person confirms a false positive with a written reason. Nothing is rejected automatically.
- Payment block reasons follow common ERP practice: price block, quantity block, and payment block with the reason.

### New controls
- Cross-supplier duplicates (a second supplier record with the same VAT number), service entry for services, VAT treatment (reverse charge for EU goods and non-EU services), payment terms against the master, withholding tax certificate expiry, and bank change cooling-off.
- Vendor master change checks: maker-checker, verified request channel, callback to the number on file, duplicate supplier record.

### Payments
- Payment proposal with early payment discounts, credit notes netted, withholding tax deducted and every blocked invoice listed with its block reason.
- Proposal, approval and release by three different people; two approvers above EUR 50,000. Release marks the invoices as paid and adds the run to the history (simulated pain.001 file).
- Payment runs history and a payment calendar with Irish public holidays.

### Admin and reports
- AP report with RAG headline figures, a written briefing, ageing by supplier and open items by owner; audit evidence pack in Excel with a SHA-256 fingerprint.
- AP period close, users and roles with segregation of duties rules, integrations (ERP, invoice capture, bank files, vendor portal, identity provider), controls and settings with Excel or CSV upload.

### Data and quality
- Larger synthetic data set: 281 invoices from 1 September, 8 released payment runs, credit notes and vendor master changes. Invoice totals always agree with their lines.
- 34 Python tests, including word-for-word parity between the browser and Python engines, and 13 browser end-to-end checks. axe-core (WCAG 2.2 AA), ESLint, Ruff and Lighthouse run in GitHub Actions.

## 2.x

Payables Control: invoice exception agent with an exceptions queue, three-way match, suppliers, agent run, reports, guardrails, audit log and settings.
