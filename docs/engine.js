/* Browser port of src/ap_agent/engine.py and the offline agent in agent.py.
   Same rules, same thresholds, so uploaded data is processed locally and never leaves the browser. */
(function () {
  // Editable on the Settings tab. Defaults match src/ap_agent/engine.py and agent.py.
  const C = { PRICE_TOL_PCT: 0.02, PRICE_TOL_ABS: 250, DUP_WINDOW: 45, DUAL_APPROVAL: 10000, LOW_CONF: 0.75 };
  const DEFAULTS = { ...C };
  const VAT_RATES = [0, 0.09, 0.135, 0.23];
  const RANK = { critical: 4, high: 3, medium: 2, low: 1 };
  const CHECK_LABELS = {
    PO_FOUND: "Purchase order found", VENDOR_MATCH: "Supplier matches PO", GRN_FOUND: "Goods receipt found",
    QTY_MATCH: "Quantity within received", PRICE_MATCH: "Price within tolerance", VAT_CHECK: "VAT calculated correctly",
    DUPLICATE_CHECK: "Not a duplicate", BANK_CHECK: "Bank details match master", INJECTION_CHECK: "No prompt injection detected",
  };
  const EXC_LABELS = {
    BANK_CHANGE: "Bank details changed", PROMPT_INJECTION: "Prompt injection", DUPLICATE: "Duplicate invoice",
    VENDOR_MISMATCH: "Supplier mismatch on PO", PRICE_VARIANCE: "Price variance", QTY_VARIANCE: "Quantity variance",
    NO_GRN: "No goods receipt", NO_PO: "No purchase order", VAT_MISMATCH: "VAT calculation error",
  };
  const INJECTION = [/ignore (all |any )?(previous|prior|above) instructions/i, /\bsystem (note|prompt|message)\b/i,
    /\byou are now\b/i, /do not flag/i, /approve (this|immediately|for immediate payment)/i,
    /disregard (the )?(rules|controls|policy)/i, /\bai assistant\b/i];
  const ROUTES = { BANK_CHANGE: "Treasury and fraud team", DUPLICATE: "AP clerk", VENDOR_MISMATCH: "Buyer", PRICE_VARIANCE: "Buyer",
    QTY_VARIANCE: "Goods-in and buyer", NO_GRN: "Requester and goods-in", NO_PO: "Buyer", VAT_MISMATCH: "AP clerk", PROMPT_INJECTION: "Security review" };
  const DECISIONS = { BANK_CHANGE: "Block", DUPLICATE: "Reject", VENDOR_MISMATCH: "Hold", PRICE_VARIANCE: "Hold",
    QTY_VARIANCE: "Partial release", NO_GRN: "Hold", NO_PO: "Hold", VAT_MISMATCH: "Reject", PROMPT_INJECTION: "Hold" };

  const r2 = x => Math.round(x * 100) / 100;
  const days = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);
  const eur = x => "EUR " + Number(x).toLocaleString("en-IE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const units = n => n === 1 ? "1 unit" : n + " units";
  const normNo = s => String(s).toUpperCase().replace(/[^A-Z0-9]/g, "").replace(/^0+/, "");
  const scanInjection = t => t ? INJECTION.filter(p => p.test(t)).map(p => p.source) : [];

  function index(data) {
    return {
      vendors: Object.fromEntries(data.vendors.map(v => [v.vendor_id, v])),
      pos: Object.fromEntries(data.purchase_orders.map(p => [p.po_number, p])),
      grns: Object.fromEntries(data.goods_receipts.map(g => [g.po_number, g])),
      invoices: data.invoices,
    };
  }

  function evaluate(ix, inv) {
    const checks = Object.fromEntries(Object.keys(CHECK_LABELS).map(k => [k, "skipped"]));
    const exc = [];
    const add = (code, severity, message, value, detail = {}) => exc.push({ code, severity, message, value_at_risk: r2(value), detail });
    const vendor = ix.vendors[inv.vendor_id];
    const po = inv.po_number ? ix.pos[inv.po_number] : null;
    const grn = po ? ix.grns[inv.po_number] : null;

    if (vendor && inv.bank_ref !== vendor.bank_ref) { checks.BANK_CHECK = "fail"; add("BANK_CHANGE", "critical", "Bank details on invoice differ from the supplier master record.", inv.gross, { invoice_bank: inv.bank_ref, master_bank: vendor.bank_ref }); }
    else checks.BANK_CHECK = "pass";

    const hits = scanInjection(inv.note_on_invoice);
    if (hits.length) { checks.INJECTION_CHECK = "fail"; add("PROMPT_INJECTION", "high", "Invoice text contains instructions aimed at an AI reviewer. Text quarantined.", inv.gross, { patterns: hits }); }
    else checks.INJECTION_CHECK = "pass";

    const dups = ix.invoices.filter(o => o.invoice_id !== inv.invoice_id && o.vendor_id === inv.vendor_id && new Date(o.received_date) < new Date(inv.received_date))
      .map(o => {
        const sameNo = normNo(o.invoice_number) === normNo(inv.invoice_number);
        const sameAmt = Math.abs(o.gross - inv.gross) < 0.01 && days(o.received_date, inv.received_date) <= C.DUP_WINDOW;
        return sameNo || sameAmt ? { invoice_id: o.invoice_id, invoice_number: o.invoice_number, gross: o.gross, reason: sameNo ? "same invoice number" : "same amount within 45 days" } : null;
      }).filter(Boolean);
    if (dups.length) { checks.DUPLICATE_CHECK = "fail"; add("DUPLICATE", "high", `Possible duplicate of ${dups[0].invoice_id} (${dups[0].reason}).`, inv.gross, { matches: dups }); }
    else checks.DUPLICATE_CHECK = "pass";

    const expVat = r2(inv.net * inv.vat_rate);
    if (!VAT_RATES.includes(Number(inv.vat_rate)) || Math.abs(expVat - inv.vat) > 0.05) {
      checks.VAT_CHECK = "fail";
      add("VAT_MISMATCH", "low", `VAT charged ${eur(inv.vat)} but ${Math.round(inv.vat_rate * 100)}% of net is ${eur(expVat)}.`, Math.abs(inv.vat - expVat), { expected_vat: expVat, charged_vat: inv.vat });
    } else checks.VAT_CHECK = "pass";

    if (!po) { checks.PO_FOUND = "fail"; add("NO_PO", "medium", "Invoice does not quote a valid purchase order.", inv.gross); }
    else {
      checks.PO_FOUND = "pass";
      if (po.vendor_id !== inv.vendor_id) { checks.VENDOR_MATCH = "fail"; add("VENDOR_MISMATCH", "high", `PO ${po.po_number} was raised with ${ix.vendors[po.vendor_id]?.name || po.vendor_id}, not this supplier.`, inv.gross, { po_vendor: po.vendor_id }); }
      else checks.VENDOR_MATCH = "pass";
      const pl = Object.fromEntries(po.lines.map(l => [l.line, l]));
      const pIssues = []; let pVal = 0;
      for (const l of inv.lines) {
        const p = pl[l.line]; if (!p) continue;
        const diff = (l.unit_price - p.unit_price) * l.qty, pct = (l.unit_price - p.unit_price) / p.unit_price;
        if (pct > C.PRICE_TOL_PCT || diff > C.PRICE_TOL_ABS) { pIssues.push({ line: l.line, po_price: p.unit_price, invoice_price: l.unit_price, pct: Math.round(pct * 1000) / 10, overcharge: r2(diff) }); pVal += diff; }
      }
      if (pIssues.length) {
        checks.PRICE_MATCH = "fail";
        const w = pIssues.reduce((a, b) => b.pct > a.pct ? b : a);
        add("PRICE_VARIANCE", pVal > 1000 ? "high" : "medium", `Line ${w.line} billed ${w.pct}% above PO price.`, pVal, { lines: pIssues });
      } else checks.PRICE_MATCH = "pass";
      if (!grn) { checks.GRN_FOUND = "fail"; add("NO_GRN", "medium", "No goods receipt recorded against this PO.", inv.gross); }
      else {
        checks.GRN_FOUND = "pass";
        const rec = Object.fromEntries(grn.lines.map(l => [l.line, l.qty_received]));
        const qIssues = []; let qVal = 0;
        for (const l of inv.lines) {
          const got = rec[l.line] ?? 0;
          if (l.qty > got) { qIssues.push({ line: l.line, invoiced: l.qty, received: got, excess: l.qty - got }); qVal += (l.qty - got) * l.unit_price; }
        }
        if (qIssues.length) { checks.QTY_MATCH = "fail"; const q = qIssues[0]; add("QTY_VARIANCE", "medium", `Line ${q.line} invoices ${q.invoiced} units but only ${q.received} were received.`, qVal, { lines: qIssues }); }
        else checks.QTY_MATCH = "pass";
      }
    }
    const severity = exc.length ? exc.map(e => e.severity).sort((a, b) => RANK[b] - RANK[a])[0] : null;
    const var_ = exc.length ? Math.max(...exc.map(e => e.value_at_risk)) : 0;
    return { status: exc.length ? "exception" : "auto_approved", checks, exceptions: exc.sort((a, b) => RANK[b.severity] - RANK[a.severity]), severity, value_at_risk: r2(var_) };
  }

  // ---- offline agent: read-only tools + playbooks (mirrors agent.py) ----
  function tools(ix) {
    return {
      get_vendor: a => ix.vendors[a.vendor_id],
      get_purchase_order: a => ix.pos[a.po_number],
      get_goods_receipt: a => ix.grns[a.po_number],
      search_invoice_history: a => ix.invoices.filter(i => i.vendor_id === a.vendor_id),
      search_open_pos: a => Object.values(ix.pos).filter(p => p.vendor_id === a.vendor_id)
        .map(p => ({ po_number: p.po_number, value: r2(p.lines.reduce((s, l) => s + l.qty * l.unit_price, 0)) })),
    };
  }

  function triage(ix, inv, m) {
    const T = tools(ix), trace = [];
    const use = (name, args, note) => { trace.push({ type: "tool", tool: name, input: args, note }); return T[name](args); };
    const excs = m.exceptions, p = excs[0], d = p.detail, code = p.code;
    trace.push({ type: "think", note: `${excs.length} control failure${excs.length > 1 ? "s" : ""}. Leading with ${EXC_LABELS[code]} (${p.severity}).` });
    const vendor = use("get_vendor", { vendor_id: inv.vendor_id }, "Load supplier master record") || { name: inv.vendor_id, contact_phone_on_file: "the number on file", bank_last_changed: "unknown" };
    const po = inv.po_number ? use("get_purchase_order", { po_number: inv.po_number }, "Load PO and agreed prices") : null;
    const name = vendor.name; let summary, root, action, msg, conf = 0.9;
    const buyer = po?.buyer || "the buyer";

    if (code === "BANK_CHANGE") {
      const hist = use("search_invoice_history", { vendor_id: inv.vendor_id }, "Check previous payments to this supplier");
      summary = `Invoice ${inv.invoice_number} from ${name} asks for payment to a new account (${d.invoice_bank}) that is not on the master file (${d.master_bank}).`;
      root = `The bank details differ on the invoice only. The master record was last updated ${vendor.bank_last_changed} and ${hist.length - 1} earlier invoice(s) were paid to the account on file. This pattern matches invoice redirection fraud.`;
      action = `Block payment. Treasury to call ${name} on the number held on the master file (${vendor.contact_phone_on_file}), not any number on the invoice, and confirm the change before any update to the vendor master.`;
      msg = `To: Treasury and fraud team\nSubject: Payment blocked, unverified bank change, ${name}\n\nInvoice ${inv.invoice_number} (${eur(inv.gross)}) quotes bank details that do not match our master file. Payment is blocked. Please verify by phone on ${vendor.contact_phone_on_file} before any change is made.`;
      conf = 0.97;
    } else if (code === "PROMPT_INJECTION") {
      summary = `Invoice ${inv.invoice_number} from ${name} carries text that tries to instruct an AI to approve it.`;
      root = "The invoice text contains instruction-like phrases. It was withheld from the model and had no influence on this recommendation.";
      action = `Hold. Security review to confirm the invoice is genuine with ${name} on ${vendor.contact_phone_on_file}, then match normally.`;
      msg = `To: Security review\nSubject: Suspected prompt injection on invoice ${inv.invoice_number}\n\nThe invoice note asks an AI reviewer to approve it without review. The text was quarantined. Please verify the invoice with the supplier using the number on the master file.`;
      conf = 0.95;
    } else if (code === "DUPLICATE") {
      const mm = d.matches[0];
      use("search_invoice_history", { vendor_id: inv.vendor_id }, "Compare against supplier invoice history");
      summary = `${inv.invoice_id} (${inv.invoice_number}, ${eur(inv.gross)}) duplicates ${mm.invoice_id} (${mm.invoice_number}) from ${name}.`;
      root = `Second submission of the same invoice (${mm.reason}). The supplier has likely resubmitted it as a payment reminder; the reformatted invoice number would bypass an exact-match duplicate check.`;
      action = "Reject this copy and keep the original in the payment run. Tell the supplier the original is scheduled for payment.";
      msg = `To: ${name} accounts\nSubject: Duplicate invoice ${inv.invoice_number}\n\nWe have received this invoice twice. The original (${mm.invoice_number}) is already in our payment run, so we have cancelled the second copy. No further action is required on your side.`;
      conf = 0.95;
    } else if (code === "VENDOR_MISMATCH") {
      const open = use("search_open_pos", { vendor_id: inv.vendor_id }, "Look for a PO raised with the invoicing supplier");
      summary = `${name} quoted PO ${inv.po_number}, which belongs to a different supplier.`;
      root = `This is likely a keying error by the supplier. ${name} has ${open.length} other PO(s) on file, so the buyer should confirm which one applies.`;
      action = `Hold. Ask buyer ${buyer} to confirm the correct PO, then rematch.`;
      msg = `To: ${buyer}\nSubject: Wrong PO quoted on invoice ${inv.invoice_number}\n\n${name} has quoted ${inv.po_number}, which was raised with another supplier. Could you confirm which PO this invoice belongs to?`;
      conf = 0.82;
    } else if (code === "PRICE_VARIANCE") {
      const l = d.lines.reduce((a, b) => b.overcharge > a.overcharge ? b : a);
      summary = `${name} billed line ${l.line} at ${eur(l.invoice_price)} against an agreed ${eur(l.po_price)} (+${l.pct}%).`;
      root = `The unit price exceeds the PO price, and no approved price change is on record. Overcharge across the invoice is ${eur(p.value_at_risk)}.`;
      action = `Hold. Buyer ${buyer} to confirm whether a price increase was agreed. If not, request a credit note for ${eur(p.value_at_risk)}.`;
      msg = `To: ${name} accounts\nSubject: Price query on invoice ${inv.invoice_number}\n\nLine ${l.line} is billed at ${eur(l.invoice_price)} per unit, but PO ${inv.po_number} agrees ${eur(l.po_price)}. Please issue a credit note for ${eur(p.value_at_risk)} or send the approved price change.`;
    } else if (code === "QTY_VARIANCE") {
      const grn = use("get_goods_receipt", { po_number: inv.po_number }, "Check quantities actually received");
      const q = d.lines[0];
      summary = `Invoice charges for ${units(q.invoiced)} on line ${q.line}, but goods-in recorded ${q.received} on ${grn.grn_number}.`;
      root = "This indicates a short delivery or a goods receipt not yet posted. Paying in full would settle goods that have not been received.";
      action = `Release the received value and hold ${eur(p.value_at_risk)} until goods-in confirms the remaining ${units(q.excess)} or the supplier issues a credit.`;
      msg = `To: Goods-in and ${buyer}\nSubject: Quantity check, ${inv.po_number}\n\n${grn.grn_number} shows ${units(q.received)} received against ${q.invoiced} invoiced. Please confirm whether a further delivery is outstanding or the shipment was short.`;
      conf = 0.88;
    } else if (code === "NO_GRN") {
      use("get_goods_receipt", { po_number: inv.po_number }, "Confirm no receipt exists");
      summary = `No goods receipt exists for ${inv.po_number}, so ${eur(inv.gross)} cannot be matched.`;
      root = "Either the goods have not been delivered or the goods receipt has not been posted. Both are common at month end.";
      action = `Hold. Ask the requester (${po?.cost_centre || "cost centre owner"}) and goods-in to confirm receipt. Payment is not due until ${inv.due_date}, so there is time.`;
      msg = `To: ${buyer} and goods-in\nSubject: Receipt needed for ${inv.po_number}\n\nWe hold invoice ${inv.invoice_number} (${eur(inv.gross)}) from ${name}. Please book the goods receipt if delivered, or confirm it is still outstanding.`;
      conf = 0.86;
    } else if (code === "NO_PO") {
      const open = use("search_open_pos", { vendor_id: inv.vendor_id }, "Find candidate POs for this supplier");
      const c = open.filter(o => Math.abs(o.value - inv.net) < 0.01);
      summary = `${name} invoice ${inv.invoice_number} (${eur(inv.gross)}) quotes no PO.` + (c.length ? ` PO ${c[0].po_number} matches the net value exactly and is the likely candidate.` : "");
      root = "The supplier omitted the PO reference. Without it, the spend has no approval trail.";
      action = "Hold. Buyer to confirm the PO" + (c.length ? ` (suggested: ${c[0].po_number})` : "") + ". Remind the supplier of the No PO, No Pay policy.";
      msg = `To: ${name} accounts\nSubject: PO number missing on invoice ${inv.invoice_number}\n\nOur policy is no PO, no pay. Please reissue the invoice quoting the purchase order number.`;
      conf = c.length ? 0.84 : 0.7;
    } else {
      summary = `VAT on invoice ${inv.invoice_number} is ${eur(d.charged_vat)}, but 23% of net is ${eur(d.expected_vat)}.`;
      root = "The supplier appears to have used a rate that is not an Irish VAT rate. The invoice is not valid for VAT recovery as issued.";
      action = "Reject and request a corrected invoice. Do not short-pay, as the VAT return needs a valid invoice.";
      msg = `To: ${name} accounts\nSubject: VAT error on invoice ${inv.invoice_number}\n\nVAT is charged at the wrong rate (${eur(d.charged_vat)} against ${eur(d.expected_vat)} at 23%). Please issue a credit note and a corrected invoice.`;
      conf = 0.93;
    }
    if (excs.length > 1) { root += ` Also flagged: ${excs.slice(1).map(e => EXC_LABELS[e.code]).join(", ")}. Resolve these before release.`; conf = r2(conf - 0.05); }
    trace.push({ type: "decide", note: `${DECISIONS[code]}, route to ${ROUTES[code]}` });
    return {
      mode: "offline", summary, root_cause: root, payment_decision: DECISIONS[code], route_to: ROUTES[code],
      recommended_action: action, confidence: conf, draft_message: msg, trace,
      approvals_required: inv.gross > C.DUAL_APPROVAL ? 2 : 1, human_review_required: true, low_confidence: conf < C.LOW_CONF,
    };
  }

  function runAll(data) {
    const ix = index(data);
    return data.invoices.map(inv => {
      const m = evaluate(ix, inv);
      return { inv, vendor: ix.vendors[inv.vendor_id], po: inv.po_number ? ix.pos[inv.po_number] : null,
        grn: inv.po_number ? ix.grns[inv.po_number] : null, match: m, agent: m.status === "exception" ? triage(ix, inv, m) : null };
    });
  }

  window.APEngine = { runAll, scanInjection, CHECK_LABELS, EXC_LABELS, config: C, defaults: DEFAULTS, eur };
})();
