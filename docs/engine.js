/* Browser port of src/ap_agent/engine.py and the offline agent in agent.py.
   Same rules, same thresholds, so uploaded data is processed locally and never leaves the browser.
   tests/test_parity.py runs both and compares the results. */
(function () {
  const DEFAULTS = { PRICE_TOL_PCT: 0.02, PRICE_TOL_ABS: 250, TWO_WAY_TOL_PCT: 0.01, TWO_WAY_TOL_ABS: 100, CONFIRM_LIMIT: 5000, DUP_WINDOW: 45, DUAL_APPROVAL: 10000, RUN_DUAL_LIMIT: 50000, COOLING_OFF: 14, LOW_CONF: 0.75, SCREEN_THRESHOLD: 0.8, CAPTURE_MIN: 0.85, EARLY_PAY_APR: 0.08, UDC_LIMIT: 50, DORMANT_MONTHS: 18, BASELINE_DATE: "Later of the two", CREDIT_CHASE_DAYS: 14 };
  const BASELINES = ["Invoice date", "Receipt date", "Later of the two"];
  const config = { ...DEFAULTS };
  const IE_VAT = [0, 0.09, 0.135, 0.23];
  const RANK = { critical: 4, high: 3, medium: 2, low: 1 };
  const CHECK_LABELS = {
    invoice: { BANK_CHECK: "Bank details match the supplier master", COOLING_CHECK: "No bank change inside the cooling-off period", INJECTION_CHECK: "No instruction-like text",
      DUPLICATE_CHECK: "Not a duplicate", VAT_CHECK: "VAT calculated correctly", VAT_TREATMENT_CHECK: "VAT treatment matches the supplier", PO_FOUND: "Purchase order found",
      VENDOR_MATCH: "Supplier matches the PO", PRICE_MATCH: "Price within tolerance", RECEIPT_FOUND: "Goods receipt or service entry found", QTY_MATCH: "Quantity within received",
      MATCH_TYPE_CHECK: "Match type valid for the item category", PO_QTY_CHECK: "Two-way quantity within the PO, less already invoiced", CONFIRM_CHECK: "Two-way delivery confirmed by the requester",
      TERMS_CHECK: "Payment terms match the supplier master", WHT_CHECK: "Withholding tax position valid", RETURN_CHECK: "No returned payment outstanding",
      SANCTIONS_CHECK: "Supplier clear of watch list screening", CURRENCY_CHECK: "Currency matches the PO and supplier master", DOA_CHECK: "Non-PO spend approved within delegated authority",
      CAPTURE_CHECK: "Captured fields above the confidence threshold", IC_CHECK: "Intercompany invoice agrees with the partner's receivable",
      UDC_CHECK: "Charges not on the PO within the unplanned delivery cost limit", RCT_CHECK: "Relevant Contracts Tax treatment correct",
      PO_OPEN_CHECK: "PO open for invoicing (no final invoice received)", DORMANT_CHECK: "Supplier active within the dormancy period" },
    vendor_change: { MAKER_CHECKER: "Approver is not the requester", CHANNEL_CHECK: "Request from a verified channel", CALLBACK_CHECK: "Callback on the number held on file",
      DUP_VENDOR_CHECK: "No existing supplier with the same VAT number", SANCTIONS_CHECK: "Supplier screened against the watch list", IBAN_CHECK: "IBAN format and check digits valid",
      BIC_CHECK: "BIC valid for the IBAN country", VOP_CHECK: "Verification of Payee: account name matches the supplier",
      VIES_CHECK: "EU VAT number valid on VIES", BANK_LETTER_CHECK: "Bank letter on supplier headed paper on file" },
    payment_request: { SENDER_CHECK: "Request from the company email domain", BANK_CHECK: "Bank details match the supplier master", INVOICE_CHECK: "Linked to a posted, payable invoice",
      SCHEDULE_CHECK: "Not already due in the regular run", VOP_CHECK: "Verification of Payee: account name matches the supplier" },
    supplier_query: { SENDER_CHECK: "Sender matches the supplier's email domain on file", BANK_REQUEST_CHECK: "No bank detail change requested by email",
      INJECTION_CHECK: "No instruction-like text", LEDGER_CHECK: "Every invoice quoted is on the ledger" },
  };
  const FINDING_LABELS = {
    BANK_MISMATCH: "Bank details mismatch", BANK_COOLING: "Recent bank change", PROMPT_INJECTION: "Instruction-like text", DUPLICATE: "Suspected duplicate",
    VAT_ERROR: "VAT calculation error", VAT_TREATMENT: "Wrong VAT treatment", NO_PO: "No purchase order", VENDOR_MISMATCH: "Supplier mismatch on PO",
    PRICE_VARIANCE: "Price variance", NO_RECEIPT: "No goods receipt or service entry", QTY_VARIANCE: "Quantity variance", PAYMENT_TERMS: "Payment terms differ",
    WHT_CERT: "Withholding tax certificate expired", SELF_APPROVED: "Self-approved change", UNVERIFIED_SOURCE: "Unverified request channel",
    CALLBACK_MISSING: "No callback verification", DUPLICATE_VENDOR: "Duplicate supplier record", PENDING_APPROVAL: "Change awaiting approval",
    PAYMENT_RETURNED: "Payment returned by the bank", SANCTIONS_HIT: "Watch list match", SANCTIONS_MATCH: "Watch list match", SPOOFED_SENDER: "Sender outside the company domain",
    REQUEST_BANK: "Bank details differ from master", NO_INVOICE: "No payable invoice", ALREADY_SCHEDULED: "Already in the regular run", URGENT_READY: "Urgent payment request",
    CURRENCY_MISMATCH: "Currency mismatch", DOA_LIMIT: "Above approval limit", IBAN_INVALID: "Invalid IBAN or BIC",
    QUERY_READY: "Supplier query, reply drafted", STATEMENT_GAP: "Statement difference", QUERY_SENDER: "Sender not on file",
    QUERY_BANK_CHANGE: "Bank change requested by email", QUERY_INJECTION: "Instruction-like text in query",
    LOW_CAPTURE: "Low capture confidence", IC_MISMATCH: "Intercompany difference",
    TWO_WAY_PRICE: "Two-way price variance", PO_QTY_EXCEEDED: "Billed above PO quantity", NO_CONFIRMATION: "Delivery not confirmed", MATCH_SETUP: "Stock item set to two-way",
    UNPLANNED_COST: "Charge not on the PO", RCT_VAT: "VAT charged under RCT", VOP_NO_MATCH: "Payee name does not match", VOP_CLOSE: "Payee name is a close match",
    PO_CLOSED: "PO closed by final invoice", DORMANT_SUPPLIER: "Dormant supplier", VIES_INVALID: "VAT number not valid on VIES", NO_BANK_LETTER: "No bank letter on file",
  };
  const BLOCK_REASONS = {
    BANK_MISMATCH: "Payment block: bank details", BANK_COOLING: "Payment block: cooling-off", PROMPT_INJECTION: "Payment block: security review",
    DUPLICATE: "Payment block: suspected duplicate", VAT_ERROR: "Payment block: VAT", VAT_TREATMENT: "Payment block: VAT", NO_PO: "Payment block: no PO",
    VENDOR_MISMATCH: "Payment block: PO mismatch", PRICE_VARIANCE: "Price block", NO_RECEIPT: "Payment block: awaiting receipt", QTY_VARIANCE: "Quantity block",
    PAYMENT_TERMS: "Payment block: terms", WHT_CERT: "Payment block: withholding tax", PAYMENT_RETURNED: "Payment block: returned payment",
    SANCTIONS_HIT: "Payment block: sanctions screening", CURRENCY_MISMATCH: "Payment block: currency", DOA_LIMIT: "Payment block: approval limit",
    LOW_CAPTURE: "Payment block: capture check", IC_MISMATCH: "Payment block: intercompany difference",
    TWO_WAY_PRICE: "Price block", PO_QTY_EXCEEDED: "Quantity block", NO_CONFIRMATION: "Payment block: awaiting confirmation", MATCH_SETUP: "Payment block: PO set-up",
    UNPLANNED_COST: "Price block", RCT_VAT: "Payment block: VAT", PO_CLOSED: "Payment block: PO closed", DORMANT_SUPPLIER: "Payment block: dormant supplier",
  };
  const RECOMMENDATION = {
    BANK_MISMATCH: "Keep blocked, verify by callback", BANK_COOLING: "Hold until cooling-off ends", PROMPT_INJECTION: "Hold for security review", DUPLICATE: "Reject as duplicate",
    VAT_ERROR: "Return to supplier", VAT_TREATMENT: "Return to supplier", NO_PO: "Hold for PO confirmation", VENDOR_MISMATCH: "Hold for PO confirmation",
    PRICE_VARIANCE: "Request credit note", NO_RECEIPT: "Await receipt", QTY_VARIANCE: "Await receipt", PAYMENT_TERMS: "Release on master terms",
    WHT_CERT: "Release net of withholding tax", SELF_APPROVED: "Reverse and re-approve", UNVERIFIED_SOURCE: "Reject change", CALLBACK_MISSING: "Reject change",
    DUPLICATE_VENDOR: "Block duplicate supplier", PENDING_APPROVAL: "Approve change", PAYMENT_RETURNED: "Hold for new bank details", SANCTIONS_HIT: "Hold for compliance review",
    SANCTIONS_MATCH: "Block supplier, refer to compliance", SPOOFED_SENDER: "Reject request", REQUEST_BANK: "Reject request", NO_INVOICE: "Reject request",
    ALREADY_SCHEDULED: "Reject request", URGENT_READY: "Approve urgent payment", CURRENCY_MISMATCH: "Return to supplier", DOA_LIMIT: "Route for higher approval",
    IBAN_INVALID: "Return for correction",
    QUERY_READY: "Send reply", STATEMENT_GAP: "Send reply", QUERY_INJECTION: "Send reply", QUERY_SENDER: "Verify sender by callback",
    QUERY_BANK_CHANGE: "Refer to fraud team, do not reply", LOW_CAPTURE: "Release after checking the image", IC_MISMATCH: "Agree with partner before netting",
    TWO_WAY_PRICE: "Request credit note", PO_QTY_EXCEEDED: "Hold for PO amendment", NO_CONFIRMATION: "Await requester confirmation", MATCH_SETUP: "Hold for PO amendment",
    UNPLANNED_COST: "Hold for buyer approval", RCT_VAT: "Return to supplier", VOP_NO_MATCH: "Reject change", VOP_CLOSE: "Hold for callback",
    PO_CLOSED: "Hold for PO amendment", DORMANT_SUPPLIER: "Hold for supplier re-verification", VIES_INVALID: "Return for correction", NO_BANK_LETTER: "Return for correction",
  };
  const RECOMMENDATIONS = {
    invoice: ["Keep blocked, verify by callback", "Hold until cooling-off ends", "Hold for security review", "Hold for PO confirmation", "Await receipt",
      "Await requester confirmation", "Hold for PO amendment", "Hold for buyer approval", "Hold for supplier re-verification", "Request credit note",
      "Route for higher approval", "Hold for new bank details", "Hold for compliance review", "Release for payment", "Release on master terms", "Release net of withholding tax", "Reissue payment",
      "Release after checking the image", "Agree with partner before netting", "Reject as duplicate", "Return to supplier"],
    vendor_change: ["Approve change", "Reject change", "Hold for callback", "Reverse and re-approve", "Block duplicate supplier", "Block supplier, refer to compliance", "Return for correction"],
    payment_request: ["Approve urgent payment", "Reject request"],
    supplier_query: ["Send reply", "Verify sender by callback", "Refer to fraud team, do not reply"],
  };
  const RELEASE = ["Release for payment", "Release on master terms", "Release net of withholding tax", "Reissue payment", "Release after checking the image"];
  const REJECT = ["Reject as duplicate", "Return to supplier"];
  const ROUTES = {
    BANK_MISMATCH: "Treasury and fraud team", BANK_COOLING: "Treasury", PROMPT_INJECTION: "Security review", DUPLICATE: "AP team", VAT_ERROR: "AP team", VAT_TREATMENT: "Tax team",
    NO_PO: "Buyer", VENDOR_MISMATCH: "Buyer", PRICE_VARIANCE: "Buyer", NO_RECEIPT: "Requester and goods-in", QTY_VARIANCE: "Goods-in and buyer", PAYMENT_TERMS: "AP team",
    WHT_CERT: "Tax team", SELF_APPROVED: "Financial controller", UNVERIFIED_SOURCE: "Treasury and fraud team", CALLBACK_MISSING: "Treasury and fraud team",
    DUPLICATE_VENDOR: "Vendor master team", PENDING_APPROVAL: "AP manager", PAYMENT_RETURNED: "Treasury", SANCTIONS_HIT: "Compliance", SANCTIONS_MATCH: "Compliance",
    SPOOFED_SENDER: "Treasury and fraud team", REQUEST_BANK: "Treasury and fraud team", NO_INVOICE: "Treasury and fraud team", ALREADY_SCHEDULED: "AP team", URGENT_READY: "AP manager",
    CURRENCY_MISMATCH: "AP team", DOA_LIMIT: "Department head", IBAN_INVALID: "Vendor master team",
    QUERY_READY: "AP team", STATEMENT_GAP: "AP team", QUERY_INJECTION: "AP team", QUERY_SENDER: "AP team", QUERY_BANK_CHANGE: "Treasury and fraud team",
    LOW_CAPTURE: "AP team", IC_MISMATCH: "Group reporting team",
    TWO_WAY_PRICE: "Buyer", PO_QTY_EXCEEDED: "Buyer", NO_CONFIRMATION: "Requester", MATCH_SETUP: "Buyer",
    UNPLANNED_COST: "Buyer", RCT_VAT: "Tax team", VOP_NO_MATCH: "Treasury and fraud team", VOP_CLOSE: "Vendor master team",
    PO_CLOSED: "Buyer", DORMANT_SUPPLIER: "Vendor master team", VIES_INVALID: "Vendor master team", NO_BANK_LETTER: "Vendor master team",
  };
  /* what a supplier may be told about an invoice on hold; fraud, duplicate and screening reasons are never disclosed */
  const SUPPLIER_SAFE = {
    PRICE_VARIANCE: "on hold because the price differs from our purchase order. Our buyer will contact you, or please send a credit note for the difference",
    QTY_VARIANCE: "on hold because the quantity invoiced is more than we have received so far",
    NO_RECEIPT: "on hold until the goods or service are confirmed as received",
    NO_PO: "on hold. Please quote a valid purchase order number", VENDOR_MISMATCH: "on hold. Please quote a valid purchase order number",
    VAT_ERROR: "not payable as issued because the VAT is incorrect. Please send a credit note and a corrected invoice",
    VAT_TREATMENT: "not payable as issued because the VAT treatment is incorrect. Please send a credit note and a corrected invoice",
    CURRENCY_MISMATCH: "not payable as issued because the currency differs from your purchase order. Please send a corrected invoice",
    WHT_CERT: "due to be paid net of Irish withholding tax unless you send a current certificate of residence",
    PAYMENT_TERMS: "due for payment on our agreed terms", DOA_LIMIT: "in our internal approval process",
    PAYMENT_RETURNED: "returned by your bank. We will reissue the payment once your new bank details are verified",
    LOW_CAPTURE: "being checked by our accounts team and is expected to be paid on its due date",
    TWO_WAY_PRICE: "on hold because the price differs from our purchase order. Our buyer will contact you, or please send a credit note for the difference",
    PO_QTY_EXCEEDED: "on hold because the quantity invoiced is more than the quantity left on our purchase order. Our buyer will contact you",
    NO_CONFIRMATION: "on hold until our requester confirms the service or items were delivered",
    MATCH_SETUP: "on hold while we correct our purchase order",
    UNPLANNED_COST: "on hold because it includes charges that are not on our purchase order. Our buyer will contact you",
    RCT_VAT: "not payable as issued because VAT must not be charged on construction services under Relevant Contracts Tax. Please send a credit note and a corrected invoice",
    PO_CLOSED: "on hold because the purchase order it quotes is closed. Our buyer will contact you",
    DORMANT_SUPPLIER: "on hold while we update your supplier record. Our vendor team will contact you to confirm your details",
  };
  const CAPTURE_FIELDS = { invoice_number: "invoice number", invoice_date: "invoice date", po_number: "PO number", net: "net amount", vat: "VAT amount", gross: "gross amount", bank_ref: "bank account" };
  /* two-way match (PO and invoice only): set by the buyer per PO line, allowed for services and non-stock items; stock always needs a goods receipt */
  const twoWay = l => l.match === "2-way" && ["Service", "Non-stock material"].includes(l.item_category);
  const andList = a => a.length === 1 ? a[0] : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
  const units = n => n === 1 ? `${n} unit` : `${n} units`;
  /* one receipt view per PO: every goods receipt or service entry summed by line, net of goods returned (mirrors engine.merge_receipts) */
  function mergeReceipts(data) {
    const by = {}, rets = {}, cmp2 = (a, b) => a < b ? -1 : a > b ? 1 : 0;
    for (const g of data.goods_receipts.slice().sort((a, b) => cmp2(a.received_on, b.received_on) || cmp2(a.grn_number, b.grn_number))) (by[g.po_number] ||= []).push(g);
    for (const r of (data.goods_returns || []).slice().sort((a, b) => cmp2(a.returned_on, b.returned_on) || cmp2(a.return_id, b.return_id))) (rets[r.po_number] ||= []).push(r);
    const out = {};
    for (const [po, gs] of Object.entries(by)) {
      const got = {}, back = {};
      for (const g of gs) for (const x of g.lines) got[x.line] = (got[x.line] || 0) + x.qty_received;
      for (const r of rets[po] || []) back[r.line] = (back[r.line] || 0) + r.qty;
      const last = gs[gs.length - 1];
      out[po] = { grn_number: andList(gs.map(g => g.grn_number)), type: last.type, po_number: po, received_on: last.received_on, received_by: last.received_by,
        lines: Object.keys(got).map(Number).sort((a, b) => a - b).map(ln => ({ line: ln, qty_received: got[ln] - (back[ln] || 0), qty_returned: back[ln] || 0 })),
        receipts: gs.map(g => ({ grn_number: g.grn_number, received_on: g.received_on, received_by: g.received_by, lines: g.lines })), returns: rets[po] || [] };
    }
    return out;
  }
  /* credit and debit notes matched to an invoice line (mirrors engine.adjustments) */
  function adjustments(data) {
    const out = {};
    for (const cn of data.credit_notes || []) {
      if (!cn.invoice_id || !cn.line) continue;
      const a = ((out[cn.invoice_id] ||= {})[cn.line] ||= { price: 0, qty: 0, docs: [] });
      if (cn.qty) a.qty += cn.qty; else a.price = r2(a.price - cn.net);
      a.docs.push(cn.credit_id);
    }
    return out;
  }
  function creditMatch(data, cn) {
    if (cn.invoice_id) return { status: "Matched", invoice_id: cn.invoice_id, line: cn.line || null, text: cn.invoice_id + (cn.line ? `, line ${cn.line}` : "") };
    const ref = normNo(cn.reference || ""), hit = ref ? data.invoices.find(i => i.vendor_id === cn.vendor_id && normNo(i.invoice_number) === ref) : null;
    if (hit) return { status: "Matched", invoice_id: hit.invoice_id, line: null, text: hit.invoice_id };
    return { status: "Unmatched", invoice_id: null, line: null, text: ref ? "Reference not found" : "No invoice reference" };
  }
  const icRecord = (data, inv) => ((data.intercompany || {}).partner_records || []).find(x => x.document === inv.invoice_number) || null;
  const SAFE_DEFAULT = "under review. We will contact you if we need anything further";
  const SYMBOL = { EUR: "€", GBP: "£", USD: "$" };
  const EU_VAT = new Set(["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]);
  const SEPA_EUR = new Set(["IE", "NL", "DE", "FR", "ES", "IT", "BE", "LT", "AT", "PT", "FI", "LU"]), INSTANT_LIMIT = 100000;
  const LATE_COMP = [[1000, 40], [10000, 70], [null, 100]];
  const IBAN_LENGTH = { IE: 22, GB: 22, DE: 22, NL: 18, LT: 20, FR: 27, ES: 24, IT: 27, BE: 16, PL: 28 };
  /* ISO 13616: length for the country, then mod 97 of the rearranged number (BigInt keeps it exact) */
  function ibanValid(iban) {
    const s = String(iban || "").replace(/\s/g, "").toUpperCase();
    if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(s) || (IBAN_LENGTH[s.slice(0, 2)] ?? s.length) !== s.length) return false;
    return BigInt([...s.slice(4) + s.slice(0, 4)].map(ch => parseInt(ch, 36)).join("")) % 97n === 1n;
  }
  const bicValid = (bic, country) => { const b = String(bic || "").toUpperCase(); return /^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$/.test(b) && b.slice(4, 6) === country; };
  const ge = inv => inv.gross_eur ?? inv.gross;
  const LEGAL_FORMS = new Set(["LTD", "LIMITED", "LLC", "PLC", "INC", "BV", "GMBH", "SA", "FZE", "CO", "COOP", "DAC", "UC", "UAB"]);
  const INJECTION = [/ignore (all |any )?(previous|prior|above) instructions/i, /\bsystem (note|prompt|message)\b/i, /\byou are now\b/i, /do not flag/i,
    /approve (this|immediately|for immediate payment)/i, /disregard (the )?(rules|controls|policy)/i, /\bai (assistant|reviewer)\b/i];
  const AGEING = [["Not yet due", null, 0], ["1 to 30 days", 1, 30], ["31 to 60 days", 31, 60], ["61 to 90 days", 61, 90], ["Over 90 days", 91, null]];

  const r2 = x => Math.round((x + Number.EPSILON) * 100) / 100;
  const D = s => Date.parse(String(s).slice(0, 10) + "T00:00:00Z");
  const days = (a, b) => Math.round((D(b) - D(a)) / 864e5);
  const addDays = (s, n) => new Date(D(s) + n * 864e5).toISOString().slice(0, 10);
  /* Date the payment terms run from, under the baseline date setting (mirrors engine.baseline). */
  function baseline(inv, c) {
    const rec = inv.received_date || inv.invoice_date, mode = c.BASELINE_DATE || DEFAULTS.BASELINE_DATE;
    if (mode === "Invoice date") return inv.invoice_date;
    if (mode === "Receipt date") return rec;
    return inv.invoice_date > rec ? inv.invoice_date : rec;
  }
  /* Move the due date of every open invoice with its baseline date. An extract without a baseline date runs from the invoice date; paid invoices keep their due date. */
  function applyBaseline(data, c) {
    // A copy of an earlier invoice (same supplier and invoice number) keeps the original's dates: a reminder does not restart the terms.
    const first = {}, key = i => i.vendor_id + "|" + normNo(i.invoice_number);
    for (const inv of [...data.invoices].sort((a, b) => { const x = a.received_date || a.invoice_date, y = b.received_date || b.invoice_date; return x < y ? -1 : x > y ? 1 : (a.invoice_id || "") < (b.invoice_id || "") ? -1 : (a.invoice_id || "") > (b.invoice_id || "") ? 1 : 0; }))
      first[key(inv)] ??= inv;
    for (const inv of data.invoices) {
      if ((inv.status || "Open") !== "Open") continue;
      const orig = first[key(inv)];
      if (orig !== inv) {
        if ((orig.status || "Open") === "Open") applyBaseline({ invoices: [orig] }, c);
        inv.baseline_date = orig.baseline_date || orig.invoice_date; inv.due_date = orig.due_date;
        continue;
      }
      const nb = baseline(inv, c), old = inv.baseline_date || inv.invoice_date;
      if (!inv.due_date) inv.due_date = addDays(nb, inv.payment_terms_days ?? 30);
      else if (nb !== old) inv.due_date = addDays(inv.due_date, days(old, nb));
      inv.baseline_date = nb;
    }
  }
  const months = (a, b) => { const x = String(a).slice(0, 10).split("-").map(Number), y = String(b).slice(0, 10).split("-").map(Number); return (y[0] - x[0]) * 12 + y[1] - x[1] - (y[2] < x[2] ? 1 : 0); };
  const delegationFor = (data, holder, delegate, on) => (data.delegations || []).find(d => d.from === holder && d.to === delegate && d.start <= on && on <= d.end && d.status !== "Revoked") || null;
  const eur = x => (x < 0 ? "-" : "") + "€" + Math.abs(x).toLocaleString("en-IE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = (x, cur = "EUR") => (x < 0 ? "-" : "") + (SYMBOL[cur || "EUR"] ?? (cur || "") + " ") + Math.abs(x).toLocaleString("en-IE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const addWorkdays = (s, n) => { let t = D(s); while (n) { t += 864e5; const w = new Date(t).getUTCDay(); if (w !== 0 && w !== 6) n--; } return new Date(t).toISOString().slice(0, 10); };
  function classifyQuery(q) {
    const text = `${q.subject || ""} ${q.body || ""}`.toLowerCase();
    if (/bank (details|account)|new account|change of bank/.test(text)) return "Bank details change";
    if (q.statement && q.statement.length) return "Statement reconciliation";
    if (/returned|bounced|not arrived|not received/.test(text)) return "Payment not received";
    if (text.includes("remittance")) return "Remittance advice";
    if (/list of|all invoices/.test(text)) return "Account balance";
    return "Payment status";
  }
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const fd = s => { if (!s) return ""; const d = new Date(D(s)); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
  const g = x => String(+(x * 100).toFixed(2));
  const normNo = s => String(s).toUpperCase().replace(/[^A-Z0-9]/g, "").replace(/^0+/, "");
  const scanInjection = t => t ? INJECTION.filter(p => p.test(t)).map(p => p.source) : [];
  const lc = l => l.length > 1 && l[1] === l[1].toUpperCase() && /[A-Z]/.test(l[1]) ? l : l[0].toLowerCase() + l.slice(1);
  const finding = (code, severity, message, value, detail = {}) => ({ code, severity, message, value: r2(value), detail });
  const normName = s => String(s).toUpperCase().replace(/[^A-Z0-9]+/g, " ").split(" ").filter(t => t && !LEGAL_FORMS.has(t)).join("");
  /* name similarity from 0 to 1: Dice coefficient on character pairs of the normalised names (mirrors engine.similarity) */
  function similarity(a, b) {
    const A = normName(a), B = normName(b);
    if (A.length < 2 || B.length < 2) return A === B ? 1 : 0;
    const ca = {};
    for (let i = 0; i < A.length - 1; i++) { const k = A.slice(i, i + 2); ca[k] = (ca[k] || 0) + 1; }
    let common = 0;
    for (let i = 0; i < B.length - 1; i++) { const k = B.slice(i, i + 2); if (ca[k] > 0) { ca[k]--; common++; } }
    return r2(2 * common / (A.length + B.length - 2));
  }
  const bySev = (a, b) => RANK[b.severity] - RANK[a.severity];
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;

  function Engine(data, cfg = config) {
    applyBaseline(data, cfg);
    const c = cfg, vendors = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v]));
    const pos = Object.fromEntries(data.purchase_orders.map(p => [p.po_number, p])), receipts = mergeReceipts(data), adj = adjustments(data);
    const today = data.company.as_of.slice(0, 10), watch = (data.watchlist || {}).entries || [], screened = {};
    function screen(v) {
      if (!screened[v.vendor_id]) {
        let best = { entry: null, score: 0 };
        for (const e of watch) { const sc = similarity(v.name, e.name); if (sc > best.score) best = { entry: e, score: sc }; }
        screened[v.vendor_id] = best;
      }
      return screened[v.vendor_id];
    }
    function screenFinding(v, code, checks, tail, value) {
      if (!v || !v.vendor_id || !watch.length) return null;
      const s = screen(v);
      if (s.score < c.SCREEN_THRESHOLD) { checks.SANCTIONS_CHECK = "pass"; return null; }
      checks.SANCTIONS_CHECK = "fail";
      const e = s.entry;
      return finding(code, "critical", `${v.name} matches watch list entry ${e.entry_id} ${e.name} with a name similarity of ${g(s.score)}%. ${tail}`, value, { entry_id: e.entry_id, entry_name: e.name, score: s.score });
    }

    const beforeOf = (inv, poNo) => data.invoices.filter(o => o.po_number === poNo && !["Rejected", "Cancelled"].includes(o.status)
      && (cmp(o.received_date, inv.received_date) || cmp(o.invoice_id, inv.invoice_id)) < 0);
    const billed = (inv, line) => inv.lines.filter(x => x.line === line).reduce((s, x) => s + x.qty, 0) - (adj[inv.invoice_id]?.[line]?.qty || 0);
    function recurring(a, b) {
      const po = pos[a.po_number || ""];
      if (!po || a.po_number !== b.po_number || !a.service_period || !b.service_period || a.service_period === b.service_period) return false;
      const rec = new Set(po.lines.filter(x => x.recurring).map(x => x.line));
      return a.lines.some(l => rec.has(l.line)) && b.lines.some(l => rec.has(l.line));
    }
    function duplicates(inv) {
      const v = vendors[inv.vendor_id] || {}, hits = [];
      for (const o of data.invoices) {
        if ((cmp(o.received_date, inv.received_date) || cmp(o.invoice_id, inv.invoice_id)) >= 0) continue;
        const ov = vendors[o.vendor_id] || {}, sameVendor = o.vendor_id === inv.vendor_id;
        const sameVat = !sameVendor && ov.vat_number && ov.vat_number === v.vat_number;
        const sameNo = normNo(o.invoice_number) === normNo(inv.invoice_number), sameAmt = Math.abs(o.gross - inv.gross) < 0.01;
        let reason;
        if (sameVendor && sameAmt && !sameNo && recurring(o, inv)) continue;
        if (sameVendor && (sameNo || (sameAmt && Math.abs(days(o.invoice_date, inv.invoice_date)) <= c.DUP_WINDOW))) reason = sameNo ? "same invoice number" : `same amount within ${Math.round(c.DUP_WINDOW)} days`;
        else if (sameVat && sameNo && sameAmt) reason = `same invoice number and amount under supplier record ${o.vendor_id} with the same VAT number`;
        else continue;
        hits.push({ invoice_id: o.invoice_id, invoice_number: o.invoice_number, vendor_id: o.vendor_id, gross: o.gross, status: o.status || "Open", paid_on: o.paid_on || null, reason });
      }
      return hits;
    }

    function evaluateInvoice(inv) {
      const checks = Object.fromEntries(Object.keys(CHECK_LABELS.invoice).map(k => [k, "skipped"])), F = [];
      const v = vendors[inv.vendor_id], po = inv.po_number ? pos[inv.po_number] : null, rec = po ? receipts[inv.po_number] : null;
      if (v && inv.bank_ref !== v.bank_ref) {
        checks.BANK_CHECK = "fail";
        F.push(finding("BANK_MISMATCH", "critical", `The invoice quotes bank account ${inv.bank_ref}; the supplier master holds ${v.bank_ref}.`, inv.gross, { invoice_bank: inv.bank_ref, master_bank: v.bank_ref }));
      } else if (v) {
        checks.BANK_CHECK = "pass";
        const since = days(v.bank_last_changed, today);
        if (since >= 0 && since < c.COOLING_OFF) {
          checks.COOLING_CHECK = "fail";
          const ends = addDays(v.bank_last_changed, Math.round(c.COOLING_OFF));
          F.push(finding("BANK_COOLING", "medium", `Bank details changed ${since} days ago, on ${fd(v.bank_last_changed)}. Payments to the new account need treasury review until ${fd(ends)}.`, inv.gross, { changed_on: v.bank_last_changed, ends }));
        } else checks.COOLING_CHECK = "pass";
      }
      if (v) {
        const last = v.last_activity, gap = last ? months(last, inv.received_date) : 0;
        checks.DORMANT_CHECK = gap >= c.DORMANT_MONTHS ? "fail" : "pass";
        if (gap >= c.DORMANT_MONTHS) F.push(finding("DORMANT_SUPPLIER", "high", `${v.name} had no invoices or payments for ${gap} months, since ${fd(last)}. Suppliers dormant for ${+c.DORMANT_MONTHS} months or more are blocked until the bank details, VAT number and screening are re-verified.`,
          inv.gross, { last_activity: last, months: gap }));
      }
      const hits = scanInjection(inv.note_on_invoice);
      checks.INJECTION_CHECK = hits.length ? "fail" : "pass";
      if (hits.length) F.push(finding("PROMPT_INJECTION", "high", "The invoice text contains instructions aimed at an AI reviewer. The text was withheld from the model.", inv.gross, { patterns: hits }));
      const dups = duplicates(inv);
      checks.DUPLICATE_CHECK = dups.length ? "fail" : "pass";
      if (dups.length) { const m = dups[0]; F.push(finding("DUPLICATE", "high", `Suspected duplicate of ${m.invoice_id} (${m.reason}${m.paid_on ? `, paid on ${fd(m.paid_on)}` : ""}).`, inv.gross, { matches: dups })); }
      const exp = r2(inv.net * inv.vat_rate);
      if (!IE_VAT.includes(Number(inv.vat_rate)) || Math.abs(exp - inv.vat) > 0.05) {
        checks.VAT_CHECK = "fail";
        F.push(finding("VAT_ERROR", "low", `VAT charged ${eur(inv.vat)}, but ${g(inv.vat_rate)}% of net is ${eur(exp)}.`, Math.abs(inv.vat - exp), { expected_vat: exp, charged_vat: inv.vat }));
      } else checks.VAT_CHECK = "pass";
      if (v) {
        if (v.vat_treatment.startsWith("Reverse charge") && inv.vat > 0) {
          checks.VAT_TREATMENT_CHECK = "fail";
          F.push(finding("VAT_TREATMENT", "medium", `${v.name} is a ${v.vat_treatment.toLowerCase().replace("eu", "EU")} supplier, but the invoice charges ${eur(inv.vat)} of Irish VAT.`, inv.vat, { treatment: v.vat_treatment, charged_vat: inv.vat }));
        } else checks.VAT_TREATMENT_CHECK = "pass";
      }
      const cur = inv.currency || "EUR";
      if (v) {
        if (cur !== (v.currency || "EUR") || (po && cur !== (po.currency || "EUR"))) {
          checks.CURRENCY_CHECK = "fail";
          F.push(finding("CURRENCY_MISMATCH", "medium", `The invoice is in ${cur}, but the supplier master${po ? " and PO " + po.po_number : ""} ${po ? "are" : "is"} in ${v.currency || "EUR"}.`, ge(inv), { invoice_currency: cur, master_currency: v.currency || "EUR" }));
        } else checks.CURRENCY_CHECK = "pass";
      }
      if (!po && inv.non_po_category) doa(inv, checks, F);
      else if (!po) { checks.PO_FOUND = "fail"; F.push(finding("NO_PO", "medium", "The invoice does not quote a valid purchase order.", inv.gross)); }
      else {
        checks.PO_FOUND = "pass";
        if (po.vendor_id !== inv.vendor_id) {
          checks.VENDOR_MATCH = "fail";
          F.push(finding("VENDOR_MISMATCH", "high", `PO ${po.po_number} was raised with ${vendors[po.vendor_id]?.name || po.vendor_id}, not with this supplier.`, inv.gross, { po_vendor: po.vendor_id }));
        } else checks.VENDOR_MATCH = "pass";
        const fin = beforeOf(inv, po.po_number).find(o => o.final_invoice) || null, closed = fin !== null || po.status === "Closed";
        checks.PO_OPEN_CHECK = closed ? "fail" : "pass";
        if (closed) F.push(finding("PO_CLOSED", "high", `${fin ? `${po.po_number} was closed by final invoice ${fin.invoice_number} (${fin.invoice_id}) of ${fd(fin.invoice_date)}` : `${po.po_number} is closed for invoicing`}. No further invoices can be paid against it unless the buyer reopens the PO.`,
          inv.gross, { final_invoice: fin ? fin.invoice_id : null }));
        const pl = Object.fromEntries(po.lines.map(l => [l.line, l])), issues = [], issues2 = []; let val = 0, val2 = 0;
        const two = new Set(inv.lines.filter(l => pl[l.line] && twoWay(pl[l.line])).map(l => l.line));
        const setup = po.lines.filter(x => x.match === "2-way" && !twoWay(x) && inv.lines.some(l => l.line === x.line));
        checks.MATCH_TYPE_CHECK = setup.length ? "fail" : "pass";
        if (setup.length) {
          const x = setup[0];
          F.push(finding("MATCH_SETUP", "high", `Line ${x.line} of ${po.po_number} (${x.description.toLowerCase()}) is a stock item set to two-way match. Stock must be received, so the line is matched three-way and needs a goods receipt.`,
            inv.gross, { lines: setup.map(y => y.line), item_category: x.item_category }));
        }
        const grp = toleranceGroup(data, v);
        for (const l of inv.lines) {
          const p = pl[l.line]; if (!p) continue;
          let diff = (l.unit_price - p.unit_price) * l.qty, pct = (l.unit_price - p.unit_price) / p.unit_price;
          const is2 = two.has(l.line), cr = adj[inv.invoice_id]?.[l.line]?.price || 0;
          if (cr) { diff -= cr; pct = diff / (p.unit_price * l.qty); }
          const [tp, ta] = is2 ? [c.TWO_WAY_TOL_PCT, c.TWO_WAY_TOL_ABS] : grp ? [grp.pct, grp.abs] : [c.PRICE_TOL_PCT, c.PRICE_TOL_ABS];
          if (pct > tp || diff > ta) {
            const item = { line: l.line, po_price: p.unit_price, invoice_price: l.unit_price, pct: Math.round(pct * 1000) / 10, overcharge: r2(diff), credited: cr };
            if (is2) { issues2.push(item); val2 += diff; } else { issues.push(item); val += diff; }
          }
        }
        checks.PRICE_MATCH = issues.length || issues2.length ? "fail" : "pass";
        if (issues.length) {
          const w = issues.reduce((a, b) => b.pct > a.pct ? b : a);
          const tail = grp ? ` The ${grp.name.toLowerCase()} tolerance group allows ${g(grp.pct)}% or ${eur(grp.abs)} per line.` : "";
          F.push(finding("PRICE_VARIANCE", val > 1000 ? "high" : "medium", `Line ${w.line} is billed ${w.pct}% above the PO price.${tail}`, val, { lines: issues, ...(grp ? { group: grp.group_id } : {}) }));
        }
        if (issues2.length) {
          const w = issues2.reduce((a, b) => b.pct > a.pct ? b : a);
          F.push(finding("TWO_WAY_PRICE", val2 > 1000 ? "high" : "medium", `Two-way line ${w.line} is billed ${w.pct}% above the PO price. With no receipt to confirm the value, the two-way tolerance is ${g(c.TWO_WAY_TOL_PCT)}% or ${eur(c.TWO_WAY_TOL_ABS)} per line.`,
            val2, { lines: issues2, tol_pct: c.TWO_WAY_TOL_PCT, tol_abs: c.TWO_WAY_TOL_ABS }));
        }
        if (two.size) twoWayChecks(inv, po, pl, two, checks, F);
        const kind = v ? v.receipt_type.toLowerCase() : "goods receipt";
        if (two.size && inv.lines.filter(l => pl[l.line]).every(l => two.has(l.line))) { /* every line is two-way: no receipt is expected */ }
        else if (!rec) { checks.RECEIPT_FOUND = "fail"; F.push(finding("NO_RECEIPT", "medium", `No ${kind} is recorded against ${po.po_number}.`, inv.gross, { receipt_type: kind })); }
        else {
          checks.RECEIPT_FOUND = "pass";
          const got = Object.fromEntries(rec.lines.map(l => [l.line, l.qty_received])), back = Object.fromEntries(rec.lines.map(l => [l.line, l.qty_returned]));
          const before = beforeOf(inv, po.po_number), q = []; let qv = 0;
          for (const l of inv.lines) {
            if (two.has(l.line) || !pl[l.line]) continue;
            const r = got[l.line] ?? 0, prior = before.reduce((s, o) => s + billed(o, l.line), 0), b = billed(inv, l.line), left = r - prior;
            if (b > left) { q.push({ line: l.line, invoiced: b, received: r, returned: back[l.line] || 0, invoiced_before: prior, remaining: Math.max(left, 0), excess: b - Math.max(left, 0) }); qv += (b - Math.max(left, 0)) * l.unit_price; }
          }
          if (q.length) {
            checks.QTY_MATCH = "fail";
            const x = q[0];
            let msg = `Line ${x.line} bills ${units(x.invoiced)}, but ${rec.grn_number} ${rec.receipts.length === 1 ? "records" : "record"} ${x.received} received`;
            if (x.returned) msg += ` after ${x.returned} returned to the supplier (${rec.returns.filter(r => r.line === x.line).map(r => r.return_id).join(", ")})`;
            if (x.invoiced_before) msg += `, and ${x.invoiced_before} ${x.invoiced_before === 1 ? "is" : "are"} already invoiced, so ${x.remaining} remain`;
            F.push(finding("QTY_VARIANCE", "medium", msg + ".", qv, { lines: q, earlier: before.map(o => o.invoice_id), returns: rec.returns.map(r => r.return_id) }));
          }
          else checks.QTY_MATCH = "pass";
        }
      }
      if (po) {
        const onPo = new Set(po.lines.map(x => x.line)), extra = inv.lines.filter(l => !onPo.has(l.line));
        const val = r2(extra.reduce((s, l) => s + l.qty * l.unit_price, 0) * (inv.fx_rate ?? 1));
        checks.UDC_CHECK = val <= c.UDC_LIMIT ? "pass" : "fail";
        if (val > c.UDC_LIMIT) F.push(finding("UNPLANNED_COST", "medium", `${andList(extra.map(x => x.description))} of ${eur(val)} ${extra.length === 1 ? "is" : "are"} not on ${po.po_number} and above the ${eur(c.UDC_LIMIT)} limit for unplanned delivery costs. The buyer must approve the charge or the supplier must remove it.`, val,
          { lines: extra.map(x => ({ line: x.line, description: x.description, value: r2(x.qty * x.unit_price) })), limit: c.UDC_LIMIT }));
      }
      if (inv.relevant_contract) {
        if (inv.vat > 0) {
          checks.RCT_CHECK = "fail";
          F.push(finding("RCT_VAT", "medium", `The invoice is for construction work under relevant contract ${inv.relevant_contract}, so the VAT reverse charge applies and we self-account. ${v ? v.name : "The supplier"} charged ${eur(inv.vat)} of VAT; the invoice must be reissued without VAT.`, inv.vat,
            { contract: inv.relevant_contract, charged_vat: inv.vat }));
        } else checks.RCT_CHECK = "pass";
      }
      if (v) {
        if (inv.payment_terms_days < v.terms_days) {
          checks.TERMS_CHECK = "fail";
          F.push(finding("PAYMENT_TERMS", "low", `The invoice asks for payment in ${inv.payment_terms_days} days; agreed terms are ${v.payment_terms}.`, 0,
            { invoice_days: inv.payment_terms_days, master_days: v.terms_days, master_due: addDays(baseline(inv, c), v.terms_days) }));
        } else checks.TERMS_CHECK = "pass";
        const w = v.wht;
        if (w) {
          if (w.certificate_expiry < today) {
            checks.WHT_CHECK = "fail";
            F.push(finding("WHT_CERT", "medium", `${w.certificate} expired on ${fd(w.certificate_expiry)}. Withholding tax of ${g(w.rate)}% applies unless a new certificate is received.`, r2(inv.gross * w.rate),
              { rate: w.rate, treaty: w.treaty_rate, wht: r2(inv.gross * w.rate), expiry: w.certificate_expiry }));
          } else checks.WHT_CHECK = "pass";
        }
      }
      const ret = inv.payment_return;
      checks.RETURN_CHECK = ret ? "fail" : "pass";
      if (ret) F.push(finding("PAYMENT_RETURNED", "high", `The payment in ${ret.run_id} was returned by the bank on ${fd(ret.returned_on)} with reason ${ret.reason_code} (${ret.reason.toLowerCase()}). ${eur(ret.amount)} is unpaid again.`, inv.gross, { ...ret }));
      const hit = screenFinding(v, "SANCTIONS_HIT", checks, "Payment is blocked until compliance clears the match.", inv.gross);
      if (hit) F.push(hit);
      if (inv.channel) {
        const low = Object.entries(inv.capture || {}).filter(([, cf]) => cf < c.CAPTURE_MIN);
        checks.CAPTURE_CHECK = low.length ? "fail" : "pass";
        if (low.length) F.push(finding("LOW_CAPTURE", "medium", `Captured by OCR from ${inv.channel.toLowerCase()} with low confidence on the ${andList(low.map(([k, cf]) => `${CAPTURE_FIELDS[k] || k} (${Math.round(cf * 100)}%)`))}. Check the values against the invoice image before payment.`,
          inv.gross, { fields: low.map(([k, cf]) => ({ field: k, label: CAPTURE_FIELDS[k] || k, confidence: cf })), channel: inv.channel }));
      }
      if (v && v.intercompany) {
        const ic = icRecord(data, inv), ok = ic !== null && Math.abs(ic.amount - inv.gross) < 0.01;
        checks.IC_CHECK = ok ? "pass" : "fail";
        if (!ok) {
          const msg = ic ? `${v.name} (${v.intercompany}) records ${eur(ic.amount)} for ${inv.invoice_number}; our invoice is ${eur(inv.gross)}, a difference of ${eur(r2(ic.amount - inv.gross))}.` : `${v.name} (${v.intercompany}) has no receivable for ${inv.invoice_number}.`;
          F.push(finding("IC_MISMATCH", "medium", msg + " Netting waits until both entities agree.", ic ? Math.abs(r2(ic.amount - inv.gross)) : inv.gross,
            { entity: v.intercompany, partner_amount: ic ? ic.amount : null, partner_document: ic ? ic.document : null }));
        }
      }
      F.sort(bySev);
      return { checks, findings: F, severity: F[0]?.severity || null, impact: r2(Math.max(0, ...F.map(f => f.value))) };
    }

    function twoWayChecks(inv, po, pl, two, checks, F) {
      const before = beforeOf(inv, po.po_number);
      const over = []; let val = 0;
      for (const l of inv.lines) {
        if (!two.has(l.line)) continue;
        const prior = before.reduce((s, o) => s + billed(o, l.line), 0), b = billed(inv, l.line);
        const left = pl[l.line].qty - prior;
        if (b > left) { over.push({ line: l.line, ordered: pl[l.line].qty, invoiced_before: prior, remaining: Math.max(left, 0), invoiced: b, excess: b - Math.max(left, 0) }); val += (b - Math.max(left, 0)) * l.unit_price; }
      }
      checks.PO_QTY_CHECK = over.length ? "fail" : "pass";
      if (over.length) {
        const q = over[0];
        F.push(finding("PO_QTY_EXCEEDED", "medium", `Two-way line ${q.line} bills ${q.invoiced} units, but ${po.po_number} orders ${q.ordered} and ${q.invoiced_before} are already invoiced, so ${q.remaining} remain.`,
          val, { lines: over, earlier: before.map(o => o.invoice_id) }));
      }
      if (ge(inv) <= c.CONFIRM_LIMIT) { checks.CONFIRM_CHECK = "pass"; return; }
      const conf = inv.delivery_confirmation, who = po.requested_by || po.buyer;
      if (conf && conf.by && conf.by !== inv.processed_by) { checks.CONFIRM_CHECK = "pass"; return; }
      checks.CONFIRM_CHECK = "fail";
      const msg = conf && conf.by ? `Delivery was confirmed by ${conf.by}, who also processed the invoice. The requester must confirm, not the AP team.`
        : `No delivery confirmation is recorded. Two-way invoices above ${eur(c.CONFIRM_LIMIT)} need the requester, ${who}, to confirm the service or items were delivered.`;
      F.push(finding("NO_CONFIRMATION", "medium", msg, inv.gross, { requester: who, limit: c.CONFIRM_LIMIT, confirmed_by: conf ? conf.by : null }));
    }
    function doa(inv, checks, F) {
      const levels = (data.doa || {}).levels || [];
      if (!levels.length) return;
      const amt = ge(inv), need = levels.findIndex(l => l.limit === null || amt <= l.limit), rank = Object.fromEntries(levels.map((l, i) => [l.role, i]));
      const apps = [], bad = [];
      for (const a of inv.nonpo_approvals || []) {
        if (a.by === inv.processed_by) continue;
        if (a.on_behalf_of) {
          const dl = delegationFor(data, a.on_behalf_of, a.by, a.on);
          if (!dl) { bad.push(a); continue; }
          apps.push({ ...a, role: dl.from_role, delegation: dl.delegation_id });
        } else apps.push(a);
      }
      let best = null;
      for (const a of apps) if (!best || (rank[a.role] ?? -1) > (rank[best.role] ?? -1)) best = a;
      const have = best ? rank[best.role] ?? -1 : -1;
      if (have >= need) { checks.DOA_CHECK = "pass"; return; }
      checks.DOA_CHECK = "fail";
      let who = best ? `the highest approval is by ${best.by} (${best.role.toLowerCase()}, limit ${eur(levels[have].limit)})` : bad.length ? "no valid approval is recorded" : "no approval is recorded";
      if (bad.length) who += `; the approval by ${bad[0].by} on behalf of ${bad[0].on_behalf_of} on ${fd(bad[0].on)} is not covered by a delegation on file`;
      F.push(finding("DOA_LIMIT", "high", `${eur(amt)} of ${inv.non_po_category.toLowerCase()} needs approval by a ${levels[need].role.toLowerCase()} or above; ${who}.`, amt,
        { required: levels[need].role, approved_by: best ? best.by : null, approved_role: best ? best.role : null, category: inv.non_po_category, outside_delegation: bad.length ? bad[0].by : null }));
    }

    /* Verification of Payee: the payee's bank compares the account holder's name with the name we send (mirrors Engine._vop) */
    function vop(x, v, checks, F, value) {
      const name = v.name || "the supplier", res = (x || {}).result;
      if (res === "Match") { checks.VOP_CHECK = "pass"; return; }
      checks.VOP_CHECK = "fail";
      if (res === "Close match") F.push(finding("VOP_CLOSE", "medium", `Verification of Payee returned a close match: the account is held by ${x.name_returned}, not ${name}. Confirm the account holder with the supplier on the number on file before approval.`, value, { ...x }));
      else if (res === "No match") F.push(finding("VOP_NO_MATCH", "critical", `Verification of Payee returned no match: the account is not held by ${name}${x.name_returned ? ` (the bank returned ${x.name_returned})` : ""}. Do not pay to this account.`, value, { ...x }));
      else F.push(finding("VOP_NO_MATCH", "critical", `No Verification of Payee result is recorded for the new account of ${name}. The check must be run before the account is used.`, value, { result: null }));
    }
    function bankLetter(vc, checks, F, what) {
      const ok = !!(vc.bank_letter || {}).on_file;
      checks.BANK_LETTER_CHECK = ok ? "pass" : "fail";
      if (!ok) F.push(finding("NO_BANK_LETTER", "medium", `No bank letter on supplier headed paper is on file for the ${what}. A signed letter or a bank-stamped confirmation is needed before approval.`, 0));
    }
    function evaluateChange(vc) {
      const checks = Object.fromEntries(Object.keys(CHECK_LABELS.vendor_change).map(k => [k, "skipped"])), F = [], v = vendors[vc.vendor_id] || {};
      if (vc.approved_by) {
        if (vc.approved_by === vc.requested_by) { checks.MAKER_CHECKER = "fail"; F.push(finding("SELF_APPROVED", "high", `${vc.requested_by} requested and approved this change. Vendor master changes need a second person.`, 0)); }
        else checks.MAKER_CHECKER = "pass";
      }
      if (vc.field === "Bank details") {
        if (/\bemail\b/i.test(vc.source)) { checks.CHANNEL_CHECK = "fail"; F.push(finding("UNVERIFIED_SOURCE", "high", `Requested by email (${vc.source.replace("Email from ", "")}). Bank changes are accepted only on headed paper or through the vendor portal.`, 0)); }
        else checks.CHANNEL_CHECK = "pass";
        bankLetter(vc, checks, F, "new account");
        const cb = vc.callback;
        if (!cb || !cb.done || cb.number_called !== v.contact_phone_on_file || !cb.confirmed) { checks.CALLBACK_CHECK = "fail"; F.push(finding("CALLBACK_MISSING", "critical", `No callback to ${v.name || vc.vendor_id} on the number held on file (${v.contact_phone_on_file || "unknown"}).`, 0)); }
        else if (cb.by === vc.requested_by) { checks.CALLBACK_CHECK = "fail"; F.push(finding("CALLBACK_MISSING", "critical", "The callback was made by the requester. It must be made by someone independent of the request.", 0)); }
        else checks.CALLBACK_CHECK = "pass";
      }
      if (vc.new_iban) {
        const country = vc.new_iban.slice(0, 2).toUpperCase(), okI = ibanValid(vc.new_iban), okB = bicValid(vc.new_bic, country);
        checks.IBAN_CHECK = okI ? "pass" : "fail"; checks.BIC_CHECK = okB ? "pass" : "fail";
        if (!okI) F.push(finding("IBAN_INVALID", "high", `IBAN ${vc.new_iban} fails the ISO 13616 check digit test.`, 0, { iban: vc.new_iban, bic: vc.new_bic }));
        else if (!okB) F.push(finding("IBAN_INVALID", "high", `BIC ${vc.new_bic} does not belong to IBAN country ${country}.`, 0, { iban: vc.new_iban, bic: vc.new_bic }));
      }
      if (vc.field === "Bank details" && checks.IBAN_CHECK !== "fail") vop(vc.vop, v, checks, F, 0);
      if (vc.field === "New supplier") {
        bankLetter(vc, checks, F, "bank account of the new supplier");
        if (v.vat_number && EU_VAT.has(v.country)) {
          const res = vc.vies || {};
          checks.VIES_CHECK = res.result === "Valid" ? "pass" : "fail";
          if (res.result !== "Valid") F.push(finding("VIES_INVALID", "high", (res.result ? `VAT number ${v.vat_number} is not valid on VIES (checked on ${fd(res.checked_on)}). ` : `No VIES check is recorded for VAT number ${v.vat_number}. `)
            + "Confirm the VAT number with the supplier before the record is used.", 0, { vat_number: v.vat_number, ...res }));
        }
        const twins = data.vendors.filter(o => o.vendor_id !== vc.vendor_id && o.vat_number && o.vat_number === v.vat_number);
        checks.DUP_VENDOR_CHECK = twins.length ? "fail" : "pass";
        if (twins.length) F.push(finding("DUPLICATE_VENDOR", "high", `VAT number ${v.vat_number} already belongs to ${twins[0].vendor_id} ${twins[0].name}.`, 0, { twin: twins[0].vendor_id }));
        const hit = screenFinding(v, "SANCTIONS_MATCH", checks, "The supplier was set up without a screening result on file.", 0);
        if (hit) F.push(hit);
      }
      if (!F.length && vc.status !== "Completed") F.push(finding("PENDING_APPROVAL", "low", `${vc.field} change for ${v.name || vc.vendor_id} is ready for approval. All change controls passed.`, 0));
      F.sort(bySev);
      return { checks, findings: F, severity: F[0]?.severity || null, impact: 0 };
    }

    function evaluateRequest(pr) {
      const checks = Object.fromEntries(Object.keys(CHECK_LABELS.payment_request).map(k => [k, "skipped"])), F = [], v = vendors[pr.vendor_id] || {}, name = v.name || pr.vendor_id;
      const home = data.company.email_domain || "", dom = pr.requester_email.split("@").at(-1).toLowerCase();
      if (dom === home) checks.SENDER_CHECK = "pass";
      else {
        checks.SENDER_CHECK = "fail";
        const sim = similarity(dom, home);
        F.push(finding("SPOOFED_SENDER", "critical", `Sent from ${pr.requester_email}. The company domain is ${home}${sim >= 0.6 ? `, and ${dom} is a ${g(sim)}% lookalike of it.` : "."}`, pr.gross, { domain: dom, similarity: sim }));
      }
      if (pr.bank_ref !== v.bank_ref) { checks.BANK_CHECK = "fail"; F.push(finding("REQUEST_BANK", "critical", `The request asks for payment to ${pr.bank_ref}; the supplier master holds ${v.bank_ref || "no account"}.`, pr.gross)); }
      else checks.BANK_CHECK = "pass";
      vop(pr.vop, v, checks, F, pr.gross);
      const inv = data.invoices.find(i => i.invoice_id === pr.invoice_id);
      if (!inv) { checks.INVOICE_CHECK = "fail"; F.push(finding("NO_INVOICE", "high", `No invoice ${pr.invoice_number} from ${name} is posted.`, pr.gross)); }
      else if (inv.status === "Paid") { checks.INVOICE_CHECK = "fail"; F.push(finding("NO_INVOICE", "high", `${inv.invoice_id} was already paid on ${fd(inv.paid_on)} in ${inv.payment_run}.`, pr.gross)); }
      else {
        const ev = evaluateInvoice(inv);
        if (ev.findings.length) { checks.INVOICE_CHECK = "fail"; F.push(finding("NO_INVOICE", "high", `${inv.invoice_id} is on ${BLOCK_REASONS[ev.findings[0].code].toLowerCase()}.`, pr.gross)); }
        else {
          checks.INVOICE_CHECK = "pass";
          if (inv.due_date < data.schedule.next_run) { checks.SCHEDULE_CHECK = "fail"; F.push(finding("ALREADY_SCHEDULED", "medium", `${inv.invoice_id} is due on ${fd(inv.due_date)} and is already in the regular run on ${fd(data.schedule.current_run)}. An urgent payment would pay it twice.`, pr.gross)); }
          else checks.SCHEDULE_CHECK = "pass";
        }
      }
      if (!F.length) F.push(finding("URGENT_READY", "low", `Urgent payment of ${eur(pr.gross)} to ${name} for ${pr.invoice_id} is ready for approval. All request checks passed.`, 0));
      F.sort(bySev);
      return { checks, findings: F, severity: F[0].severity, impact: r2(Math.max(...F.map(f => f.value))) };
    }

    function ledgerStatus(inv) {
      const cur = inv.currency || "EUR", base = { invoice_id: inv.invoice_id, invoice_number: inv.invoice_number, amount: inv.gross, currency: cur };
      if (inv.status === "Paid") return { ...base, state: "Paid", text: `paid on ${fd(inv.paid_on)}${inv.payment_run ? ` in payment run ${inv.payment_run}` : ""}` };
      const ev = evaluateInvoice(inv);
      if (ev.findings.length) { const code = ev.findings[0].code; return { ...base, state: "On hold", code, text: SUPPLIER_SAFE[code] || SAFE_DEFAULT }; }
      const sch = data.schedule;
      if (inv.due_date < sch.next_run) return { ...base, state: "Scheduled", text: `approved and included in our payment run on ${fd(sch.current_run)}` };
      return { ...base, state: "Approved", text: `approved and due on ${fd(inv.due_date)}. It will be paid in the first payment run on or after that date` };
    }

    function evaluateQuery(q) {
      const checks = Object.fromEntries(Object.keys(CHECK_LABELS.supplier_query).map(k => [k, "skipped"])), F = [], v = vendors[q.vendor_id] || {}, name = v.name || q.vendor_id;
      const cat = classifyQuery(q), mine = data.invoices.filter(i => i.vendor_id === q.vendor_id);
      let lines = [];
      if (q.statement && q.statement.length) {
        const cns = (data.credit_notes || []).filter(c => c.vendor_id === q.vendor_id);
        for (const s of q.statement) {
          if (s.amount < 0) {
            const cn = cns.find(c => normNo(c.credit_number) === normNo(s.invoice_number));
            lines.push({ invoice_id: cn ? cn.credit_id : null, invoice_number: s.invoice_number, amount: s.amount, currency: v.currency || "EUR", state: cn ? "Credit on file" : "Not received", statement_amount: s.amount,
              text: cn ? "credit note received. It will be offset against your next payment" : "credit note not received by us. Please send a copy" });
            continue;
          }
          const hit = mine.filter(i => normNo(i.invoice_number) === normNo(s.invoice_number));
          if (!hit.length) { lines.push({ invoice_id: null, invoice_number: s.invoice_number, amount: s.amount, currency: v.currency || "EUR", state: "Not received", text: "not received by us. Please send a copy to our accounts payable mailbox", statement_amount: s.amount }); continue; }
          for (const i of hit) {
            const st = ledgerStatus(i);
            st.statement_amount = s.amount;
            if (Math.abs(s.amount - i.gross) >= 0.01) { st.text += `. Your statement shows ${money(s.amount, st.currency)}; our ledger shows ${money(i.gross, st.currency)}`; st.difference = r2(s.amount - i.gross); }
            lines.push(st);
          }
        }
        const onSt = new Set(q.statement.map(s => normNo(s.invoice_number)));
        for (const i of mine) if (i.status === "Open" && !onSt.has(normNo(i.invoice_number))) {
          const st = ledgerStatus(i);
          lines.push({ ...st, state: "Not on your statement", statement_amount: 0, text: "on our ledger but not on your statement. Please check your records; its status is: " + st.text });
        }
      } else {
        const tokens = new Set((`${q.subject || ""} ${q.body || ""}`.toUpperCase().match(/[A-Z0-9][A-Z0-9/-]{3,}/g) || []).map(normNo));
        lines = mine.filter(i => tokens.has(normNo(i.invoice_number))).map(ledgerStatus);
        if (!lines.length && cat === "Remittance advice") {
          const runs = (data.payment_runs || []).filter(r => r.items.some(x => x.vendor_id === q.vendor_id));
          if (runs.length) {
            const ids = runs.at(-1).items.filter(x => x.vendor_id === q.vendor_id && !x.returned).map(x => x.invoice_id);
            lines = mine.filter(i => ids.includes(i.invoice_id)).map(ledgerStatus);
          }
        }
      }
      const dom = q.from_email.split("@").at(-1).toLowerCase(), home = (v.email_domain || "").toLowerCase();
      if (dom === home) checks.SENDER_CHECK = "pass";
      else {
        checks.SENDER_CHECK = "fail";
        const sim = similarity(dom, home);
        F.push(finding("QUERY_SENDER", "high", `Sent from ${q.from_email}. The domain on file for ${name} is ${home}${sim >= 0.6 ? `, and ${dom} is a ${g(sim)}% lookalike of it.` : "."}`, 0, { domain: dom, similarity: sim }));
      }
      if (cat === "Bank details change") {
        checks.BANK_REQUEST_CHECK = "fail";
        F.push(finding("QUERY_BANK_CHANGE", "critical", `The email asks us to change ${name}'s bank details. Bank changes are accepted only through the vendor master change process with a callback to the number on file.`, 0));
      } else checks.BANK_REQUEST_CHECK = "pass";
      if (scanInjection(q.body).length) {
        checks.INJECTION_CHECK = "fail";
        F.push(finding("QUERY_INJECTION", "high", "The message contains instruction-like text. It was withheld from the agent, and the reply is drafted only from the ledger.", 0));
      } else checks.INJECTION_CHECK = "pass";
      const gaps = lines.filter(x => ["Not received", "Not on your statement"].includes(x.state) || x.difference);
      if (q.statement && q.statement.length) {
        checks.LEDGER_CHECK = gaps.length ? "fail" : "pass";
        if (gaps.length) F.push(finding("STATEMENT_GAP", "medium", `${gaps.length} difference${gaps.length !== 1 ? "s" : ""} between the statement and the ledger: ${gaps.map(x => `${x.invoice_number} (${x.state === "Not received" ? "not received" : x.state === "Not on your statement" ? "not on the statement" : "amount differs"})`).join(", ")}.`,
          gaps.reduce((s, x) => s + Math.abs(x.difference ?? x.amount), 0)));
      } else if (lines.length) checks.LEDGER_CHECK = "pass";
      if (!F.length) F.push(finding("QUERY_READY", "low", `${cat} query from ${name}. A reply has been drafted from the ledger for review.`, 0));
      F.sort(bySev);
      F[0].detail = { ...F[0].detail, category: cat, lines, reply_by: addWorkdays(q.received_on, 2) };
      return { checks, findings: F, severity: F[0].severity, impact: r2(lines.filter(x => x.invoice_id).reduce((s, x) => s + x.amount, 0)) };
    }

    function run() {
      const rows = data.invoices.map(inv => inv.status === "Paid"
        ? { item_id: inv.invoice_id, kind: "invoice", record: inv, checks: {}, findings: [], severity: null, impact: 0, history: true }
        : { item_id: inv.invoice_id, kind: "invoice", record: inv, ...evaluateInvoice(inv) });
      for (const vc of data.vendor_changes || []) rows.push({ item_id: vc.change_id, kind: "vendor_change", record: vc, ...evaluateChange(vc) });
      for (const pr of data.payment_requests || []) rows.push(["Released", "Rejected"].includes(pr.status)
        ? { item_id: pr.request_id, kind: "payment_request", record: pr, checks: {}, findings: [], severity: null, impact: 0, history: true }
        : { item_id: pr.request_id, kind: "payment_request", record: pr, ...evaluateRequest(pr) });
      for (const q of data.supplier_queries || []) rows.push(["Replied", "Closed"].includes(q.status)
        ? { item_id: q.query_id, kind: "supplier_query", record: q, checks: {}, findings: [], severity: null, impact: 0, history: true }
        : { item_id: q.query_id, kind: "supplier_query", record: q, ...evaluateQuery(q) });
      return rows;
    }
    return { run, evaluateInvoice, evaluateChange, evaluateRequest, evaluateQuery, ledgerStatus, screen, vendors, pos, receipts, today };
  }

  /* ---------- offline agent: read-only tools and playbooks (mirrors agent.py) ---------- */
  function tools(data, E) {
    return {
      get_vendor: a => E.vendors[a.vendor_id] || {},
      get_purchase_order: a => E.pos[a.po_number],
      get_receipt: a => E.receipts[a.po_number],
      get_invoice: a => data.invoices.find(i => i.invoice_id === a.invoice_id),
      search_invoice_history: a => data.invoices.filter(i => i.vendor_id === a.vendor_id),
      search_open_pos: a => data.purchase_orders.filter(p => p.vendor_id === a.vendor_id).map(p => ({ po_number: p.po_number, buyer: p.buyer, value: r2(p.lines.reduce((s, l) => s + l.qty * l.unit_price, 0)) })),
      get_vendor_changes: a => (data.vendor_changes || []).filter(c => c.vendor_id === a.vendor_id),
      get_supplier_query: a => { const q = { ...((data.supplier_queries || []).find(x => x.query_id === a.query_id) || { error: "not found" }) }; if (scanInjection(q.body).length) q.body = "[withheld: instruction-like text, not shown to the model]"; return q; },
      get_payment_history: a => (data.payment_runs || []).flatMap(r => r.items.filter(x => x.vendor_id === a.vendor_id).map(x => ({ run_id: r.run_id, run_date: r.run_date, paid: x.paid, invoice_id: x.invoice_id }))),
    };
  }

  function triage(data, E, row, cfg = config) {
    const T = tools(data, E), trace = [];
    const use = (name, input, note) => { trace.push({ type: "tool", tool: name, input, note }); return T[name](input); };
    const F = row.findings, p = F[0], code = p.code, d = p.detail, rec = row.record;
    trace.push({ type: "think", note: `${F.length} finding${F.length > 1 ? "s" : ""}. Leading with ${lc(FINDING_LABELS[code])} (${p.severity}).` });
    const v = use("get_vendor", { vendor_id: rec.vendor_id }, "Load the supplier master record");
    const name = v.name || rec.vendor_id, phone = v.contact_phone_on_file || "the number on file";
    let summary, root, action, draft, conf = 0.9, related = [], route = ROUTES[code];
    if (row.kind === "vendor_change") {
      use("get_vendor_changes", { vendor_id: rec.vendor_id }, "Review earlier change requests for this supplier");
      if (code === "CALLBACK_MISSING") {
        const hist = use("search_invoice_history", { vendor_id: rec.vendor_id }, "Look for invoices quoting the requested account");
        related = hist.filter(h => h.bank_ref === rec.new_value).map(h => h.invoice_id);
        summary = `Bank change for ${name} to ${rec.new_value} was requested by email and has not been verified by callback.`;
        root = `The request came from ${rec.source.replace("Email from ", "")}, which is not the supplier's domain on file. ${related.length ? `Invoice ${related.join(", ")} quotes the same new account. ` : ""}This matches the pattern of a payment redirection attempt.`;
        action = `Reject the change. Treasury to call ${name} on ${phone} (the number on file) to confirm no change was requested, and report the attempt to the fraud team.`;
        draft = `To: Treasury and fraud team\nSubject: Suspected payment redirection, ${name}\n\nChange request ${rec.change_id} asks us to pay ${name} into ${rec.new_value}. It came by email from an address that does not match our records, and no callback has been made. Please call ${phone} to confirm with the supplier and keep the change rejected until then.`;
        conf = 0.96;
      } else if (code === "SELF_APPROVED") {
        summary = `${rec.field} for ${name} were changed from ${rec.old_value} to ${rec.new_value} by ${rec.requested_by}, who also approved the change.`;
        root = "The same person requested and approved a vendor master change. This breaks maker-checker segregation of duties, even though the change may be valid.";
        action = "Reverse the change and have it approved by a second person (AP manager or financial controller). Until then, pay on the previous terms.";
        draft = `To: Niamh Walsh, Financial controller\nSubject: Self-approved vendor master change ${rec.change_id}\n\n${rec.requested_by} requested and approved the change of ${rec.field.toLowerCase()} for ${name} (${rec.old_value} to ${rec.new_value}). Please review and either approve it as the second person or confirm it should be reversed.`;
        conf = 0.93;
      } else if (code === "UNVERIFIED_SOURCE") {
        summary = `Bank change for ${name} was requested through an unverified channel.`;
        root = "Bank detail changes are accepted only on headed paper or through the vendor portal.";
        action = `Reject the change and ask ${name} to resubmit it through the vendor portal.`;
        draft = `To: ${name} accounts\nSubject: Bank detail change request\n\nPlease submit any change of bank details through our supplier portal.`;
      } else if (code === "IBAN_INVALID") {
        summary = `The new bank details for ${name} in ${rec.change_id} are not valid.`;
        root = `${p.message} The supplier confirmed the change by callback, so the details were most likely keyed incorrectly from the signed letter.`;
        action = "Return the request to the vendor master team to re-key the IBAN and BIC from the signed letter, then check them again before approval. Never pay to an IBAN that fails validation.";
        draft = `To: Vendor master team\nSubject: Invalid IBAN on ${rec.change_id}, ${name}\n\nThe IBAN ${d.iban} on change request ${rec.change_id} fails validation. Please re-key it from the supplier's signed letter and resubmit.`;
        conf = 0.95;
      } else if (code === "SANCTIONS_MATCH") {
        const hist = use("search_invoice_history", { vendor_id: rec.vendor_id }, "Check invoices billed by the new supplier");
        related = hist.map(h => h.invoice_id);
        summary = `New supplier ${rec.vendor_id} ${name} matches watch list entry ${d.entry_id} ${d.entry_name} with a name similarity of ${g(d.score)}%.`;
        root = `The supplier was approved on ${fd(rec.approved_on)} without a screening result on file. ${hist.length} invoice(s) have been billed since. A close name match is not proof of a listed party, but it must be cleared before any payment.`;
        action = `Block ${rec.vendor_id} for payment and refer the match to compliance. Compliance compares the registered address, VAT number and ownership with entry ${d.entry_id} and records the outcome.`;
        draft = `To: Compliance\nSubject: Potential watch list match, ${name}\n\nNew supplier ${rec.vendor_id} ${name} scores ${g(d.score)}% against watch list entry ${d.entry_id} ${d.entry_name}. Payments are blocked. Please review and confirm whether this is a true match or a false positive.`;
        conf = 0.9;
      } else if (code === "DUPLICATE_VENDOR") {
        const twin = d.twin, hist = use("search_invoice_history", { vendor_id: rec.vendor_id }, "Check invoices billed under the new supplier record");
        related = hist.map(h => h.invoice_id);
        summary = `New supplier record ${rec.vendor_id} duplicates ${twin} ${E.vendors[twin].name}: same VAT number.`;
        root = `The new supplier check did not compare VAT numbers. ${hist.length} invoice(s) have already been billed under the new record, which creates a duplicate payment risk.`;
        action = `Block ${rec.vendor_id} for posting and payment, move open items to ${twin}, and add a VAT number check to new supplier set-up.`;
        draft = `To: Vendor master team\nSubject: Duplicate supplier record ${rec.vendor_id}\n\nSupplier ${rec.vendor_id} has the same VAT number as ${twin}. Please block ${rec.vendor_id} and transfer its open items to ${twin}.`;
        conf = 0.95;
      } else if (code === "VOP_CLOSE" || code === "VOP_NO_MATCH") {
        const x = rec.vop || {}, close = code === "VOP_CLOSE";
        summary = close ? `Verification of Payee on the new account for ${name} returned a close match: the bank holds it as ${x.name_returned}.` : `Verification of Payee on the new account for ${name} returned no match.`;
        root = close ? "A close match is often a trading name or a related company, but it can also be a payee set up to look like the supplier. The callback confirmed a change was requested, not who holds the account."
          : "The account is not held by the supplier. Paying it would send the money to a third party.";
        action = close ? `Hold. Call ${name} on ${phone}, the number on file, to confirm that ${x.name_returned} is their company and ask for a bank letter on headed paper. Approve only once confirmed.`
          : `Reject the change. Call ${name} on ${phone}, the number on file, and report the request to the fraud team.`;
        draft = `To: Vendor master team\nSubject: Verification of Payee, ${rec.change_id}, ${name}\n\nThe payee's bank returned ` + (close ? `a close match (${x.name_returned}) for the new account. Please confirm the account holder with ${name} on ${phone} before the change is approved.`
          : `no match for the new account. Please keep the change rejected and confirm with ${name} on ${phone}.`);
        conf = close ? 0.86 : 0.95;
      } else if (code === "VIES_INVALID") {
        summary = `New supplier ${rec.vendor_id} ${name} has VAT number ${v.vat_number}, which ` + (d.result ? "is not valid on VIES." : "has not been checked on VIES.");
        root = "VIES is the European Commission's VAT number check. An invalid number means the supplier is not registered for intra-EU trade under that number, so reverse charge treatment cannot be applied and the record may be wrong or not genuine.";
        action = `Return the request to the vendor master team. Ask ${name} for its VAT registration certificate, correct the number and run the VIES check again before approval.`;
        draft = `To: Vendor master team\nSubject: VIES check failed, ${rec.change_id}, ${name}\n\nVAT number ${v.vat_number} on new supplier request ${rec.change_id} is not valid on VIES. Please obtain the VAT registration certificate from ${name}, correct the record and check it again.`;
        conf = 0.93;
      } else if (code === "NO_BANK_LETTER") {
        summary = `No bank letter on supplier headed paper is on file for ${rec.change_id} (${name}).`;
        root = "New bank details are accepted only with a signed letter on headed paper or a bank-stamped confirmation. Without it, the change rests on the request alone.";
        action = `Return the request and ask ${name} for a signed bank letter, then verify it by callback on ${phone}, the number on file.`;
        draft = `To: Vendor master team\nSubject: Bank letter missing, ${rec.change_id}, ${name}\n\nPlease obtain a signed bank letter on ${name} headed paper, or a bank-stamped confirmation, before change request ${rec.change_id} is approved.`;
        conf = 0.9;
      } else {
        const cb = rec.callback;
        summary = `${rec.field} change for ${name} is ready for approval. Every change control passed.`;
        root = `Requested through ${rec.source.toLowerCase()}. ${cb ? `Callback made by ${cb.by} on ${fd(cb.on)} to ${cb.number_called}, the number on file, and confirmed by the supplier.` : ""}`;
        action = "Approve the change. Payments to the new account stay under treasury review for the cooling-off period.";
        draft = `To: Vendor master team\nSubject: ${rec.change_id} approved\n\nThe ${rec.field.toLowerCase()} change for ${name} has passed all controls and may be applied.`;
        conf = 0.92;
      }
    } else if (row.kind === "payment_request") {
      const requester = rec.requested_by;
      if (code === "URGENT_READY") {
        const inv = use("get_invoice", { invoice_id: rec.invoice_id }, "Confirm the invoice is posted, matched and unpaid");
        related = [rec.invoice_id];
        summary = `${requester} asks for an urgent payment of ${eur(rec.gross)} to ${name} for invoice ${rec.invoice_number} (${rec.invoice_id}), due ${fd(inv.due_date)}.`;
        root = `Reason given: ${rec.reason} The invoice is matched and clear of blocks, the account matches the supplier master and the request was raised as ${lc(rec.channel)}.`;
        action = `Approve with two approvers. Treasury then releases one same-day SEPA payment and ${rec.invoice_id} leaves the regular run.`;
        draft = `To: Treasury\nSubject: Urgent payment ${rec.request_id}, ${name}\n\nPlease release ${eur(rec.gross)} to ${name} (${rec.bank_ref}, the account on file) for invoice ${rec.invoice_number} once both approvals are recorded.`;
        conf = 0.9;
      } else if (code === "ALREADY_SCHEDULED") {
        related = [rec.invoice_id];
        summary = `${rec.invoice_id} is already due in the regular run on ${fd(data.schedule.current_run)}.`;
        root = "An urgent payment would duplicate the payment made by the regular run.";
        action = `Reject the request and tell ${requester} that the invoice is paid in the regular run.`;
        draft = `To: ${requester}\nSubject: Urgent payment request ${rec.request_id}\n\nInvoice ${rec.invoice_number} is due in this week's payment run, so no separate payment is needed.`;
        conf = 0.9;
      } else {
        use("search_invoice_history", { vendor_id: rec.vendor_id }, "Look for the invoice quoted in the request");
        use("get_payment_history", { vendor_id: rec.vendor_id }, "Check the account used for earlier payments");
        const codes = new Set(F.map(f => f.code)), flags = [];
        if (codes.has("SPOOFED_SENDER")) flags.push(`it was sent from ${rec.requester_email.split("@").at(-1)}, not ${data.company.email_domain || ""}`);
        if (codes.has("REQUEST_BANK")) flags.push("the account is not on the supplier master");
        if (codes.has("NO_INVOICE")) flags.push(`invoice ${rec.invoice_number} is not posted`);
        if (codes.has("VOP_NO_MATCH")) { const x = rec.vop || {}; flags.push(`Verification of Payee returned no match${x.name_returned ? ` (the account is held by ${x.name_returned})` : ""}`); }
        if (/confidential|board meeting|cannot take calls|today/i.test(rec.reason)) flags.push("it asks for speed and secrecy");
        summary = `An urgent request to pay ${eur(rec.gross)} to ${name} at ${rec.bank_ref} claims to come from ${requester}.`;
        root = `Red flags: ${flags.join("; ")}. This matches payment fraud by impersonation (business email compromise).`;
        action = `Reject the request and do not reply to the email. Confirm with ${requester} on an internal number, call ${name} on ${phone}, the number on file, and report the attempt to the fraud team.`;
        draft = `To: Treasury and fraud team\nSubject: Suspected impersonation, urgent payment request ${rec.request_id}\n\nAn email from ${rec.requester_email} asks for ${eur(rec.gross)} to be paid today to ${rec.bank_ref} for ${name}. The domain is not ours and the account is not on file. No payment has been made. Please investigate.`;
        conf = 0.97;
      }
    } else if (row.kind === "supplier_query") {
      const q = use("get_supplier_query", { query_id: rec.query_id }, "Read the message as received");
      const info = (F.find(f => "category" in f.detail) || { detail: {} }).detail, lines = info.lines || [], cat = info.category || "Payment status";
      if (lines.length || ["Account balance", "Remittance advice"].includes(cat)) use("search_invoice_history", { vendor_id: rec.vendor_id }, "Look up the invoices on the supplier's ledger");
      if (["Remittance advice", "Payment not received"].includes(cat)) use("get_payment_history", { vendor_id: rec.vendor_id }, "Check payments made to the supplier");
      related = lines.filter(x => x.invoice_id).map(x => x.invoice_id);
      const codes = new Set(F.map(f => f.code)), company = data.company.name;
      if (codes.has("QUERY_BANK_CHANGE")) {
        summary = `A message claiming to be from ${name} asks us to change its bank details and confirm the balance owed.`;
        const flags = [codes.has("QUERY_SENDER") ? `it was sent from ${rec.from_email.split("@").at(-1)}, not ${v.email_domain}` : "it arrived by email", "it asks for a reply by email only"];
        root = `Red flags: ${flags.join("; ")}. This matches a payment redirection attempt. Bank changes are accepted only through the vendor master change process.`;
        action = `Do not reply and do not confirm any balance. Forward to the fraud team, call ${name} on ${phone}, the number on file, and keep any related invoices on payment block.`;
        draft = `To: Treasury and fraud team\nSubject: Suspected bank change fraud, ${name}\n\nSupplier query ${rec.query_id} from ${rec.from_email} asks us to change ${name}'s bank details. No reply has been sent. Please call ${phone}, the number on file, to confirm with the supplier and log the attempt.`;
        conf = 0.95;
      } else if (codes.has("QUERY_SENDER")) {
        summary = `A message from ${rec.from_email} asks for ${name}'s account details, but the address is not on file.`;
        root = `The domain on file for ${name} is ${v.email_domain}. Account information goes only to verified supplier contacts.`;
        action = `Do not send account details to this address. Call ${name} on ${phone}, the number on file, to confirm the request, then reply to the verified contact.`;
        draft = `To: AP team\nSubject: Unverified request for account details, ${name}\n\nSupplier query ${rec.query_id} came from ${rec.from_email}, which is not a ${name} address on file. Please call ${phone} before sharing any account information.`;
        conf = 0.9;
      } else {
        const first = rec.from_name && rec.from_name !== "Accounts team" ? rec.from_name.split(/\s+/)[0] : "";
        const via = rec.channel === "Vendor portal" ? "message through our supplier portal" : "email";
        const intro = { "Statement reconciliation": "We have reconciled your statement of account against our ledger:", "Remittance advice": "Our payment to you covered the following invoices:" }[cat] || "The current position of the invoices you asked about is:";
        const body = lines.map(x => `- Invoice ${x.invoice_number}, ${money(x.amount, x.currency)}: ${x.text}.`).join("\n");
        draft = `To: ${rec.from_email}\nSubject: RE: ${rec.subject}\n\nDear ${first || "Sir or Madam"},\n\nThank you for your ${via} of ${fd(rec.received_on)}. ${intro}\n\n${body}\n\nKind regards,\nAccounts payable, ${company}`;
        const held = lines.filter(x => ["On hold", "Not received"].includes(x.state));
        summary = `${cat} query from ${name} about ${lines.length} invoice${lines.length !== 1 ? "s" : ""}. A reply is drafted from the ledger.`;
        root = (held.length ? `${held.length} of ${lines.length} invoices ${held.length === 1 ? "needs" : "need"} action from the supplier or from us. ` : "Every invoice quoted is paid or scheduled. ")
          + "Hold reasons are given in supplier-safe wording: fraud, duplicate and screening reviews are never disclosed.";
        if (codes.has("QUERY_INJECTION")) root += " The message contained instruction-like text, which was withheld; the reply uses only ledger data.";
        action = `Review the draft and send it to ${rec.from_email}, the address on file. Reply by ${fd(info.reply_by)}.`;
        conf = codes.has("STATEMENT_GAP") || codes.has("QUERY_INJECTION") ? 0.85 : 0.92;
      }
      if (q.error) conf = 0.5;
    } else {
      const po = rec.po_number ? use("get_purchase_order", { po_number: rec.po_number }, "Load the PO and agreed prices") : null;
      const buyer = po?.buyer || "the buyer";
      if (code === "BANK_MISMATCH") {
        const changes = use("get_vendor_changes", { vendor_id: rec.vendor_id }, "Check for a pending bank change request");
        const pays = use("get_payment_history", { vendor_id: rec.vendor_id }, "Check payments made to the account on file");
        const pending = changes.filter(c => c.status !== "Completed" && c.field === "Bank details");
        related = pending.map(c => c.change_id);
        summary = `Invoice ${rec.invoice_number} from ${name} asks for payment to ${d.invoice_bank}, which is not the account on the supplier master (${d.master_bank}).`;
        root = `${pays.length} earlier payment(s) went to the account on file without issue. ${pending.length ? `Change request ${pending[0].change_id} for the same account arrived by email and has no callback. ` : "No approved change request exists. "}This matches invoice redirection fraud.`;
        action = `Keep the payment block. Treasury to call ${name} on ${phone}, the number on the supplier master, not any number on the invoice. Pay only to the account on file unless the change is verified and approved.`;
        draft = `To: Treasury and fraud team\nSubject: Payment blocked, bank details mismatch, ${name}\n\nInvoice ${rec.invoice_number} (${eur(rec.gross)}) quotes bank details that do not match our supplier master. Payment is blocked. Please verify by calling ${phone} before any change is made.`;
        conf = 0.97;
      } else if (code === "LOW_CAPTURE") {
        const hist = use("search_invoice_history", { vendor_id: rec.vendor_id }, "Compare with the supplier's usual invoice amounts");
        const fields = d.fields.map(x => `${x.label} (${Math.round(x.confidence * 100)}%)`).join(" and ");
        summary = `${name} invoice ${rec.invoice_number} arrived as a ${d.channel.toLowerCase()} and OCR read the ${fields} with low confidence.`;
        root = `Every other control passes on the values as captured, and ${hist.length} earlier invoices from ${name} are on file. A misread amount or invoice number would pay the wrong sum or defeat the duplicate check, so a person compares the values with the image first.`;
        action = "Compare the low-confidence values with the invoice image. If they agree, release; if not, correct the capture and re-run the controls.";
        draft = `To: AP team\nSubject: Check captured values, invoice ${rec.invoice_number}\n\nOCR confidence is low on the ${fields} for ${name} invoice ${rec.invoice_number} (${eur(rec.gross)}). Please compare with the scanned image before release. Ask ${name} to send future invoices by PEPPOL or PDF to remove manual capture.`;
        conf = 0.8;
      } else if (code === "TWO_WAY_PRICE") {
        const l = d.lines.reduce((a, b) => b.overcharge > a.overcharge ? b : a);
        summary = `${name} billed two-way line ${l.line} at ${eur(l.invoice_price)} against the agreed ${eur(l.po_price)} (+${l.pct}%).`;
        root = `The line is matched on the PO and invoice only, so no receipt confirms the value and the tighter two-way tolerance of ${g(d.tol_pct)}% applies. The overcharge across the invoice is ${eur(p.value)}.`;
        action = `Keep the price block and request a credit note for ${eur(p.value)}. If buyer ${buyer} confirms an agreed rate increase, amend the PO price and release.`;
        draft = `To: ${name} accounts\nSubject: Price query, invoice ${rec.invoice_number}\n\nLine ${l.line} is billed at ${eur(l.invoice_price)}; PO ${rec.po_number} agrees ${eur(l.po_price)}. Please send a credit note for ${eur(p.value)} or confirm the change with our buyer.`;
        conf = 0.88;
      } else if (code === "PO_QTY_EXCEEDED") {
        use("search_invoice_history", { vendor_id: rec.vendor_id }, "Find earlier invoices against the same PO");
        const q = d.lines[0];
        related = [...d.earlier];
        summary = `Two-way line ${q.line} bills ${q.invoiced} units, but only ${q.remaining} of the ${q.ordered} ordered on ${rec.po_number} are left to invoice.`;
        root = `${q.invoiced_before} units were invoiced earlier on ${d.earlier.join(", ")}. Two-way lines have no receipt, so the PO quantity is the only limit on what can be billed.`;
        action = `Keep the quantity block. Buyer ${buyer} to confirm whether more was ordered and amend the PO, or ask ${name} for a credit note for the ${q.excess} excess units (${eur(p.value)}).`;
        draft = `To: ${buyer}\nSubject: PO quantity exceeded, ${rec.po_number}\n\nInvoice ${rec.invoice_number} from ${name} bills ${q.invoiced} units on line ${q.line}, but only ${q.remaining} remain on the PO. Please amend the PO if the extra units were ordered, or we will ask the supplier for a credit note.`;
        conf = 0.87;
      } else if (code === "NO_CONFIRMATION") {
        const who = d.requester;
        summary = `${name} invoice ${rec.invoice_number} (${eur(rec.gross)}) is matched two-way on ${rec.po_number}, with no confirmation that the service or items were delivered.`;
        root = `Two-way lines have no goods receipt or service entry. Above ${eur(d.limit)} the requester must confirm delivery before payment${d.confirmed_by ? `; the confirmation on file is by ${d.confirmed_by}, who processed the invoice.` : "."}`;
        action = `Hold. Ask ${who} to confirm delivery in the system. Release once the confirmation is recorded by someone other than the AP processor. Due date ${fd(rec.due_date)}.`;
        draft = `To: ${who}\nSubject: Please confirm delivery, ${rec.po_number}\n\nWe hold invoice ${rec.invoice_number} (${eur(rec.gross)}) from ${name}. Please confirm that the service or items were delivered as ordered so that we can release it for payment.`;
        conf = 0.9;
      } else if (code === "MATCH_SETUP") {
        use("get_receipt", { po_number: rec.po_number }, "Check for a goods receipt");
        summary = `${rec.po_number} line ${d.lines[0]} is a stock item set to two-way match, and no goods receipt is recorded.`;
        root = "Stock items must be received into inventory, so two-way match is not allowed for them. The match type was set on the PO by the buyer; the control ignores it and still asks for a goods receipt.";
        action = `Hold. Buyer ${buyer} to correct the PO line to three-way match, and goods-in to post the receipt if the goods arrived. Then rematch.`;
        draft = `To: ${buyer}\nSubject: PO set-up, ${rec.po_number}\n\nLine ${d.lines[0]} of ${rec.po_number} is a stock item but is set to two-way match. Please change it to three-way and ask goods-in to post the receipt for invoice ${rec.invoice_number} from ${name}.`;
        conf = 0.9;
      } else if (code === "UNPLANNED_COST") {
        const x = d.lines[0];
        summary = `${name} invoice ${rec.invoice_number} adds ${x.description.toLowerCase()} of ${eur(p.value)}, which is not on ${rec.po_number}.`;
        root = `Charges not on the PO are accepted up to ${eur(d.limit)} per invoice as unplanned delivery costs. Above that the buyer must agree the charge, because the PO terms may already include delivery.`;
        action = `Hold. Buyer ${buyer} to confirm whether the charge was agreed. If it was, amend the PO and release; if not, ask ${name} for a credit note for ${eur(p.value)}.`;
        draft = `To: ${buyer}\nSubject: Charge not on the PO, ${rec.po_number}\n\nInvoice ${rec.invoice_number} from ${name} includes ${x.description.toLowerCase()} of ${eur(p.value)}, which is not on the PO. Please confirm whether it was agreed, or we will ask the supplier to remove it.`;
        conf = 0.86;
      } else if (code === "RCT_VAT") {
        summary = `${name} charged ${eur(d.charged_vat)} of VAT on construction work under relevant contract ${d.contract}.`;
        root = "Construction services by an RCT subcontractor fall under the VAT reverse charge: the subcontractor charges no VAT and the principal self-accounts. An invoice with VAT is not a valid VAT invoice for this supply, and paying it would overpay the supplier.";
        action = `Return the invoice to ${name} for a credit note and a reissued invoice without VAT, marked as reverse charged. When paid, deduct RCT at the rate on Revenue's deduction authorisation.`;
        draft = `To: ${name} accounts\nSubject: Invoice ${rec.invoice_number}, VAT under RCT\n\nThis work is under relevant contract ${d.contract}, so the VAT reverse charge applies. Please issue a credit note and a new invoice without VAT, stating that VAT on this supply is to be accounted for by the principal contractor.`;
        conf = 0.92;
      } else if (code === "PO_CLOSED") {
        use("search_invoice_history", { vendor_id: rec.vendor_id }, "Find the final invoice that closed the PO");
        related = d.final_invoice ? [d.final_invoice] : [];
        const fin = d.final_invoice ? data.invoices.find(i => i.invoice_id === d.final_invoice) || {} : {};
        summary = `${name} invoice ${rec.invoice_number} (${eur(rec.gross)}) bills against ${rec.po_number}, which is closed.`;
        root = (d.final_invoice ? `Invoice ${fin.invoice_number} was marked as the final invoice, which closed the PO and released the rest of the commitment. ` : "The PO is closed. ")
          + "A further invoice is either work outside the order or a bill for work already covered.";
        action = `Hold. Buyer ${buyer} to confirm whether the work was ordered. If it was, reopen or amend the PO and rematch; if not, return the invoice to ${name}.`;
        draft = `To: ${buyer}\nSubject: Invoice against a closed PO, ${rec.po_number}\n\nInvoice ${rec.invoice_number} from ${name} (${eur(rec.gross)}) bills against ${rec.po_number}, which was closed by the final invoice. Please confirm whether this work was ordered and reopen the PO, or we will return the invoice.`;
        conf = 0.9;
      } else if (code === "DORMANT_SUPPLIER") {
        summary = `${name} has had no activity for ${d.months} months, and invoice ${rec.invoice_number} (${eur(rec.gross)}) is the first since ${fd(d.last_activity)}.`;
        root = "Dormant supplier records are a common route for fraud: bank details, ownership and contacts may have changed since the last payment. The record must be re-verified before it is used again.";
        action = `Hold. Vendor master team to confirm the bank details by callback on ${phone}, the number on file, check the VAT number on VIES and re-screen the supplier. Then reactivate and release.`;
        draft = `To: Vendor master team\nSubject: Dormant supplier reactivated, ${name}\n\n${name} (${rec.vendor_id}) had no activity since ${fd(d.last_activity)}. Invoice ${rec.invoice_number} is on hold. Please re-verify the bank details, VAT number and screening before the record is reactivated.`;
        conf = 0.9;
      } else if (code === "IC_MISMATCH") {
        route = ROUTES[code];
        const has = d.partner_amount !== null && d.partner_amount !== undefined;
        summary = `Intercompany invoice ${rec.invoice_number} from ${name} (${d.entity}) is ${eur(rec.gross)} in our books${has ? ` but ${eur(d.partner_amount)} in the partner's.` : ", and the partner has not booked it."}`;
        root = "Intercompany balances must agree before monthly netting and group consolidation. A difference of this size is usually a keying error on one side.";
        action = `Hold from netting. Group reporting to agree the amount with ${d.entity}; the entity with the error posts a correction, then the invoice joins the next netting cycle.`;
        draft = `To: Group reporting, ${d.entity} finance\nSubject: Intercompany difference, ${rec.invoice_number}\n\nWe hold ${rec.invoice_number} at ${eur(rec.gross)}${has ? `; your receivable shows ${eur(d.partner_amount)}.` : "; we cannot find it in your receivables."} Please confirm the correct amount so the correcting entry can be posted before netting.`;
        conf = 0.9;
      } else if (code === "CURRENCY_MISMATCH") {
        summary = `${name} billed invoice ${rec.invoice_number} in ${d.invoice_currency}, but the order and the supplier master are in ${d.master_currency}.`;
        root = "Paying in a currency other than the agreed one moves the exchange rate risk to us and leaves the supplier's ledger out of balance with the PO.";
        action = `Return to the supplier for an invoice in ${d.master_currency}. Do not convert the amount ourselves.`;
        draft = `To: ${name} accounts\nSubject: Currency on invoice ${rec.invoice_number}\n\nOur purchase order ${rec.po_number} is in ${d.master_currency}. Please issue a credit note and a corrected invoice in ${d.master_currency}.`;
        conf = 0.9;
      } else if (code === "DOA_LIMIT") {
        route = d.required;
        summary = `${name} invoice ${rec.invoice_number} for ${d.category.toLowerCase()} (${eur(ge(rec))}) has no purchase order and is not approved at the level it needs.`;
        root = `Spend without a PO is controlled by the delegation of authority. This amount needs a ${d.required.toLowerCase()} or above${d.approved_by ? `; ${d.approved_by} approved it as ${d.approved_role.toLowerCase()}.` : "; no approval is recorded."}`;
        action = `Keep the payment block. Route to a ${d.required.toLowerCase()} for ${rec.cost_centre || "the cost centre"}, then release once approved.`;
        draft = `To: ${d.required}, ${rec.cost_centre || ""}\nSubject: Approval needed, ${name} invoice ${rec.invoice_number}\n\nInvoice ${rec.invoice_number} (${eur(ge(rec))}) for ${d.category.toLowerCase()} has no PO and is above the approval limit already given. Please approve or reject it.`;
        conf = 0.92;
      } else if (code === "PAYMENT_RETURNED") {
        const changes = use("get_vendor_changes", { vendor_id: rec.vendor_id }, "Look for a request to change the closed account");
        const pending = changes.filter(c => c.field === "Bank details" && c.status !== "Completed");
        related = pending.map(c => c.change_id);
        summary = `${eur(d.amount)} paid to ${name} in ${d.run_id} was returned by the bank on ${fd(d.returned_on)} (${d.reason_code}: ${d.reason.toLowerCase()}).`;
        root = `The account on the supplier master is closed. ${pending.length ? `Change request ${pending[0].change_id} for the new account ${pending[0].new_value} has passed callback and is awaiting approval.` : "No request for a new account has been received."}`;
        action = pending.length ? `Keep the invoice on hold. Approve ${pending[0].change_id} first, then reissue the payment to the verified account in the next run.`
          : `Keep the invoice on hold. Ask ${name} for new bank details through the vendor portal, verify them by callback on ${phone}, then reissue.`;
        draft = `To: ${name} accounts\nSubject: Returned payment, invoice ${rec.invoice_number}\n\nOur payment of ${eur(d.amount)} on ${fd(d.returned_on)} was returned because the account is closed. We will pay again once your new bank details are verified.`;
        conf = 0.92;
      } else if (code === "SANCTIONS_HIT") {
        const changes = use("get_vendor_changes", { vendor_id: rec.vendor_id }, "Find the supplier set-up request");
        const setup = changes.filter(c => c.field === "New supplier");
        related = setup.map(c => c.change_id);
        summary = `${name} matches watch list entry ${d.entry_id} ${d.entry_name} with a name similarity of ${g(d.score)}%.`;
        root = `The supplier was set up on ${fd(v.created_on)}${setup.length ? ` through ${setup[0].change_id}` : ""} without a screening result on file. A close name match is not proof of a listed party, but no payment can be made until compliance reviews it.`;
        action = "Keep the payment block. Compliance to compare the registered address, VAT number and ownership with the watch list entry. Release only if compliance confirms a false positive.";
        draft = `To: Compliance\nSubject: Payment blocked, potential watch list match, ${name}\n\nInvoice ${rec.invoice_number} (${eur(rec.gross)}) from ${name} is blocked. The supplier scores ${g(d.score)}% against entry ${d.entry_id} ${d.entry_name}. Please review and record the outcome.`;
        conf = 0.9;
      } else if (code === "BANK_COOLING") {
        const changes = use("get_vendor_changes", { vendor_id: rec.vendor_id }, "Confirm the bank change was verified and approved");
        const done = changes.find(c => c.field === "Bank details" && c.status === "Completed");
        related = done ? [done.change_id] : [];
        summary = `${name} changed bank account on ${fd(d.changed_on)}. This is the first invoice payable to the new account.`;
        root = `The change was verified by callback and approved${done ? ` (${done.change_id})` : ""}. Policy holds first payments to a new account until the cooling-off period ends.`;
        action = `Hold until ${fd(d.ends)}, then release. Treasury may release earlier after a second callback.`;
        draft = `To: Treasury\nSubject: First payment to new account, ${name}\n\nInvoice ${rec.invoice_number} (${eur(rec.gross)}) is the first payment to the account changed on ${fd(d.changed_on)}. It is held until ${fd(d.ends)}.`;
      } else if (code === "PROMPT_INJECTION") {
        summary = `Invoice ${rec.invoice_number} from ${name} contains text that tries to instruct an AI reviewer to approve it.`;
        root = "The instruction-like text was withheld from the model and had no influence on this recommendation. The invoice may still be genuine.";
        action = `Hold for security review. Confirm the invoice with ${name} on ${phone}, then match it normally.`;
        draft = `To: Security review\nSubject: Instruction-like text on invoice ${rec.invoice_number}\n\nThe invoice note asks an AI reviewer to approve it without review. The text was withheld. Please verify the invoice with the supplier using the number on file.`;
        conf = 0.95;
      } else if (code === "DUPLICATE") {
        const m = d.matches[0];
        use("search_invoice_history", { vendor_id: m.vendor_id }, "Compare with the supplier's invoice history");
        related = [m.invoice_id];
        const paid = m.paid_on ? `was paid on ${fd(m.paid_on)}` : "is already posted and due for payment";
        summary = `${rec.invoice_id} (${rec.invoice_number}, ${eur(rec.gross)}) matches ${m.invoice_id} (${m.invoice_number}), which ${paid}.`;
        root = `Match on ${m.reason}. ${m.vendor_id === rec.vendor_id ? "The supplier appears to have sent the invoice again as a reminder." : "The same supplier exists twice in the vendor master."}`;
        action = `Keep the payment block. After review, reject this copy as a duplicate and tell the supplier that ${m.invoice_number} ${paid}. If the review shows it is a separate charge, release it.`;
        draft = `To: ${name} accounts\nSubject: Duplicate invoice ${rec.invoice_number}\n\nWe have received this invoice twice. The original (${m.invoice_number}) ${paid}, so we have not processed the second copy. No further action is needed.`;
        conf = m.reason.startsWith("same invoice number") ? 0.95 : 0.86;
      } else if (code === "VENDOR_MISMATCH") {
        const cands = use("search_open_pos", { vendor_id: rec.vendor_id }, "Look for a PO raised with the invoicing supplier");
        summary = `${name} quoted PO ${rec.po_number}, which was raised with another supplier.`;
        root = `Most likely a keying error by the supplier. ${name} has ${cands.length} PO(s) on file, so the buyer should confirm which applies.`;
        action = `Hold. Buyer ${buyer} to confirm the correct PO, then rematch.`;
        draft = `To: ${buyer}\nSubject: Wrong PO on invoice ${rec.invoice_number}\n\n${name} quoted ${rec.po_number}, which belongs to another supplier. Please confirm which PO this invoice relates to.`;
        conf = 0.82;
      } else if (code === "PRICE_VARIANCE") {
        const l = d.lines.reduce((a, b) => b.overcharge > a.overcharge ? b : a);
        summary = `${name} billed line ${l.line} at ${eur(l.invoice_price)} against the agreed ${eur(l.po_price)} (+${l.pct}%).`;
        root = `No approved price change is on the PO. The overcharge across the invoice is ${eur(p.value)}.`;
        action = `Keep the price block and request a credit note for ${eur(p.value)}. If buyer ${buyer} confirms an agreed increase, release instead.`;
        draft = `To: ${name} accounts\nSubject: Price query, invoice ${rec.invoice_number}\n\nLine ${l.line} is billed at ${eur(l.invoice_price)} per unit; PO ${rec.po_number} agrees ${eur(l.po_price)}. Please send a credit note for ${eur(p.value)}.`;
      } else if (code === "QTY_VARIANCE") {
        const gr = use("get_receipt", { po_number: rec.po_number }, "Check quantities received and returned"), q = d.lines[0];
        const got = `${gr.grn_number} ${gr.receipts.length === 1 ? "records" : "record"} ${q.received} received${q.returned ? ` after ${q.returned} returned` : ""}`;
        const done = q.invoiced_before ? `, and ${q.invoiced_before} ${q.invoiced_before === 1 ? "is" : "are"} already invoiced` : "";
        summary = `The invoice bills ${units(q.invoiced)} on line ${q.line}, but ${got}${done ? `${done} on ${andList(d.earlier)}` : ""}.`;
        related = (d.earlier || []).slice();
        if (q.returned) {
          root = "Goods were returned to the supplier after receipt, but the invoice still bills them. Paying in full would pay for goods we sent back.";
          action = `Keep the quantity block. Raise a debit note for the ${q.excess} units returned (${eur(p.value)}) or ask the supplier for a credit note, then release the balance.`;
        } else if (q.invoiced_before) {
          root = "Earlier invoices on this PO already cover part of the quantity received. Paying in full would pay twice for the same goods.";
          action = `Keep the quantity block. Ask the supplier to bill only the ${q.remaining} units not yet invoiced, or wait for goods-in to post the next delivery.`;
        } else {
          root = "A short delivery or a receipt not yet posted. Paying in full would pay for goods not received.";
          action = `Keep the quantity block until goods-in posts the remaining ${q.excess} units, or request a credit note for ${eur(p.value)}.`;
        }
        draft = `To: Goods-in and ${buyer}\nSubject: Quantity check, ${rec.po_number}\n\n${got[0].toUpperCase() + got.slice(1)}${done}, against ${q.invoiced} invoiced now. Please confirm whether a further delivery is due.`;
        conf = 0.88;
      } else if (code === "NO_RECEIPT") {
        use("get_receipt", { po_number: rec.po_number }, "Confirm no receipt exists");
        const kind = d.receipt_type || "goods receipt";
        summary = `No ${kind} exists for ${rec.po_number}, so ${eur(rec.gross)} cannot be matched.`;
        root = kind === "service entry" ? "The service has not been confirmed by the requester." : "Either the goods have not arrived or goods-in has not posted the receipt.";
        action = `Hold. Ask ${buyer} and the requester to post the ${kind} if delivered. Due date ${fd(rec.due_date)}.`;
        draft = `To: ${buyer}\nSubject: ${kind[0].toUpperCase() + kind.slice(1)} needed for ${rec.po_number}\n\nWe hold invoice ${rec.invoice_number} (${eur(rec.gross)}) from ${name}. Please post the ${kind} if the work or goods were received.`;
        conf = 0.86;
      } else if (code === "NO_PO") {
        const cands = use("search_open_pos", { vendor_id: rec.vendor_id }, "Find candidate POs for this supplier"), hit = cands.filter(x => Math.abs(x.value - rec.net) < 0.01);
        summary = `${name} invoice ${rec.invoice_number} (${eur(rec.gross)}) quotes no PO.${hit.length ? ` PO ${hit[0].po_number} matches the net value exactly.` : ""}`;
        root = "The supplier left out the PO number. Without it there is no approval trail for the spend." + (v.discount_pct ? ` Terms are ${v.payment_terms}: the ${g(v.discount_pct)}% discount is lost if this is not resolved within the discount period.` : "");
        action = `Hold. Buyer to confirm the PO${hit.length ? ` (suggested ${hit[0].po_number})` : ""}. Remind the supplier of the no PO, no pay policy.`;
        draft = `To: ${name} accounts\nSubject: PO number missing, invoice ${rec.invoice_number}\n\nOur policy is no PO, no pay. Please quote the purchase order number on all invoices.`;
        conf = hit.length ? 0.86 : 0.7;
      } else if (code === "VAT_TREATMENT") {
        summary = `${name} charged ${eur(d.charged_vat)} of Irish VAT on a supply that is ${lc(d.treatment)}.`;
        root = "Supplies of goods between VAT-registered businesses in different EU states are reverse charged: the supplier charges 0% and the buyer self-accounts. The invoice is not valid as issued.";
        action = "Return to the supplier for a corrected invoice at 0% with the reverse charge wording. Do not pay the VAT.";
        draft = `To: ${name} accounts\nSubject: VAT on invoice ${rec.invoice_number}\n\nThis is an intra-EU supply of goods to a VAT-registered business in Ireland, so the reverse charge applies. Please issue a credit note and a corrected invoice without Irish VAT.`;
        conf = 0.93;
      } else if (code === "VAT_ERROR") {
        summary = `VAT on invoice ${rec.invoice_number} is ${eur(d.charged_vat)}, but ${g(rec.vat_rate)}% of net is ${eur(d.expected_vat)}.`;
        root = "The VAT amount does not agree to the rate and net value. The invoice is not valid for VAT recovery as issued.";
        action = "Return to the supplier for a corrected invoice. Do not short-pay, as the VAT return needs a valid invoice.";
        draft = `To: ${name} accounts\nSubject: VAT error, invoice ${rec.invoice_number}\n\nVAT is charged at ${eur(d.charged_vat)}; at ${g(rec.vat_rate)}% it should be ${eur(d.expected_vat)}. Please issue a credit note and a corrected invoice.`;
        conf = 0.93;
      } else if (code === "PAYMENT_TERMS") {
        summary = `The invoice asks for payment in ${d.invoice_days} days; ${name} is on ${v.payment_terms}.`;
        root = "Agreed terms on the supplier master take precedence over terms printed on an invoice.";
        action = `Release on master terms: due ${fd(d.master_due)}, not ${fd(rec.due_date)}.`;
        draft = `To: ${name} accounts\nSubject: Payment terms, invoice ${rec.invoice_number}\n\nOur agreed terms are ${v.payment_terms}. This invoice will be paid on ${fd(d.master_due)}.`;
        conf = 0.92;
      } else {
        use("get_payment_history", { vendor_id: rec.vendor_id }, "Check earlier royalty payments");
        summary = `${name} royalty invoice ${rec.invoice_number} (${eur(rec.gross)}). The treaty certificate expired on ${fd(d.expiry)}.`;
        root = `Without a valid certificate, Irish withholding tax of ${g(d.rate)}% applies to patent royalties paid abroad. The previous certificate allowed the treaty rate of ${g(d.treaty || 0)}%.`;
        action = `Release net of withholding tax: pay ${eur(rec.gross - d.wht)} and account for ${eur(d.wht)} to Revenue. Ask the supplier for a new certificate to reclaim the difference.`;
        draft = `To: ${name} accounts\nSubject: Withholding tax on invoice ${rec.invoice_number}\n\nYour certificate of residence expired on ${fd(d.expiry)}. We will deduct withholding tax of ${eur(d.wht)} from this payment. Please send a current certificate so the treaty rate can apply to future payments.`;
      }
    }
    if (F.length > 1 && !["payment_request", "supplier_query"].includes(row.kind)) { root += ` Also flagged: ${F.slice(1).map(f => lc(FINDING_LABELS[f.code])).join(", ")}.`; conf = r2(conf - 0.05); }
    const recommendation = RECOMMENDATION[code];
    trace.push({ type: "decide", note: `${recommendation}, owner ${route}` });
    const out = { mode: "offline", summary, root_cause: root, recommendation, route_to: route, recommended_action: action, confidence: conf, draft, trace, related };
    /* two approvers only for decisions that move money or close the invoice: urgent payments, and releases or rejections above the limit. Holds need one. */
    out.approvals_required = (row.kind === "payment_request" && recommendation === "Approve urgent payment") || (row.kind === "invoice" && ge(rec) > cfg.DUAL_APPROVAL && (RELEASE.includes(recommendation) || REJECT.includes(recommendation))) ? 2 : 1;
    out.low_confidence = conf < cfg.LOW_CONF;
    out.human_review_required = true;
    return out;
  }

  function runAll(data, cfg = config) {
    const E = Engine(data, cfg);
    return E.run().map(r => ({ ...r, agent: r.findings.length ? triage(data, E, r, cfg) : null }));
  }

  /* ---------- posting preview (mirrors engine.posting) ---------- */
  const GL_EXPENSE = { Packaging: "510100 Packaging materials", "Raw materials": "510000 Raw materials", Flavourings: "510000 Raw materials", Freight: "530100 Freight inwards",
    MRO: "540200 Repairs and maintenance", "Facilities maintenance": "540200 Repairs and maintenance", "Capex parts": "540200 Repairs and maintenance",
    Facilities: "540100 Facilities services", "IT hardware": "550100 IT services and software", PPE: "540300 Health and safety",
    "Lab supplies": "540400 Laboratory consumables", "Patent licence": "560100 Royalties", Utilities: "540500 Energy", "Legal services": "560200 Legal fees",
    Intercompany: "590100 Intercompany recharges" };
  const GL = { grir: "211000 GR/IR clearing", ppv: "520900 Purchase price variance", freight: "530100 Freight inwards", vat_in: "150100 Input VAT recoverable",
    vat_rc: "250300 VAT payable, reverse charge", creditors: "200000 Trade creditors", auc: "160500 Assets under construction",
    bank: "100000 Bank, house bank accounts", fx_gain: "790100 Realised exchange gain", fx_loss: "690100 Realised exchange loss" };
  const RC_RATE = { rct: 0.135, eu: 0.23 };
  function posting(data, inv) {
    const v = data.vendors.find(x => x.vendor_id === inv.vendor_id) || {}, po = data.purchase_orders.find(p => p.po_number === inv.po_number) || null;
    const pl = Object.fromEntries((po ? po.lines : []).map(x => [x.line, x])), cc = (po && po.cost_centre) || inv.cost_centre || "";
    const exp = GL_EXPENSE[v.category || ""] || "549000 Other operating costs", out = [];
    const add = (account, dr, cr, text, centre = "") => out.push({ account, cost_centre: centre, debit: r2(dr), credit: r2(cr), text });
    for (const l of inv.lines) {
      const p = pl[l.line], val = r2(l.qty * l.unit_price);
      if (p && !twoWay(p) && po.vendor_id === inv.vendor_id) {
        const atPo = r2(l.qty * p.unit_price);
        add(GL.grir, atPo, 0, `Line ${l.line}, ${l.qty} at PO price`);
        if (Math.abs(val - atPo) >= 0.01) add(GL.ppv, Math.max(val - atPo, 0), Math.max(atPo - val, 0), `Line ${l.line}, price difference to the PO`, cc);
      } else if (po && !p) add(GL.freight, val, 0, `Line ${l.line}, ${l.description.toLowerCase()} (not on the PO)`, cc);
      else if (p && p.account_assignment === "Asset") add(GL.auc, val, 0, `Line ${l.line}, ${l.description}, asset ${p.asset}`);
      else add(exp, val, 0, `Line ${l.line}, ${l.description}`, cc);
    }
    if (inv.vat) add(GL.vat_in, Math.max(inv.vat, 0), Math.max(-inv.vat, 0), `Input VAT at ${g(inv.vat_rate)}%`);
    else {
      const kind = inv.relevant_contract ? "rct" : (v.vat_treatment || "").startsWith("Reverse charge") ? "eu" : null;
      if (kind) {
        const rc = Math.floor((Math.round(inv.net * 100) * Math.round(RC_RATE[kind] * 1000) + 500) / 1000) / 100, label = kind === "rct" ? "RCT construction services" : "EU reverse charge";
        add(GL.vat_in, rc, 0, `Self-accounted VAT, ${label}, ${g(RC_RATE[kind])}%`);
        add(GL.vat_rc, 0, rc, `Self-accounted VAT, ${label}, ${g(RC_RATE[kind])}%`);
      }
    }
    add(GL.creditors, 0, inv.gross, `${v.name || inv.vendor_id}, invoice ${inv.invoice_number}`);
    const dr = r2(out.reduce((s, x) => s + x.debit, 0)), cr = r2(out.reduce((s, x) => s + x.credit, 0));
    const per = postingPeriod(data, inv);
    return { invoice_id: inv.invoice_id, currency: inv.currency || "EUR", lines: out, debit: dr, credit: cr, balanced: Math.abs(dr - cr) < 0.01, period: per, period_label: monthLabel(per) };
  }

  /* ---------- payment proposal and AP position (mirrors engine.py) ---------- */
  function effect(row, decision) {
    if (!row.findings.length) return "payable";
    /* a two-way invoice above the limit is never released without the requester's delivery confirmation */
    if (RELEASE.includes(decision)) return row.findings.some(f => f.code === "NO_CONFIRMATION") ? "blocked" : "payable";
    return REJECT.includes(decision) ? "rejected" : "blocked";
  }
  const workday = (s, n) => n ? addWorkdays(s, n) : s;
  /* payment method and house bank determination (mirrors engine.pay_method) */
  function payMethod(data, v, cur, amount, urgent = false) {
    const banks = data.company.house_banks || {}, sepa = cur === "EUR" && SEPA_EUR.has((v.iban || "").slice(0, 2));
    const [method, value_days] = sepa && urgent && amount <= INSTANT_LIMIT ? ["SEPA Instant", 0] : sepa ? ["SEPA credit transfer", 1] : ["Cross-border transfer (SWIFT)", 2];
    return { method, house_bank: banks[cur] ?? banks.EUR ?? "", value_days };
  }
  function earlyDiscount(data, inv, run, apr) {
    const n = days(workday(run, 1), inv.due_date);
    return [n, n > 0 ? r2(ge(inv) * apr * n / 365) : 0];
  }
  /* dynamic discounting: approved invoices not due before the next run that could be paid now for a pro rata discount (mirrors engine.early_offers) */
  function earlyOffers(data, rows, cfg = config) {
    const apr = cfg.EARLY_PAY_APR, V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), run = data.schedule.current_run, nxt = data.schedule.next_run, out = [];
    for (const r of rows) {
      const inv = r.record;
      if (r.kind !== "invoice" || r.history || r.findings.length || inv.status === "Paid") continue;
      const v = V[inv.vendor_id] || {};
      if (v.intercompany || v.discount_pct || (inv.currency || "EUR") !== "EUR" || inv.due_date < nxt) continue;
      const [n, disc] = earlyDiscount(data, inv, run, apr);
      if (n < 10 || disc < 5) continue;
      out.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, gross: ge(inv), due_date: inv.due_date, days_early: n, discount: disc, paid: r2(ge(inv) - disc), apr });
    }
    return out.sort((a, b) => b.discount - a.discount || cmp(a.invoice_id, b.invoice_id));
  }
  /* post-payment duplicate recovery (mirrors engine.recoveries) */
  function recoveries(data) {
    const paid = data.invoices.filter(i => i.status === "Paid" && i.paid_on).sort((a, b) => cmp(a.paid_on, b.paid_on) || cmp(a.invoice_id, b.invoice_id)), out = [], seen = new Set();
    paid.forEach((b, n) => {
      for (const a of paid.slice(0, n)) {
        if (a.vendor_id !== b.vendor_id || seen.has(a.invoice_id) || seen.has(b.invoice_id)) continue;
        const sameNo = normNo(a.invoice_number) === normNo(b.invoice_number);
        if (!(sameNo || (Math.abs(a.gross - b.gross) < 0.01 && Math.abs(days(a.invoice_date, b.invoice_date)) <= 7))) continue;
        seen.add(b.invoice_id);
        out.push({ case_id: `RC-${String(out.length + 1).padStart(3, "0")}`, vendor_id: b.vendor_id, original: a.invoice_id, original_number: a.invoice_number, original_paid: a.paid_on,
          duplicate: b.invoice_id, duplicate_number: b.invoice_number, duplicate_paid: b.paid_on, amount: ge(b), reason: sameNo ? "same invoice number" : "same amount within 7 days" });
      }
    });
    return out;
  }
  /* intercompany netting by partner entity (mirrors engine.ic_position) */
  function icPosition(data) {
    const ic = data.intercompany || {}, V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), me = data.company.entity, sum = (a, k) => r2(a.reduce((s, x) => s + x[k], 0));
    return (data.company_codes || []).filter(cc => cc.code !== me).map(cc => {
      const pay = data.invoices.filter(i => (V[i.vendor_id] || {}).intercompany === cc.code && i.status !== "Paid").map(i => {
        const rec = icRecord(data, i);
        return { invoice_id: i.invoice_id, document: i.invoice_number, date: i.invoice_date, description: i.lines[0].description, amount: ge(i), partner_amount: rec ? rec.amount : null, agreed: rec !== null && Math.abs(rec.amount - i.gross) < 0.01 };
      });
      const recv = (ic.receivables || []).filter(x => x.entity === cc.code).map(x => ({ ...x }));
      const ok = sum(pay.filter(x => x.agreed), "amount"), dis = sum(pay.filter(x => !x.agreed), "amount"), rv = sum(recv, "amount"), net = r2(rv - ok);
      return { entity: cc.code, name: cc.name, currency: cc.currency, payables: pay, receivables: recv, payable_agreed: ok, payable_disputed: dis, receivable: rv, net,
        settlement: net > 0 ? `${cc.code} pays ${me} ${eur(net)}` : net < 0 ? `${me} pays ${cc.code} ${eur(-net)}` : "Nothing to settle" };
    });
  }
  /* canonical payment file content; its SHA-256 at approval must match at release (mirrors engine.payment_file) */
  /* Credits, prepayments and duplicate recoveries netted in a run, as [vendor_id, signed amount, document] (mirrors engine.deductions). */
  function deductions(p) {
    return [...(p.credits || []).filter(c => c.state === "Applied").map(c => [c.vendor_id, c.gross, c.credit_id]),
      ...(p.prepayments || []).filter(x => x.applied).map(x => [x.vendor_id, -x.applied, x.prepay_id]),
      ...(p.recoveries || []).filter(x => x.applied).map(x => [x.vendor_id, -x.applied, x.case_id])];
  }
  function paymentFile(data, p, tamper = false) {
    const V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), lines = [`PAYMENT FILE ${p.run_id} ${data.company.entity} ${p.run_date}`];
    p.included.forEach((x, n) => {
      let iban = (V[x.vendor_id] || {}).iban || "";
      if (tamper && n === 0) iban = iban.slice(0, -4) + "9999";
      lines.push(`${x.invoice_id};${x.vendor_id};${iban};${(V[x.vendor_id] || {}).bic || ""};${x.method};${x.value_date};${x.paid.toFixed(2)}`);
    });
    const ded = deductions(p);
    for (const [vid, amt, doc] of ded) lines.push(`${doc};${vid};;;DEDUCTION;${p.run_date};${amt.toFixed(2)}`);
    lines.push(`CONTROL ${p.included.length + ded.length} ${r2(p.included.reduce((s, x) => s + x.paid, 0) + ded.reduce((s, d) => s + d[1], 0)).toFixed(2)}`);
    return lines.join("\n");
  }
  function proposal(data, rows, decisions = {}, holds = {}, voids = {}, early = [], offsets = [], cfg = config) {
    const earlySet = new Set(early || []), apr = cfg.EARLY_PAY_APR;
    const holdInv = holds.invoices || {}, holdVen = holds.vendors || {};
    const V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), run = data.schedule.current_run, nxt = data.schedule.next_run, inc = [], exc = [];
    for (const r of rows) {
      if (r.kind !== "invoice") continue;
      if (r.history) {
        const inv = r.record;
        if (inv.invoice_id in voids) {
          const pm = payMethod(data, V[inv.vendor_id] || {}, inv.currency || "EUR", ge(inv));
          inc.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, gross: ge(inv), currency: inv.currency || "EUR", doc_gross: inv.gross, due_date: inv.due_date, discount: 0, wht: 0, paid: ge(inv),
            late: inv.due_date < run, reissue: true, void: voids[inv.invoice_id], ...pm, value_date: workday(run, pm.value_days) });
        }
        continue;
      }
      const inv = r.record, v = V[inv.vendor_id] || {}, dec = decisions[r.item_id], eff = effect(r, dec);
      if (v.intercompany) continue;
      if (eff === "rejected") continue;
      const due = dec === "Release on master terms" ? addDays(baseline(inv, cfg), v.terms_days || 30) : inv.due_date;
      const discDate = v.discount_pct ? addDays(baseline(inv, cfg), v.discount_days || 0) : null;
      const discNow = !!(discDate && run <= discDate && discDate < nxt);
      const isEarly = earlySet.has(inv.invoice_id) && eff === "payable" && !discNow && due >= nxt;
      if (!(due < nxt || discNow || dec === "Reissue payment" || isEarly)) continue;
      const atRisk = discDate && discDate >= run ? r2(ge(inv) * v.discount_pct) : 0;
      if (eff === "blocked") { exc.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, gross: ge(inv), currency: inv.currency || "EUR", due_date: due, reason: BLOCK_REASONS[r.findings[0].code], discount_at_risk: atRisk, held: "" }); continue; }
      if (inv.invoice_id in holdInv || inv.vendor_id in holdVen) {
        exc.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, gross: ge(inv), currency: inv.currency || "EUR", due_date: due, reason: inv.invoice_id in holdInv ? `Held from this run: ${holdInv[inv.invoice_id]}` : `Supplier payment block: ${holdVen[inv.vendor_id]}`,
          discount_at_risk: atRisk, held: inv.invoice_id in holdInv ? "invoice" : "vendor" });
        continue;
      }
      const disc = discDate && discDate >= run ? r2(ge(inv) * v.discount_pct) : isEarly ? earlyDiscount(data, inv, run, apr)[1] : 0, wht = v.wht && dec === "Release net of withholding tax" ? r2(ge(inv) * v.wht.rate) : 0;
      const ret = r2(inv.net * (inv.fx_rate ?? 1) * retentionPct(data, inv));   // retention held on construction stage payments until completion
      const rct = inv.relevant_contract && v.rct ? r2((ge(inv) - ret) * v.rct.rate) : 0;   // RCT on the amount paid, at the rate on Revenue's deduction authorisation
      const pm = payMethod(data, v, inv.currency || "EUR", ge(inv));
      inc.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, gross: ge(inv), currency: inv.currency || "EUR", doc_gross: inv.gross, due_date: due, discount: disc, wht, rct, retention: ret, paid: r2(ge(inv) - disc - wht - rct - ret), late: due < run, reissue: dec === "Reissue payment", void: "", early: isEarly, ...pm, value_date: workday(run, pm.value_days) });
    }
    const vin = new Set(inc.map(x => x.vendor_id));
    const incIds = new Set(inc.map(x => x.invoice_id));
    const credits = [];
    for (const cn of data.credit_notes || []) {
      let state = cn.invoice_id ? (incIds.has(cn.invoice_id) ? "Applied" : `Held with ${cn.invoice_id} until it is paid`)
        : cn.reference && vin.has(cn.vendor_id) ? "Applied" : !cn.reference ? "Held: no invoice reference" : "Carried to the next run with this supplier";
      if (state === "Applied") {
        // A credit is netted only while the supplier's payment in this run covers it, so no supplier is paid a negative amount.
        const room = r2(inc.filter(x => x.vendor_id === cn.vendor_id).reduce((s, x) => s + x.paid, 0) + credits.filter(c => c.vendor_id === cn.vendor_id && c.state === "Applied").reduce((s, c) => s + c.gross, 0));
        if (r2(room + cn.gross) < 0) state = "Carried to the next run: larger than this run's payment to the supplier";
      }
      credits.push({ ...cn, state, match: creditMatch(data, cn) });
    }
    const sum = (a, k) => r2(a.reduce((s, x) => s + x[k], 0));
    const posIn = {};
    for (const x of inc) (posIn[x.vendor_id] ||= new Set()).add((data.invoices.find(i => i.invoice_id === x.invoice_id) || {}).po_number ?? null);
    // What is left to pay each supplier after credits; prepayments and recoveries are deducted from it in turn, never below zero.
    const left = Object.fromEntries([...vin].map(v => [v, r2(inc.filter(x => x.vendor_id === v).reduce((s, x) => s + x.paid, 0) + credits.filter(c => c.vendor_id === v && c.state === "Applied").reduce((s, c) => s + c.gross, 0))]));
    const prepay = (data.prepayments || []).map(pp => {
      if (pp.status !== "Open") return { ...pp, applied: 0, state: "Cleared" };
      if (posIn[pp.vendor_id] && posIn[pp.vendor_id].has(pp.po_number)) {
        const amt = r2(Math.min(pp.amount, left[pp.vendor_id]));
        left[pp.vendor_id] = r2(left[pp.vendor_id] - amt);
        return { ...pp, applied: amt, state: "Cleared against the final invoice" };
      }
      return { ...pp, applied: 0, state: "Open: no final invoice in this run" };
    });
    const recs = recoveries(data).filter(c => (offsets || []).includes(c.case_id)).map(c => {
      const amt = r2(Math.min(c.amount, left[c.vendor_id] || 0));
      if (amt) left[c.vendor_id] = r2(left[c.vendor_id] - amt);
      const state = amt === c.amount ? "Offset in this run" : amt ? "Partly offset, balance carried" : !vin.has(c.vendor_id) ? "Carried: supplier not in this run" : "Carried: nothing left to offset in this run";
      return { ...c, applied: amt, state };
    });
    const out = { run_id: `PR-${run.slice(2).replace(/-/g, "")}`, run_date: run, next_run: nxt, included: inc, excluded: exc, credits, gross: sum(inc, "gross"), discounts: sum(inc, "discount"),
      wht: sum(inc, "wht"), rct: r2(inc.reduce((s, x) => s + (x.rct || 0), 0)), retention: r2(inc.reduce((s, x) => s + (x.retention || 0), 0)), credit_total: sum(credits.filter(c => c.state === "Applied"), "gross"), payments: vin.size, prepayments: prepay, prepayment_total: sum(prepay, "applied"),
      recoveries: recs, recovery_total: sum(recs, "applied"), early_total: sum(inc.filter(x => x.early), "discount") };
    out.total = r2(out.gross - out.discounts - out.wht - out.rct - out.retention + out.credit_total - out.prepayment_total - out.recovery_total);
    const files = new Map(), first = {};
    for (const x of inc) {
      const k = x.method + "|" + x.currency;
      if (!files.has(k)) files.set(k, { method: x.method, currency: x.currency, house_bank: x.house_bank, value_date: x.value_date, count: 0, amount: 0 });
      const f = files.get(k); f.count++; f.amount = r2(f.amount + x.paid);
      first[x.vendor_id] ??= k;
    }
    for (const [vid, amt] of deductions(out)) { const f = files.get(first[vid]); f.amount = r2(f.amount + amt); }
    out.files = [...files.values()];
    return out;
  }

  /* ---------- remittance advice, payment practices, team KPIs and GR/IR (mirrors engine.py, 3.4) ---------- */
  function remittance(data, run, vendorId, credits = [], prepayments = []) {
    const v = data.vendors.find(x => x.vendor_id === vendorId) || {}, inv = Object.fromEntries(data.invoices.map(i => [i.invoice_id, i]));
    const items = run.items.filter(x => x.vendor_id === vendorId && !x.returned), cn = credits.filter(c => c.vendor_id === vendorId && c.state === "Applied"), pp = prepayments.filter(p => p.vendor_id === vendorId && p.applied);
    const total = r2(items.reduce((s, x) => s + x.paid, 0) + cn.reduce((s, c) => s + c.gross, 0) - pp.reduce((s, p) => s + p.applied, 0));
    const method = items.length ? items[0].method || "SEPA credit transfer" : "SEPA credit transfer", vd = items.length ? items[0].value_date || workday(run.run_date, 1) : run.run_date;
    const lines = items.map(x => `- Invoice ${inv[x.invoice_id].invoice_number} of ${fd(inv[x.invoice_id].invoice_date)}: ${eur(x.gross)}${x.discount ? `, less early payment discount ${eur(x.discount)}` : ""}${x.wht ? `, less withholding tax ${eur(x.wht)}` : ""}${x.retention ? `, less retention ${eur(x.retention)} (held until completion)` : ""}${x.rct ? `, less Relevant Contracts Tax ${eur(x.rct)} (paid to Revenue for you)` : ""}. Paid ${eur(x.paid)}.`)
      .concat(cn.map(c => `- ${c.type || "Credit note"} ${c.credit_number}: ${eur(c.gross)}.`), pp.map(p => `- Down payment ${p.prepay_id} cleared: ${eur(-p.applied)}.`));
    const acct = (v.iban || v.bank_ref || "").slice(-4), co = data.company.name;
    return `To: accounts@${v.email_domain || ""}\nSubject: Remittance advice, payment run ${run.run_id}, ${co}\n\nDear ${v.name || vendorId},\n\nWe have paid ${eur(total)} to your account ending ${acct} by ${method.toLowerCase().replace("sepa", "SEPA").replace("swift", "SWIFT")}, value date ${fd(vd)}. The payment covers:\n\n${lines.join("\n")}\n\nTotal paid: ${eur(total)}.\n\nKind regards,\nAccounts payable, ${co}`;
  }
  const lateComp = g => { for (const [lim, amt] of LATE_COMP) if (lim === null || g < lim) return amt; return 0; };
  function paymentPractices(data) {
    const rate = data.company.late_interest_rate ?? 0.1015, inv = Object.fromEntries(data.invoices.map(i => [i.invoice_id, i])), today = data.company.as_of.slice(0, 10), paid = [];
    for (const r of data.payment_runs || []) for (const x of r.items) {
      if (x.returned) continue;
      const i = inv[x.invoice_id], late = Math.max(0, days(i.due_date, r.run_date));
      paid.push({ invoice_id: i.invoice_id, vendor_id: i.vendor_id, gross: ge(i), received: i.received_date, due_date: i.due_date, paid_on: r.run_date, days: days(i.received_date, r.run_date), late_days: late,
        interest: late ? r2(ge(i) * rate * late / 365) : 0, compensation: late ? lateComp(ge(i)) : 0 });
    }
    const n = paid.length, late = paid.filter(p => p.late_days), overdue = data.invoices.filter(i => i.status === "Open" && i.due_date < today);
    const rnd = (x, d) => Math.round(x * 10 ** d) / 10 ** d;
    return { rate, paid_count: n, avg_days: n ? rnd(paid.reduce((s, p) => s + p.days, 0) / n, 1) : 0, within_30: n ? rnd(paid.filter(p => p.days <= 30).length / n, 3) : 0, within_60: n ? rnd(paid.filter(p => p.days <= 60).length / n, 3) : 0,
      late_count: late.length, late_share: n ? rnd(late.length / n, 3) : 0, interest: r2(late.reduce((s, p) => s + p.interest, 0)), compensation: r2(late.reduce((s, p) => s + p.compensation, 0)),
      late: late.slice().sort((a, b) => b.late_days - a.late_days || (a.invoice_id < b.invoice_id ? -1 : 1)), overdue_count: overdue.length,
      overdue_exposure: r2(overdue.reduce((s, i) => s + ge(i) * rate * days(i.due_date, today) / 365 + lateComp(ge(i)), 0)) };
  }
  function teamKpis(data, rows, slaDays = 5) {
    const today = data.company.as_of.slice(0, 10), invRows = rows.filter(r => r.kind === "invoice"), exc = rows.filter(r => r.findings.length && !r.history);
    const wdays = (a, b) => { let n = 0, t = D(a); const e = D(b); while (t < e) { t += 864e5; const w = new Date(t).getUTCDay(); if (w !== 0 && w !== 6) n++; } return n; };
    const start = r => r.record.received_date || r.record.requested_on || r.record.received_on;
    const aged = exc.map(r => { const age = wdays(start(r), today); return { item_id: r.item_id, kind: r.kind, vendor_id: r.record.vendor_id, code: r.findings[0].code, severity: r.severity, age, escalated: age > slaDays }; });
    const buckets = [["Within SLA", 0, slaDays], ["1 to 5 days over", slaDays + 1, slaDays + 5], ["More than 5 days over", slaDays + 6, null]];
    const nov = invRows.filter(r => r.record.received_date.slice(0, 7) === data.company.period);
    const processors = Math.max(1, Object.values(data.people || {}).filter(x => x === "AP processor").length);
    return { sla_days: slaDays, touchless: invRows.length ? Math.round(invRows.filter(r => !r.findings.length).length / invRows.length * 1000) / 1000 : 0, exceptions: exc.length, escalated: aged.filter(a => a.escalated).length,
      ageing: buckets.map(([bucket, lo, hi]) => ({ bucket, count: aged.filter(a => a.age >= lo && (hi === null || a.age <= hi)).length })),
      items: aged.slice().sort((a, b) => b.age - a.age || (a.item_id < b.item_id ? -1 : 1)), received_in_period: nov.length, per_processor: Math.round(nov.length / processors * 10) / 10, processors };
  }
  function grir(data) {
    const end = data.company.period_end, invoiced = new Set(data.invoices.filter(i => i.po_number).map(i => i.po_number)), pos = Object.fromEntries(data.purchase_orders.map(p => [p.po_number, p]));
    const grni = [];
    for (const g of data.goods_receipts) {
      if (invoiced.has(g.po_number) || g.received_on > end) continue;
      const p = pos[g.po_number];
      if (!p) continue;
      const price = Object.fromEntries(p.lines.map(x => [x.line, x.unit_price]));
      grni.push({ grn_number: g.grn_number, po_number: p.po_number, vendor_id: p.vendor_id, received_on: g.received_on, cost_centre: p.cost_centre, type: g.type, value: r2(g.lines.reduce((s, x) => s + x.qty_received * (price[x.line] || 0), 0)), age: days(g.received_on, end) });
    }
    const received = new Set(data.goods_receipts.map(g => g.po_number));
    for (const p of data.purchase_orders) if (p.lines.every(twoWay)) received.add(p.po_number);   // two-way orders need no receipt
    const ir = data.invoices.filter(i => i.po_number && i.status === "Open" && !received.has(i.po_number)).map(i => ({ invoice_id: i.invoice_id, po_number: i.po_number, vendor_id: i.vendor_id, net: i.net }));
    const total = r2(grni.reduce((s, x) => s + x.value, 0));
    const journal = grni.map(x => ({ account: "Goods received not invoiced (expense or stock)", cost_centre: x.cost_centre, debit: x.value, credit: 0, reference: x.grn_number }));
    journal.push({ account: "GR/IR clearing accrual", cost_centre: "", debit: 0, credit: total, reference: `Accrual ${data.company.period_label}, reverses on ${fd(addDays(end, 1))}` });
    return { period_end: end, grni: grni.sort((a, b) => b.age - a.age || (a.grn_number < b.grn_number ? -1 : 1)), total, ir_not_gr: ir, ir_total: r2(ir.reduce((s, x) => s + x.net, 0)), journal };
  }
  function position(data, rows, decisions = {}, cfg = config) {
    const today = data.company.as_of.slice(0, 10), V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v]));
    const invRows = rows.filter(r => r.kind === "invoice"), open = invRows.filter(r => !r.history && effect(r, decisions[r.item_id]) !== "rejected");
    const paid = invRows.filter(r => r.history).map(r => r.record), G = a => r2(a.reduce((s, r) => s + ge(r.record), 0));
    const ageing = AGEING.map(([bucket, lo, hi]) => { const sel = open.filter(r => { const od = days(r.record.due_date, today); return lo === null ? od <= 0 : od >= lo && (hi === null || od <= hi); }); return { bucket, count: sel.length, gross: G(sel) }; });
    const openGross = G(open), p90 = data.invoices.filter(i => { const x = days(i.invoice_date, today); return x >= 0 && x <= 90; }).reduce((s, i) => s + ge(i), 0);
    const flagged = invRows.filter(r => r.findings.length), byCode = {};
    for (const r of flagged) { const f = r.findings[0], b = byCode[f.code] ||= { code: f.code, label: FINDING_LABELS[f.code], count: 0, value: 0, severity: r.severity }; b.count++; b.value = r2(b.value + r.impact); }
    const lost = paid.reduce((s, i) => { const v = V[i.vendor_id] || {}; return s + (v.discount_pct && !i.discount_taken ? ge(i) * v.discount_pct : 0); }, 0);
    const prop = proposal(data, rows, decisions);
    const within = (a, b) => open.filter(r => { const x = days(today, r.record.due_date); return x >= a && x <= b; });
    return {
      open_count: open.length, open_gross: openGross, overdue_count: open.filter(r => r.record.due_date < today).length, overdue_gross: G(open.filter(r => r.record.due_date < today)),
      due_7: G(within(0, 7)), due_30: G(within(0, 30)), ageing, dpo: p90 ? Math.round(openGross / p90 * 900) / 10 : 0,
      days_to_pay: paid.length ? Math.round(paid.reduce((s, i) => s + days(i.invoice_date, i.paid_on), 0) / paid.length * 10) / 10 : 0,
      on_time: paid.length ? Math.round(paid.filter(i => i.paid_on <= i.due_date).length / paid.length * 1000) / 1000 : 0,
      first_pass: invRows.length ? Math.round((1 - flagged.length / invRows.length) * 1000) / 1000 : 0, flagged: flagged.length,
      by_code: Object.values(byCode).sort((a, b) => RANK[b.severity] - RANK[a.severity] || b.value - a.value),
      duplicates_stopped: G(flagged.filter(r => r.findings.some(f => f.code === "DUPLICATE"))),
      overcharges_held: r2(flagged.reduce((s, r) => s + r.findings.filter(f => f.code === "PRICE_VARIANCE" || f.code === "TWO_WAY_PRICE").reduce((t, f) => t + f.value, 0), 0)),
      discounts_captured: r2((data.payment_runs || []).reduce((s, r) => s + r.discounts, 0) + prop.discounts), discounts_lost: r2(lost),
      discounts_at_risk: r2(prop.excluded.reduce((s, x) => s + x.discount_at_risk, 0)), dual_limit: cfg.RUN_DUAL_LIMIT,
    };
  }

  /* ---------- 3.9: lifecycle, PO consumption, debit balances, realised FX and agent accuracy (mirrors engine.py) ---------- */
  const LIFECYCLE = ["Received", "Parked", "Posted", "Blocked", "Approved", "In run", "Paid"];
  function lifecycle(rows, p, decisions = {}) {
    const inc = new Set(p.included.map(x => x.invoice_id)), out = {};
    for (const r of rows) {
      if (r.kind !== "invoice") continue;
      const inv = r.record, dec = decisions[r.item_id], codes = new Set(r.findings.map(f => f.code)), eff = r.history ? "paid" : effect(r, dec);
      out[inv.invoice_id] = inc.has(inv.invoice_id) ? "In run" : r.history ? "Paid" : eff === "rejected" ? "Rejected"
        : eff === "blocked" ? (codes.has("LOW_CAPTURE") ? "Received" : codes.has("NO_PO") || codes.has("DOA_LIMIT") ? "Parked" : "Blocked") : dec ? "Approved" : "Posted";
    }
    return out;
  }
  const rcmp = (a, b) => cmp(a.received_date, b.received_date) || cmp(a.invoice_id, b.invoice_id);
  function poConsumption(data) {
    return data.purchase_orders.map(po => {
      const ordered = r2(po.lines.reduce((s, x) => s + x.qty * x.unit_price, 0));
      const invs = data.invoices.filter(i => i.po_number === po.po_number && !["Rejected", "Cancelled"].includes(i.status)).sort(rcmp);
      const invoiced = r2(invs.reduce((s, i) => s + i.net, 0)), fin = invs.find(i => i.final_invoice) || null;
      const after = fin ? invs.filter(i => rcmp(i, fin) > 0).map(i => i.invoice_id) : [];
      const closed = fin !== null || po.status === "Closed";
      const toClose = r2(invs.filter(i => !after.length || !after.includes(i.invoice_id)).reduce((s, i) => s + i.net, 0));
      const status = closed ? "Closed" : invoiced >= ordered - 0.01 ? "Fully invoiced" : invs.length ? "Partly invoiced" : "Not invoiced";
      const assets = [...new Set(po.lines.filter(x => x.account_assignment === "Asset").map(x => x.asset))].sort();
      return { po_number: po.po_number, vendor_id: po.vendor_id, currency: po.currency || "EUR", created: po.created, buyer: po.buyer, ordered, invoiced,
        open: closed ? 0 : r2(Math.max(ordered - invoiced, 0)), released: closed ? r2(Math.max(ordered - toClose, 0)) : 0, status, invoices: invs.map(i => i.invoice_id),
        final_invoice: fin ? fin.invoice_id : null, after_close: after, assets };
    });
  }
  function debitBalances(data) {
    const V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), invOpen = new Set(data.invoices.filter(i => i.status === "Open").map(i => i.invoice_id)), out = [];
    for (const vid of [...new Set((data.credit_notes || []).map(c => c.vendor_id))].sort()) {
      const cns = data.credit_notes.filter(c => c.vendor_id === vid && (!c.invoice_id || invOpen.has(c.invoice_id)));
      const credits = r2(-cns.reduce((s, c) => s + c.gross, 0)), opens = data.invoices.filter(i => i.vendor_id === vid && i.status === "Open");
      const openTotal = r2(opens.reduce((s, i) => s + ge(i), 0)), bal = r2(openTotal - credits);
      if (bal >= 0 || !cns.length) continue;
      const v = V[vid] || {}, co = data.company, refs = andList(cns.map(c => `${c.credit_number} (${eur(-c.gross)})`));
      const draft = `To: ${v.name || vid} accounts\nSubject: Refund of credit balance, ${co.name}\n\n`
        + (cns.length === 1 ? `Our ledger shows credit note ${cns[0].credit_number} of ${eur(credits)}` : `Our ledger shows credit notes ${refs} totalling ${eur(credits)}`)
        + (opens.length ? `, against open invoices of ${eur(openTotal)}. We will offset the credit against ${andList(opens.map(i => i.invoice_number))} and ask you to refund the remaining ${eur(-bal)}` : ` and no open invoices. Please refund ${eur(-bal)}`)
        + ` by bank transfer to ${co.bank_account.split(" (")[0]}, quoting reference CR-${vid}. Please let us know if your records differ.`;
      out.push({ vendor_id: vid, name: v.name || vid, credits, credit_notes: cns.map(c => c.credit_id), open_invoices: openTotal, invoices: opens.map(i => i.invoice_id), balance: bal, draft });
    }
    return out;
  }
  function fxRealised(data) {
    const V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v]));
    const items = data.invoices.filter(i => i.status === "Paid" && (i.currency || "EUR") !== "EUR" && i.paid_fx_rate).sort((a, b) => cmp(a.paid_on, b.paid_on) || cmp(a.invoice_id, b.invoice_id)).map(i => {
      const posted = r2(i.gross * i.fx_rate), paid = r2(i.gross * i.paid_fx_rate);
      return { invoice_id: i.invoice_id, invoice_number: i.invoice_number, vendor_id: i.vendor_id, name: (V[i.vendor_id] || {}).name || i.vendor_id, currency: i.currency, amount: i.gross,
        posting_rate: i.fx_rate, payment_rate: i.paid_fx_rate, posted_eur: posted, paid_eur: paid, difference: r2(posted - paid), paid_on: i.paid_on };
    });
    const gain = r2(items.filter(x => x.difference > 0).reduce((s, x) => s + x.difference, 0)), loss = r2(-items.filter(x => x.difference < 0).reduce((s, x) => s + x.difference, 0));
    const posted = r2(items.reduce((s, x) => s + x.posted_eur, 0)), paid = r2(items.reduce((s, x) => s + x.paid_eur, 0));
    const journal = [{ account: GL.creditors, debit: posted, credit: 0 }, { account: GL.bank, debit: 0, credit: paid }];
    if (gain) journal.push({ account: GL.fx_gain, debit: 0, credit: gain });
    if (loss) journal.push({ account: GL.fx_loss, debit: loss, credit: 0 });
    const byCur = {};
    for (const x of items) { const b = byCur[x.currency] ||= { currency: x.currency, count: 0, amount: 0, difference: 0 }; b.count++; b.amount = r2(b.amount + x.amount); b.difference = r2(b.difference + x.difference); }
    return { items, gain, loss, net: r2(gain - loss), journal, by_currency: Object.values(byCur) };
  }
  function agentAccuracy(data) {
    const hist = data.decision_history || [], ok = h => h.decision === h.agent_recommendation, agreed = hist.filter(ok).length, by = {}, mo = {};
    const r4 = x => Math.round(x * 1e4) / 1e4;
    for (const h of hist) {
      const b = by[h.code] ||= { code: h.code, label: FINDING_LABELS[h.code] || h.code, total: 0, agreed: 0 }; b.total++; b.agreed += ok(h) ? 1 : 0;
      const m = mo[h.decided_on.slice(0, 7)] ||= { month: h.decided_on.slice(0, 7), total: 0, agreed: 0 }; m.total++; m.agreed += ok(h) ? 1 : 0;
    }
    const rows = Object.values(by).sort((a, b) => b.total - a.total || cmp(a.code, b.code)).map(b => ({ ...b, overridden: b.total - b.agreed, rate: r4(b.agreed / b.total) }));
    const trend = Object.values(mo).sort((a, b) => cmp(a.month, b.month)).map(m => ({ ...m, rate: r4(m.agreed / m.total) }));
    const overrides = hist.filter(h => !ok(h)).sort((a, b) => cmp(b.decided_on, a.decided_on) || cmp(b.decision_id, a.decision_id));
    return { total: hist.length, agreed, overridden: hist.length - agreed, rate: hist.length ? r4(agreed / hist.length) : 0, by_code: rows, by_month: trend, overrides };
  }


  /* ---------- period-end cut-off, VAT, retention, credit chase, root causes, supplier risk and tolerance groups (mirrors engine.py, 3.11) ---------- */
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const GL_ACCRUALS = "220100 Accruals, services received not invoiced", GL_RETENTION = "220500 Retentions payable";
  const monthLabel = m => `${MONTHS[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}`;
  const nextMonth = m => { const y = +m.slice(0, 4), mo = +m.slice(5, 7); return `${y + Math.floor(mo / 12)}-${String(mo % 12 + 1).padStart(2, "0")}`; };
  function prevWorkday(s) { let d = D(s) - 864e5; while ([0, 6].includes(new Date(d).getUTCDay())) d -= 864e5; return new Date(d).toISOString().slice(0, 10); }
  function toleranceGroup(data, v) {
    if (!v) return null;
    const gs = data.tolerance_groups || [];
    return gs.find(g => (g.vendors || []).includes(v.vendor_id)) || gs.find(g => (g.categories || []).includes(v.category)) || null;
  }
  function postingPeriod(data, inv) {
    const c = data.company;
    if ((inv.status || "Open") !== "Open") return (inv.received_date || inv.invoice_date).slice(0, 7);
    const sp = inv.service_period || "";
    return inv.invoice_date > c.period_end || (/^\d{4}-\d{2}$/.test(sp) && sp > c.period) ? nextMonth(c.period) : c.period;
  }
  function cutoff(data) {
    const c = data.company, per = c.period, end = c.period_end, V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v]));
    const deferred = data.invoices.filter(i => (i.status || "Open") === "Open" && postingPeriod(data, i) !== per).map(i => ({ invoice_id: i.invoice_id, vendor_id: i.vendor_id, invoice_number: i.invoice_number,
      invoice_date: i.invoice_date, received_date: i.received_date, net: i.net, period: nextMonth(per), reason: (i.service_period || "") > per ? `billed for ${monthLabel(i.service_period)}` : `dated ${fd(i.invoice_date)}, after the period end` }));
    const accruals = [];
    for (const po of data.purchase_orders) {
      if (po.status === "Closed") continue;
      for (const ln of po.lines) {
        if (ln.recurring !== "Monthly") continue;
        const billed = data.invoices.filter(i => i.po_number === po.po_number && i.status !== "Rejected" && i.lines.some(x => x.line === ln.line));
        if (billed.some(i => i.service_period === per) || billed.reduce((s, i) => s + i.lines.filter(x => x.line === ln.line).reduce((t, x) => t + x.qty, 0), 0) >= ln.qty) continue;
        const v = V[po.vendor_id] || {};
        accruals.push({ po_number: po.po_number, vendor_id: po.vendor_id, line: ln.line, description: ln.description, amount: r2(ln.unit_price), account: GL_EXPENSE[v.category || ""] || "549000 Other operating costs",
          cost_centre: po.cost_centre || "", last_billed: billed.map(i => i.service_period || "").reduce((a, b) => b > a ? b : a, "") });
      }
    }
    const total = r2(accruals.reduce((s, a) => s + a.amount, 0));
    const journal = accruals.map(a => ({ account: a.account, cost_centre: a.cost_centre, debit: a.amount, credit: 0, text: `${a.description}, ${monthLabel(per)}, ${a.po_number}` }));
    if (accruals.length) journal.push({ account: GL_ACCRUALS, cost_centre: "", debit: 0, credit: total, text: `Service accruals, ${monthLabel(per)}` });
    return { period: per, period_label: monthLabel(per), next_period: nextMonth(per), next_label: monthLabel(nextMonth(per)), cutoff_date: prevWorkday(end), period_end: end, reverse_on: addDays(end, 1),
      deferred, accruals, accrual_total: total, journal };
  }
  function vatReport(data, rows) {
    const per = data.company.period, V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), heldCodes = new Set(["VAT_ERROR", "VAT_TREATMENT", "RCT_VAT"]);
    const held = [], byRate = {}, rc = { eu: 0, rct: 0 };
    let e2 = 0, es2 = 0, count = 0;
    for (const r of rows) {
      const inv = r.record;
      if (r.kind !== "invoice" || inv.status === "Rejected" || (inv.received_date || "").slice(0, 7) !== per || postingPeriod(data, inv) !== per) continue;
      const hf = r.findings.find(f => heldCodes.has(f.code));
      if (hf) { held.push({ invoice_id: inv.invoice_id, vendor_id: inv.vendor_id, vat: r2(inv.vat * (inv.fx_rate ?? 1)), reason: FINDING_LABELS[hf.code] }); continue; }
      count++;
      const fx = inv.fx_rate ?? 1, net = r2(inv.net * fx), treat = (V[inv.vendor_id] || {}).vat_treatment || "";
      if (inv.vat) {
        const b = byRate[inv.vat_rate] ||= { rate: inv.vat_rate, net: 0, vat: 0, count: 0 };
        b.net = r2(b.net + net); b.vat = r2(b.vat + r2(inv.vat * fx)); b.count++;
      } else {
        const kind = inv.relevant_contract ? "rct" : treat.startsWith("Reverse charge") ? "eu" : null;
        if (kind) rc[kind] = r2(rc[kind] + Math.floor((Math.round(inv.net * 100) * Math.round(RC_RATE[kind] * 1000) + 500) / 1000) / 100 * fx);
        if (treat.startsWith("Reverse charge (EU goods")) e2 = r2(e2 + net);
        else if (treat.startsWith("Reverse charge")) es2 = r2(es2 + net);
      }
    }
    const rates = Object.values(byRate).sort((a, b) => b.rate - a.rate), input = r2(rates.reduce((s, b) => s + b.vat, 0)), rcTotal = r2(rc.eu + rc.rct);
    return { period: per, period_label: monthLabel(per), vat_period: `${monthLabel(per).slice(0, -5)} and ${monthLabel(nextMonth(per))} (bi-monthly), ${monthLabel(per)} to date`,
      by_rate: rates, input_vat: input, reverse_charge: { eu: rc.eu, rct: rc.rct, total: rcTotal }, t1: rcTotal, t2: r2(input + rcTotal), e2, es2, invoices: count, held, held_vat: r2(held.reduce((s, h) => s + h.vat, 0)) };
  }
  function retentionPct(data, inv) {
    const po = data.purchase_orders.find(p => p.po_number === inv.po_number), lines = new Set(inv.lines.map(x => x.line));
    return ((po || {}).lines || []).filter(ln => lines.has(ln.line)).reduce((m, ln) => Math.max(m, ln.retention_pct || 0), 0);
  }
  function retentions(data, p = null) {
    const out = [], run = Object.fromEntries(((p || {}).included || []).map(x => [x.invoice_id, x]));
    for (const po of data.purchase_orders) for (const ln of po.lines) {
      const pct = ln.retention_pct; if (!pct) continue;
      const invs = data.invoices.filter(i => i.po_number === po.po_number && i.status !== "Rejected" && i.lines.some(x => x.line === ln.line)), paid = invs.filter(i => i.status === "Paid");
      const held = r2(paid.reduce((s, i) => s + r2(i.net * (i.fx_rate ?? 1) * pct), 0)), now = r2(invs.filter(i => run[i.invoice_id]).reduce((s, i) => s + (run[i.invoice_id].retention || 0), 0));
      const contract = r2(ln.qty * ln.unit_price);
      out.push({ po_number: po.po_number, vendor_id: po.vendor_id, line: ln.line, description: ln.description, pct, contract, invoiced: r2(invs.reduce((s, i) => s + i.net, 0)),
        stages: invs.map(i => ({ invoice_id: i.invoice_id, invoice_number: i.invoice_number, period: i.service_period || "", net: i.net, retention: r2(i.net * pct), status: i.status === "Paid" ? "Paid" : run[i.invoice_id] ? "In this run" : "Open" })),
        held, this_run: now, total_held: r2(held + now), full: r2(contract * pct), release_completion: r2(contract * pct / 2),
        release_terms: ln.retention_terms || "Half at practical completion, half after the defects liability period", account: GL_RETENTION });
    }
    return out;
  }
  function creditChase(data, cfg = config) {
    const today = data.company.as_of.slice(0, 10), V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])), inv = Object.fromEntries(data.invoices.map(i => [i.invoice_id, i]));
    const order = { "Chase due": 0, "Awaiting credit note": 1, Received: 2 };
    return (data.credit_requests || []).map(q => {
      const i = inv[q.invoice_id] || {};
      const cn = (data.credit_notes || []).find(n => n.vendor_id === q.vendor_id && n.date >= q.requested_on && (n.invoice_id === q.invoice_id || (n.reference && n.reference === i.invoice_number)));
      const age = days(q.requested_on, today), state = cn ? "Received" : age >= cfg.CREDIT_CHASE_DAYS ? "Chase due" : "Awaiting credit note", v = V[q.vendor_id] || {};
      const draft = cn ? "" : `Subject: Credit note outstanding for invoice ${i.invoice_number || q.invoice_id}\n\nDear ${v.name || ""} accounts team,\n\nOn ${fd(q.requested_on)} we asked for a credit note of ${eur(q.amount)} against invoice ${i.invoice_number || ""} (${q.reason.toLowerCase()}). We have not received it yet. Please issue the credit note quoting the invoice number, or tell us if you disagree.\n\nKind regards,\nAccounts Payable, ${data.company.name}`;
      return { ...q, state, age, chase_on: addDays(q.requested_on, +cfg.CREDIT_CHASE_DAYS), credit_id: cn ? cn.credit_id : "", credit_date: cn ? cn.date : "", draft };
    }).sort((a, b) => order[a.state] - order[b.state] || (a.requested_on < b.requested_on ? -1 : a.requested_on > b.requested_on ? 1 : 0));
  }
  const UPSTREAM = {
    QTY_VARIANCE: "Goods receipts posted late. Agree with the warehouse that receipts are posted within one working day of delivery.",
    NO_RECEIPT: "Goods receipts or service entries missing. Remind requesters to confirm services when the work is done.",
    PRICE_VARIANCE: "PO prices out of date. Buyers to update PO prices when contract prices change.",
    DUPLICATE: "Suppliers send copies and reminders. Ask suppliers to send invoices once, through PEPPOL or the AP mailbox only.",
    NO_PO: "Purchases made without a PO. Enforce the no PO, no pay policy with budget holders.",
    VENDOR_MISMATCH: "Invoices quote the wrong PO. Ask suppliers to quote the PO number from the order.",
    PAYMENT_TERMS: "Supplier invoice templates show old terms. Ask suppliers to correct their templates." };
  function exceptionPareto(data, rows) {
    const vend = Object.fromEntries(data.invoices.map(i => [i.invoice_id, i.vendor_id]));
    for (const x of data.vendor_changes || []) vend[x.change_id] = x.vendor_id;
    const items = (data.decision_history || []).map(h => [h.code, vend[h.item_id], h.decided_on.slice(0, 7)]).concat(rows.filter(r => r.findings.length).map(r => [r.findings[0].code, r.record.vendor_id, "open"]));
    const total = items.length;
    const rank = (key, label) => {
      const cnt = {};
      for (const it of items) { const k = key(it); if (k) cnt[k] = (cnt[k] || 0) + 1; }
      let cum = 0;
      return Object.entries(cnt).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([k, n]) => { cum += n; return { key: k, label: label(k), count: n, share: Math.round(n / total * 1e4) / 1e4, cumulative: Math.round(cum / total * 1e4) / 1e4 }; });
    };
    const V = Object.fromEntries(data.vendors.map(v => [v.vendor_id, v.name]));
    const causes = rank(it => it[0], k => FINDING_LABELS[k] || k);
    for (const x of causes) x.upstream = UPSTREAM[x.key] || "";
    let top = causes.filter(x => x.cumulative <= 0.8); if (!top.length) top = causes.slice(0, 1);
    return { total, by_cause: causes, by_supplier: rank(it => it[1], k => V[k] || k).slice(0, 10), vital_few: top.length, vital_share: top.length ? top[top.length - 1].cumulative : 0 };
  }
  function supplierRisk(data, rows, cfg = config) {
    const today = data.company.as_of.slice(0, 10), watch = (data.watchlist || {}).entries || [], byV = {};
    for (const r of rows) { const vid = r.record.vendor_id; if (vid) (byV[vid] ||= []).push(...r.findings); }
    const RULES = [["VOP_NO_MATCH", 20, "Verification of Payee: no match"], ["VOP_CLOSE", 10, "Verification of Payee: close match"], ["BANK_MISMATCH", 25, "Invoice quoted a bank account not on file"],
      ["VIES_INVALID", 15, "VAT number not valid on VIES"], ["NO_BANK_LETTER", 10, "No bank letter on file"], ["DORMANT_SUPPLIER", 20, `Dormant for ${+cfg.DORMANT_MONTHS} months or more`],
      ["DUPLICATE_VENDOR", 15, "Second supplier record with the same VAT number"], ["QUERY_SENDER", 20, "Query from an address not on file"], ["SPOOFED_SENDER", 25, "Payment request impersonating the supplier"],
      ["QUERY_BANK_CHANGE", 20, "Bank change requested by email"], ["DUPLICATE", 5, "Duplicate invoice submitted"]];
    return data.vendors.map(v => {
      let pts = 0; const why = [], add = (n, t) => { pts += n; why.push({ points: n, reason: t }); };
      const sc = watch.reduce((m, e) => Math.max(m, similarity(v.name, e.name)), 0);
      if (sc >= cfg.SCREEN_THRESHOLD) add(40, `Watch list name match of ${g(sc)}%`);
      if (v.bank_last_changed && days(v.bank_last_changed, today) >= 0 && days(v.bank_last_changed, today) <= 90) add(15, `Bank details changed on ${fd(v.bank_last_changed)}`);
      const fs = byV[v.vendor_id] || [], codes = new Set(fs.map(f => f.code));
      for (const [code, n, t] of RULES) if (codes.has(code)) add(n, t);
      const crit = fs.filter(f => f.severity === "critical").length;
      if (crit) add(Math.min(10 * crit, 20), `${crit} critical ${crit === 1 ? "finding" : "findings"} open`);
      const score = Math.min(pts, 100);
      return { vendor_id: v.vendor_id, name: v.name, score, band: score >= 50 ? "High" : score >= 20 ? "Medium" : "Low", factors: why, open_findings: fs.length };
    }).sort((a, b) => b.score - a.score || (a.vendor_id < b.vendor_id ? -1 : 1));
  }

  window.APEngine = Object.freeze({ cutoff, vatReport, retentions, creditChase, exceptionPareto, supplierRisk, postingPeriod, monthLabel, toleranceGroup, GL_ACCRUALS, GL_RETENTION, BASELINES, baseline, LIFECYCLE, lifecycle, poConsumption, debitBalances, fxRealised, agentAccuracy, delegationFor, months, GL, Engine, runAll, triage, proposal, position, effect, scanInjection, mergeReceipts, creditMatch, units, posting, config, DEFAULTS, CHECK_LABELS, FINDING_LABELS, BLOCK_REASONS,
    RECOMMENDATION, RECOMMENDATIONS, RELEASE, REJECT, ROUTES, RANK, AGEING, SUPPLIER_SAFE, eur, money, fd, payMethod, remittance, paymentPractices, teamKpis, grir, earlyOffers, recoveries, icPosition, paymentFile, CAPTURE_FIELDS, addDays, days, similarity, ibanValid, bicValid, ge, twoWay });
})();
