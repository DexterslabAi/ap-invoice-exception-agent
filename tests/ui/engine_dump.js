/* Runs docs/engine.js in Node on a data set read from stdin and prints the results as JSON (used by tests/test_parity.py). */
const fs = require("fs"), path = require("path"), vm = require("vm");
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../../docs/engine.js"), "utf8"), ctx);
const data = JSON.parse(fs.readFileSync(0, "utf8"));
const X = ctx.window.APEngine, rows = X.runAll(data);
const strip = r => ({ item_id: r.item_id, kind: r.kind, checks: r.checks, severity: r.severity, impact: r.impact,
  findings: r.findings.map(f => ({ code: f.code, severity: f.severity, message: f.message, value: f.value })), agent: r.agent || null });
process.stdout.write(JSON.stringify({ rows: rows.map(strip), proposal: X.proposal(data, rows), position: X.position(data, rows),
  edited: X.proposal(data, rows, { "INV-4171": "Reissue payment" }, { invoices: { "INV-4086": "Supplier query open" }, vendors: { "V-1004": "Statement dispute" } }, { "INV-4060": "Paid to the wrong account" }),
  batch4: (() => { const o = X.earlyOffers(data, rows), p = X.proposal(data, rows, {}, {}, {}, o.slice(0, 2).map(x => x.invoice_id), ["RC-001"]);
    return { offers: o, recoveries: X.recoveries(data), ic: X.icPosition(data), proposal: p, file: X.paymentFile(data, p), tampered: X.paymentFile(data, p, true) }; })(),
  practices: X.paymentPractices(data), kpis: X.teamKpis(data, rows), grir: X.grir(data), postings: data.invoices.map(i => X.posting(data, i)),
  lifecycle: X.lifecycle(rows, X.proposal(data, rows), { "INV-4226": "Hold for PO amendment" }), pos: X.poConsumption(data), debits: X.debitBalances(data), fx: X.fxRealised(data), accuracy: X.agentAccuracy(data),
  audit311: { cutoff: X.cutoff(data), vat: X.vatReport(data, rows), retentions: X.retentions(data, X.proposal(data, rows)), chase: X.creditChase(data), pareto: X.exceptionPareto(data, rows), risk: X.supplierRisk(data, rows) },
  baselines: Object.fromEntries(X.BASELINES.map(m => { const d = JSON.parse(JSON.stringify(data)); X.Engine(d, { ...X.DEFAULTS, BASELINE_DATE: m });
    return [m, Object.fromEntries(d.invoices.map(i => [i.invoice_id, i.due_date]))]; })),
  remittances: (() => { const p = X.proposal(data, rows); return [...new Set(p.included.map(x => x.vendor_id))].map(v => X.remittance(data, { run_id: p.run_id, run_date: p.run_date, items: p.included }, v, p.credits, p.prepayments)); })() }));
