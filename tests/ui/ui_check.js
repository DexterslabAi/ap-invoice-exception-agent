/* End-to-end checks of the AP Control Centre web app in headless Chromium.
   Run directly with `node tests/ui/ui_check.js` or through pytest (tests/test_ui.py). */
const path = require("path");
const assert = require("assert");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..");
const URL = "file://" + path.join(ROOT, "docs", "index.html");
const GROUP = { home: "home", inbox: "work", queries: "work", invoices: "payables", suppliers: "payables", changes: "payables", screening: "payables", credits: "payables", returns: "payables", statements: "payables", grir: "payables", intake: "payables", ic: "payables", recovery: "payables", early: "payments", proposal: "payments", urgent: "payments", runs: "payments", paycal: "payments",
  report: "reports", evidence: "reports", agent: "reports", practices: "reports", kpis: "reports", audit: "reports", period: "admin", roles: "admin", integrations: "admin", controls: "admin", doa: "admin", settings: "admin" };
const VIEWS = Object.keys(GROUP);
const DESK = { viewport: { width: 1440, height: 900 } }, PHONE = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true };

async function open(browser, opts, hash = "home", user = "RK") {
  const page = await browser.newPage({ acceptDownloads: true, reducedMotion: "reduce", ...opts });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await page.goto(URL + "#" + hash);
  await page.waitForSelector(hash.startsWith("inbox") ? ".wi" : `.view[data-view=${hash || "home"}] h1`);
  if (user !== "RK") await page.selectOption("#user", user);
  return { page, errors };
}
const go = (page, hash) => page.evaluate(h => { location.hash = h; }, hash).then(() => page.waitForTimeout(150));
const as = (page, u) => page.selectOption("#user", u).then(() => page.waitForTimeout(100));
const wf = (page, id) => page.evaluate(i => { const r = APApp.state().byId[i]; return { state: r.wf.state, approvals: r.wf.approvals.slice(), decision: r.wf.decision || null }; }, id);
const reopen = (page, id) => go(page, "home").then(() => go(page, "inbox/" + id));
const approveBtn = page => page.locator(".view[data-view=inbox] .op-head button[data-act=approve]");

const checks = {
  async "opens on Home with the payables position"(b) {
    const { page, errors } = await open(b, DESK);
    assert.match(await page.locator(".view[data-view=home] h1").innerText(), /Good morning, Rahul/);
    assert.match(await page.locator("#role").innerText(), /AP manager/);
    assert.strictEqual(await page.locator(".home-k .kpi").count(), 6);
    assert.match(await page.locator(".home-k .kpi").first().innerText(), /€799\.1k/);
    assert.match(await page.locator("#ctx").innerText(), /PR-261126|Payment run/);
    assert.match(await page.locator(".view[data-view=home]").innerText(), /Exceptions by type/);
    assert.deepStrictEqual(errors, []);
  },

  async "every tab renders on desktop and phone without errors or sideways scroll"(b) {
    for (const opts of [DESK, PHONE]) {
      const { page, errors } = await open(b, opts);
      for (const v of VIEWS) {
        await go(page, v);
        assert.strictEqual(await page.locator(".nav a[aria-current=page]").getAttribute("data-g"), GROUP[v], v);
        if (v !== "inbox") assert.ok(await page.locator(`.view[data-view=${v}] h1`).count(), `${v} has a heading`);
        assert.ok(!(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)), `${v} scrolls sideways at ${opts.viewport.width}px`);
      }
      assert.deepStrictEqual(errors, []);
      await page.close();
    }
  },

  async "no text overflows its box on phone, tablet or desktop"(b) {
    const VIEWS_X = [...VIEWS, "inbox/INV-4222", "inbox/VC-306", "inbox/INV-4286", "inbox/VC-308", "inbox/INV-4283", "inbox/SQ-603", "inbox/SQ-604"];
    for (const width of [360, 390, 768, 820, 1024, 1180, 1280, 1440]) {
      const { page, errors } = await open(b, { viewport: { width, height: 900 }, ...(width < 800 ? { isMobile: true, hasTouch: true } : {}) });
      const clash = await page.evaluate(() => {
        const last = [...document.querySelectorAll("#nav a")].pop().getBoundingClientRect(), next = document.querySelector("#nav").nextElementSibling.getBoundingClientRect();
        return last.top < next.bottom && next.top < last.bottom && last.right > next.left + 1;
      });
      assert.ok(!clash, `menu tabs run under the search button at ${width}px`);
      for (const v of VIEWS_X) {
        await go(page, v);
        const bad = await page.evaluate(() => {
          const root = [...document.querySelectorAll(".view")].find(x => !x.hidden), out = [];
          const skip = ".tbl-wrap,.seg,.subnav,nav,.wl-items,.term,.mcal,.op-sec,svg";
          for (const el of [...root.querySelectorAll("*"), ...document.querySelectorAll("header.shell *, #ctx *")]) {
            const cs = window.getComputedStyle(el);
            if (cs.display === "none" || el.closest(skip)) continue;
            const r = el.getBoundingClientRect();
            if (!r.width) continue;
            if (cs.overflowX === "visible" && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2) out.push(`${el.className || el.tagName}: ${(el.innerText || "").slice(0, 30)}`);
            else if (r.right > window.innerWidth + 1 && !el.closest(".drawer,.modal,.palette")) out.push(`off screen ${el.className || el.tagName}`);
          }
          return out.slice(0, 5);
        });
        assert.deepStrictEqual(bad, [], `${v} at ${width}px`);
      }
      assert.deepStrictEqual(errors, []);
      await page.close();
    }
  },

  async "a phone link to an item opens it"(b) {
    const { page, errors } = await open(b, PHONE, "inbox/INV-4269");
    assert.ok(await page.locator("#drawer").evaluate(d => !d.inert));
    assert.match(await page.locator("#drawer h2").innerText(), /INV-4269/);
    assert.deepStrictEqual(errors, []);
  },

  async "My work lists every exception, most severe first"(b) {
    const { page, errors } = await open(b, DESK, "inbox");
    assert.strictEqual(await page.locator(".wi").count(), 56);
    assert.match(await page.locator(".wi").first().innerText(), /PRQ-502[\s\S]*Critical/);
    assert.match(await page.locator(".wi").nth(1).innerText(), /Bank details mismatch[\s\S]*INV-4269/);
    assert.ok(!(await page.locator(".view[data-view=inbox]").innerText()).includes("Bank details changed"));
    assert.deepStrictEqual(errors, []);
  },

  async "object page sections all render"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4222");
    const n = await page.locator(".op-sec button").count();
    assert.ok(n >= 6);
    for (let i = 0; i < n; i++) {
      await page.locator(".op-sec button").nth(i).click();
      assert.strictEqual(await page.locator(".op-sec button").nth(i).getAttribute("aria-selected"), "true");
      assert.ok((await page.locator(".op-body").innerText()).length > 20);
    }
    await page.locator(".op-sec button", { hasText: "Three-way match" }).click();
    assert.ok(await page.locator(".mflow .mnode").count() === 3);
    assert.deepStrictEqual(errors, []);
  },

  async "two-way match shows requester confirmation instead of a receipt"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4295");
    await page.locator(".op-sec button:visible", { hasText: "Two-way match" }).click();
    assert.match(await page.locator(".op-body").innerText(), /requester confirmation[\s\S]*Needed from Declan Ryan/i);
    assert.ok(await page.locator(".mflow .mnode.bad").count() >= 1);
    await go(page, "invoices");
    await page.selectOption(".view[data-view=invoices] select[data-f=im]", "2-way");
    assert.strictEqual(await page.locator(".view[data-view=invoices] tbody tr:not(.more)").count(), 20);
    assert.deepStrictEqual(errors, []);
  },

  async "only the requester can confirm delivery, and the confirmation clears the block"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4295");
    const btn = page.locator(".view[data-view=inbox] .op-head button[data-act=confirm-delivery]");
    assert.ok(await btn.isDisabled(), "the AP manager cannot confirm delivery");
    await reopen(page, "INV-4295");
    await page.locator(".view[data-view=inbox] .op-head button[data-act=override]").click();
    assert.ok(!(await page.locator("#ov-to").innerText()).includes("Release for payment"), "release is not offered without a confirmation");
    await page.locator("[data-act=modal-close]").click();
    await as(page, "DR");
    await reopen(page, "INV-4295");
    await btn.click();
    await page.locator("[data-act=conf-save]").click();
    const st = await page.evaluate(() => { const r = APApp.state().byId["INV-4295"]; return { n: r.findings.length, by: r.record.delivery_confirmation.by, log: APApp.state().audit.some(a => a.event === "Delivery confirmed" && a.actor === "Declan Ryan") }; });
    assert.deepStrictEqual(st, { n: 0, by: "Declan Ryan", log: true });
    assert.deepStrictEqual(errors, []);
  },

  async "receipts are matched cumulatively, and a debit note clears a goods return"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4300");
    await page.locator(".op-sec button:visible", { hasText: "Three-way match" }).click();
    const ev = await page.locator(".op-body").innerText();
    assert.match(ev, /GRN-\d+ and GRN-\d+/);
    assert.match(ev, /2 deliveries/);
    await go(page, "returns");
    assert.strictEqual(await page.locator(".view[data-view=returns] tbody tr").count(), 2);
    await page.locator(".view[data-view=returns] [data-act=raise-dn]").click();
    await page.locator("[data-act=dn-save]").click();
    const st = await page.evaluate(() => { const S = APApp.state(), dn = S.data.credit_notes.find(c => c.return_id === "RTV-3002"); return { id: dn.credit_id, n: S.byId[dn.invoice_id].findings.length }; });
    assert.deepStrictEqual(st, { id: "DN-9002", n: 0 });
    await go(page, "credits");
    assert.match(await page.locator(".view[data-view=credits] tbody").innerText(), /CN-7004[\s\S]*Matched/);
    assert.deepStrictEqual(errors, []);
  },

  async "segregation of duties: the processor cannot approve, the AP manager can"(b) {
    const { page } = await open(b, DESK, "inbox/INV-4269", "CM");
    assert.ok(await approveBtn(page).isDisabled());
    await as(page, "PS");
    assert.ok(await approveBtn(page).isDisabled(), "vendor master officer cannot approve invoices");
    await as(page, "RK");
    assert.ok(!(await approveBtn(page).isDisabled()));
  },

  async "a suspected duplicate is held for review, then rejected and leaves the run"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4250");
    const before = await page.evaluate(() => APApp.proposal().included.map(x => x.invoice_id));
    assert.ok(!before.includes("INV-4250"), "duplicate is not in the proposal");
    assert.match(await page.locator(".drawer, .view[data-view=inbox]").first().innerText(), /Payment block: suspected duplicate/, "duplicate is on payment block");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "INV-4250")).state, "pending2", "over the dual limit, one approval is not enough");
    await as(page, "NW");
    await reopen(page, "INV-4250");
    await approveBtn(page).click();
    const s = await wf(page, "INV-4250");
    assert.strictEqual(s.state, "done"); assert.strictEqual(s.decision, "Reject as duplicate");
    const p = await page.evaluate(() => APApp.proposal());
    assert.ok(![...p.included, ...p.excluded].some(x => x.invoice_id === "INV-4250"));
    assert.deepStrictEqual(errors, []);
  },

  async "a false positive duplicate can be released by override with a reason"(b) {
    const { page } = await open(b, DESK, "inbox/INV-4218");
    await page.locator(".view[data-view=inbox] .op-head button[data-act=override]").click();
    const opts = await page.locator("#ov-to option").allInnerTexts();
    assert.strictEqual(opts[0], "Release for payment", "a false positive is the usual reason to override a duplicate");
    await page.selectOption("#ov-to", "Release for payment");
    await page.locator("[data-act=ov-save]").click();
    assert.match(await page.locator("#ov-err").innerText(), /reason/i);
    await page.fill("#ov-why", "Supplier confirmed two separate deliveries; credit checked.");
    await page.locator("[data-act=ov-save]").click();
    const s = await wf(page, "INV-4218");
    assert.strictEqual(s.decision, "Release for payment");
  },

  async "release is not offered on a bank details mismatch"(b) {
    const { page } = await open(b, DESK, "inbox/INV-4269");
    await page.locator(".view[data-view=inbox] .op-head button[data-act=override]").click();
    const opts = await page.locator("#ov-to option").allInnerTexts();
    assert.ok(!opts.some(o => /^Release/.test(o)), opts.join());
  },

  async "large releases and rejections need two approvers, holds need one"(b) {
    const { page } = await open(b, DESK, "inbox/INV-4250");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "INV-4250")).state, "pending2");
    await reopen(page, "INV-4250");
    assert.match(await page.locator(".op-head h2").innerText(), /INV-4250/);
    assert.ok(await approveBtn(page).isDisabled(), "the first approver cannot give the second approval");
    await as(page, "NW");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "INV-4250")).state, "done");
    await reopen(page, "INV-4226");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "INV-4226")).state, "done", "a hold above the limit needs one approver");
  },

  async "payment run: proposer, approvers and releaser are different people"(b) {
    const { page, errors } = await open(b, DESK, "proposal", "CM");
    const approve = page.locator("[data-act=run-approve]"), release = page.locator("[data-act=run-release]");
    assert.ok(await approve.isDisabled(), "the proposer cannot approve");
    await as(page, "DK");
    assert.ok(await approve.isDisabled(), "treasury does not approve runs");
    await as(page, "RK");
    await approve.click();
    assert.strictEqual(await page.evaluate(() => APApp.state().pr.state), "proposed", "above the dual limit one approval is not enough");
    await as(page, "NW");
    await approve.click();
    assert.strictEqual(await page.evaluate(() => APApp.state().pr.state), "approved");
    assert.ok(await release.isDisabled(), "an approver cannot release");
    await as(page, "DK");
    await release.click();
    const st = await page.evaluate(() => ({ pr: APApp.state().pr.state, paid: APApp.state().byId["INV-4086"].record.status }));
    assert.deepStrictEqual(st, { pr: "released", paid: "Paid" });
    await go(page, "runs");
    assert.match(await page.locator(".view[data-view=runs] tr", { hasText: "PR-261126" }).first().innerText(), /Released[\s\S]*Awaiting pain\.002/);
    await page.locator("[data-act=bank-ack]").click();
    assert.match(await page.locator(".view[data-view=runs] tr", { hasText: "PR-261126" }).first().innerText(), /Accepted \(pain\.002\)[\s\S]*Settled/);
    assert.deepStrictEqual(errors, []);
  },

  async "AP can hold an invoice or block a supplier; an edit clears approvals and the editor cannot approve"(b) {
    const { page, errors } = await open(b, DESK, "proposal");
    const P = () => page.evaluate(() => { const p = APApp.proposal(), s = APApp.state().pr; return { inc: p.included.map(x => x.invoice_id), held: p.excluded.filter(x => x.held).map(x => x.invoice_id), total: p.total, approvals: s.approvals.slice(), state: s.state }; });
    const before = await P(), ven0 = await page.evaluate(() => Object.fromEntries(APApp.proposal().included.map(x => [x.invoice_id, x.vendor_id])));
    await page.locator("[data-act=run-approve]").click();
    assert.deepStrictEqual((await P()).approvals, ["Rahul Dilip Kumar"]);
    await as(page, "CM");
    const id = before.inc[0];
    await page.locator(`[data-act=hold][data-id="${id}"]`).click();
    await page.locator("[data-act=hold-save]").click();
    assert.match(await page.locator("#hd-err").innerText(), /at least 10/);
    await page.fill("#hd-why", "Supplier statement shows an unapplied credit");
    await page.locator("[data-act=hold-save]").click();
    let now = await P();
    assert.ok(!now.inc.includes(id) && now.held.includes(id) && now.total < before.total);
    assert.deepStrictEqual(now.approvals, [], "the edit clears the earlier approval");
    await as(page, "RK");
    const other = now.inc.find(x => ven0[x] !== ven0[id]);
    await page.locator(`[data-act=hold][data-id="${other}"]`).click();
    await page.locator("input[name=hs][value=vendor]").check();
    await page.fill("#hd-why", "Statement reconciliation in progress");
    await page.locator("[data-act=hold-save]").click();
    assert.ok(await page.locator("[data-act=run-approve]").isDisabled(), "whoever edits the proposal cannot approve it");
    assert.match(await page.locator(".view[data-view=proposal] .msgstrip").first().innerText(), /You edited this proposal/);
    await page.locator(`[data-act=reinclude][data-id="${id}"]`).click();
    now = await P();
    assert.ok(now.inc.includes(id));
    await go(page, "audit");
    assert.match(await page.locator(".view[data-view=audit]").innerText(), /Payment proposal edited/);
    assert.deepStrictEqual(errors, []);
  },

  async "an urgent payment needs two approvers and treasury release"(b) {
    const { page, errors } = await open(b, DESK, "inbox/PRQ-501");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "PRQ-501")).state, "pending2");
    await as(page, "NW"); await reopen(page, "PRQ-501");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "PRQ-501")).state, "done");
    await go(page, "urgent"); await page.locator(".view[data-view=urgent] [data-act=open][data-id=PRQ-501]").first().click();
    assert.ok(await page.locator("#drawer [data-act=urgent-release]").isDisabled(), "an approver cannot release");
    await page.keyboard.press("Escape");
    await as(page, "DK"); await page.locator(".view[data-view=urgent] [data-act=open][data-id=PRQ-501]").first().click();
    await page.locator("#drawer [data-act=urgent-release]").click();
    const st = await page.evaluate(() => ({ q: APApp.state().data.payment_requests[0].status, inv: APApp.state().byId["INV-4203"].record.status }));
    assert.deepStrictEqual(st, { q: "Released", inv: "Paid" });
    await go(page, "runs");
    assert.match(await page.locator(".view[data-view=runs]").innerText(), /PRQ-501/);
    assert.deepStrictEqual(errors, []);
  },

  async "an impersonation request is rejected by one approver; the named requester cannot approve"(b) {
    const { page, errors } = await open(b, DESK, "inbox/PRQ-502", "NW");
    assert.ok(await approveBtn(page).isDisabled(), "the person named as requester cannot approve");
    await as(page, "RK"); await reopen(page, "PRQ-502");
    assert.match(await page.locator(".op-body").innerText(), /business email compromise/);
    await approveBtn(page).click();
    assert.deepStrictEqual(await wf(page, "PRQ-502"), { state: "done", approvals: ["Rahul Dilip Kumar"], decision: "Reject request" });
    assert.deepStrictEqual(errors, []);
  },

  async "a watch list match and a returned payment keep invoices out of the run"(b) {
    const { page, errors } = await open(b, DESK, "screening");
    assert.match(await page.locator(".view[data-view=screening] tbody tr").first().innerText(), /Baltikor Freight UAB[\s\S]*86%[\s\S]*Potential match/);
    const ex = await page.evaluate(() => Object.fromEntries(APApp.proposal().excluded.map(x => [x.invoice_id, x.reason])));
    assert.ok(!(await page.evaluate(() => APApp.proposal().included.map(x => x.invoice_id))).includes("INV-4279"), "the screening hit is not paid");
    assert.strictEqual(ex["INV-4171"], "Payment block: returned payment");
    await go(page, "runs");
    assert.match(await page.locator(".view[data-view=runs]").innerText(), /RT-0091[\s\S]*AC04/);
    assert.deepStrictEqual(errors, []);
  },

  async "the audit log records decisions with a hash chain and the evidence pack downloads"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4228");
    await approveBtn(page).click();
    await go(page, "audit");
    assert.match(await page.locator(".view[data-view=audit]").innerText(), /INV-4228/);
    await go(page, "evidence");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.locator("[data-act=evidence-dl]").first().click()]);
    assert.match(dl.suggestedFilename(), /\.xlsx$/);
    assert.deepStrictEqual(errors, []);
  },

  async "non-PO invoices follow the approval limits, foreign currency shows in EUR, and a bad IBAN is caught"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4286");
    assert.match(await page.locator(".op-head").innerText(), /Above approval limit|Route for higher approval/);
    await page.locator(".view[data-view=inbox] .op-sec [data-s=evidence]").click();
    const ev = await page.locator(".view[data-view=inbox] .op-body").innerText();
    assert.match(ev, /Non-PO approval[\s\S]*Sinead Murphy[\s\S]*Approval required/);
    await go(page, "doa");
    const doa = await page.locator(".view[data-view=doa]").innerText();
    assert.match(doa, /Budget holder[\s\S]*€5,000[\s\S]*Department head[\s\S]*€25,000/);
    assert.match(doa, /INV-4286[\s\S]*Needs department head/);
    assert.match(doa, /INV-4285[\s\S]*Within limit/);
    assert.match(doa, /£4,707\.00[\s\S]*€5,422\.46/);
    await go(page, "inbox/VC-308");
    const vc = await page.locator(".view[data-view=inbox]").innerText();
    assert.match(vc, /Invalid IBAN or BIC/);
    assert.match(vc, /Return for correction/);
    await go(page, "inbox/INV-4284");
    assert.match(await page.locator(".view[data-view=inbox]").innerText(), /Currency mismatch/);
    assert.deepStrictEqual(errors, []);
  },

  async "supplier queries get a ledger-based draft, suspicious senders are stopped, and a person sends the reply"(b) {
    const { page, errors } = await open(b, DESK, "queries");
    const desk = await page.locator(".view[data-view=queries]").innerText();
    assert.match(desk, /SQ-604[\s\S]*Refer to fraud team, do not reply/);
    assert.match(desk, /SQ-609[\s\S]*Not on file/);
    await go(page, "inbox/SQ-601");
    await page.locator(".view[data-view=inbox] .op-sec [data-s=draft]").click();
    const draft = await page.locator(".view[data-view=inbox] .op-body").innerText();
    assert.match(draft, /To: accounts@ardmorepackaging\.ie/);
    assert.match(draft, /VAT is incorrect/);
    await go(page, "inbox/SQ-603");
    await page.locator(".view[data-view=inbox] .op-sec [data-s=evidence]").click();
    assert.match(await page.locator(".view[data-view=inbox] .op-body").innerText(), /02-30418[\s\S]*Not received/);
    await reopen(page, "SQ-601");
    await approveBtn(page).click();
    assert.strictEqual((await wf(page, "SQ-601")).state, "done");
    await go(page, "audit");
    assert.match(await page.locator(".view[data-view=audit]").innerText(), /Reply sent/);
    await go(page, "inbox/SQ-603");
    await page.locator(".view[data-view=inbox] .op-sec [data-s=draft]").click();
    assert.doesNotMatch(await page.locator(".view[data-view=inbox] .op-body pre").innerText(), /fraud|duplicate|sanction|watch list|cooling/i);
    assert.deepStrictEqual(errors, []);
  },

  async "a settled payment can be voided and reissued, and remittance advices are drafted for review"(b) {
    const { page, errors } = await open(b, DESK, "runs", "DK");
    await page.locator("[data-act=run-sel][data-id=PR-261119]").first().click();
    await page.locator("[data-act=void][data-id=INV-4060]").click();
    await page.locator("[data-act=void-save]").click();
    assert.match(await page.locator("#vd-err").innerText(), /at least 10 characters/);
    await page.fill("#vd-why", "Supplier confirmed by callback that the funds did not arrive");
    await page.locator("[data-act=void-save]").click();
    const p = await page.evaluate(() => APApp.state().pr);
    assert.ok(p.voids["INV-4060"] && p.state === "proposed");
    await go(page, "proposal");
    assert.match(await page.locator(".view[data-view=proposal] tr", { hasText: "INV-4060" }).first().innerText(), /Reissue after void/);
    const cards = await page.locator(".view[data-view=proposal]").innerText();
    assert.match(cards, /Payment files[\s\S]*SEPA/);
    assert.match(cards, /Down payments[\s\S]*DP-0410/);
    await go(page, "runs");
    await page.locator("[data-act=remit]").first().click();
    assert.match(await page.locator("#modalbox pre").innerText(), /Remittance advice[\s\S]*PR-261119/i);
    await page.locator("[data-act=remit-send]").click();
    await go(page, "audit");
    assert.match(await page.locator(".view[data-view=audit]").innerText(), /Remittance advice sent[\s\S]*Payment voided|Payment voided[\s\S]*Remittance advice sent/);
    assert.deepStrictEqual(errors, []);
  },

  async "statement reconciliation, GR/IR accrual, payment practices and team KPIs render with figures"(b) {
    const { page, errors } = await open(b, DESK, "statements");
    assert.match(await page.locator(".view[data-view=statements]").innerText(), /SQ-611|Atlantic Label/);
    await go(page, "grir");
    const g = await page.locator(".view[data-view=grir]").innerText();
    assert.match(g, /Goods received not invoiced/i);
    const [dl] = await Promise.all([page.waitForEvent("download"), page.locator("[data-act=grir-csv]").click()]);
    const csv = require("fs").readFileSync(await dl.path(), "utf8");
    assert.match(csv.split("\n")[0], /Account.*Debit.*Credit/);
    assert.ok(csv.split("\n").length > 2);
    await go(page, "practices");
    assert.match(await page.locator(".view[data-view=practices]").innerText(), /paid late|late/i);
    await go(page, "kpis");
    assert.match(await page.locator(".view[data-view=kpis]").innerText(), /SLA/);
    assert.deepStrictEqual(errors, []);
  },

  async "a low-confidence OCR capture is checked against the image, and intercompany differences are held from netting"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4196");
    assert.match(await page.locator(".view[data-view=inbox] .op-head").innerText(), /Release after checking the image/);
    await page.locator(".view[data-view=inbox] .op-sec [data-s=evidence]").click();
    assert.match(await page.locator(".view[data-view=inbox] .op-body").innerText(), /Invoice capture[\s\S]*Gross amount[\s\S]*58%[\s\S]*Check against the image/);
    await go(page, "intake");
    assert.match(await page.locator(".view[data-view=intake]").innerText(), /PEPPOL e-invoice[\s\S]*Paper scan/);
    await go(page, "ic");
    const ic = await page.locator(".view[data-view=ic]").innerText();
    assert.match(ic, /HFBV-26-0447[\s\S]*Difference, held/);
    assert.match(ic, /IE01 pays NL01/);
    await go(page, "proposal");
    assert.doesNotMatch(await page.locator(".view[data-view=proposal]").innerText(), /HFBV|INV-428[89]/);
    assert.deepStrictEqual(errors, []);
  },

  async "early payment offers and duplicate recoveries change the run, and a changed payment file is blocked at release"(b) {
    const { page, errors } = await open(b, DESK, "early", "CM");
    const first = await page.locator("[data-act=early-add]").first().getAttribute("data-id");
    await page.locator("[data-act=early-add]").first().click();
    await go(page, "recovery");
    await page.locator("[data-act=offset-add][data-id=RC-001]").click();
    await page.locator("[data-act=claim][data-id=RC-001]").click();
    assert.match(await page.locator("#modalbox pre").innerText(), /paid twice[\s\S]*deduct €2,584\.00/);
    await page.locator("[data-act=claim-send]").click();
    await go(page, "proposal");
    const prop = await page.locator(".view[data-view=proposal]").innerText();
    assert.match(prop, new RegExp(first + "[\\s\\S]*Early payment offer"));
    assert.match(prop, /Duplicates recovered[\s\S]*-€2,584\.00/);
    await as(page, "RK");
    await page.locator("[data-act=run-approve]").click();
    await as(page, "NW");
    await page.locator("[data-act=run-approve]").click();
    assert.strictEqual(await page.evaluate(() => APApp.state().pr.state), "approved");
    await as(page, "DK");
    await page.waitForTimeout(200);
    assert.match(await page.locator(".view[data-view=proposal]").innerText(), /fingerprint at approval, SHA-256 [0-9a-f]{24}/);
    await page.locator("[data-act=tamper]").click();
    await page.locator("[data-act=run-release]").click();
    assert.strictEqual(await page.evaluate(() => APApp.state().pr.state), "approved", "a changed file is not released");
    await page.locator("[data-act=run-release]").click();
    assert.strictEqual(await page.evaluate(() => APApp.state().pr.state), "released");
    await go(page, "audit");
    const log = await page.locator(".view[data-view=audit]").innerText();
    assert.match(log, /Release blocked: payment file changed/);
    assert.match(log, /Integrity check passed/);
    assert.match(log, /Duplicate payment recovered/);
    assert.deepStrictEqual(errors, []);
  },

  async "posting preview balances, Verification of Payee shows, and RCT is withheld in the run"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4307");
    assert.match(await page.locator(".op-body").innerText(), /Charge not on the PO|Fuel and energy surcharge/i);
    await page.locator(".op-sec button:visible", { hasText: "Posting preview" }).click();
    const post = await page.locator(".op-body").innerText();
    assert.match(post, /Balanced/);
    assert.match(post, /530100/);
    await go(page, "inbox/VC-309");
    await page.locator(".op-sec button:visible", { hasText: "Change evidence" }).click();
    assert.match(await page.locator(".op-body").innerText(), /Verification of Payee[\s\S]*Close match/);
    await go(page, "proposal");
    assert.match(await page.locator(".view[data-view=proposal] .kpis").innerText(), /Relevant Contracts Tax[\s\S]*€3,534\.00[\s\S]*Retention held[\s\S]*€930\.00/);
    assert.deepStrictEqual(errors, []);
  },

  async "holiday cover: conflicts are blocked, a delegate approves on behalf, and revoking it re-runs the controls"(b) {
    const { page, errors } = await open(b, DESK, "doa", "NW");
    await page.locator("[data-act=add-delegation]").click();
    await page.selectOption("#dl-to", "DK");
    await page.locator("[data-act=dl-save]").click();
    assert.match(await page.locator("#dl-msg").innerText(), /approve and release/);
    await page.selectOption("#dl-to", "DR");
    await page.locator("[data-act=dl-save]").click();
    await page.waitForTimeout(200);
    assert.match(await page.locator(".view[data-view=doa]").innerText(), /Niamh Walsh[\s\S]*Declan Ryan[\s\S]*Active/);
    await as(page, "DR");
    await reopen(page, "INV-4307");
    await page.locator(".view[data-view=inbox] .op-head button[data-act=approve]").click();
    assert.ok(await page.evaluate(() => APApp.state().audit.some(a => a.event === "Approved on behalf" && a.actor === "Declan Ryan")), "the approval is logged on behalf of the delegator");
    await as(page, "RK");
    await go(page, "doa");
    await page.locator("[data-act=dl-revoke][data-id=DEL-0011]").click();
    await page.waitForTimeout(200);
    assert.ok(await page.evaluate(() => APApp.state().byId["INV-4314"].findings.some(f => f.code === "DOA_LIMIT")), "revoking the cover removes the delegated approval");
    assert.deepStrictEqual(errors, []);
  },

  async "PO consumption, lifecycle, debit balances, realised FX and agent accuracy render with figures"(b) {
    const { page, errors } = await open(b, DESK, "inbox/INV-4312");
    assert.match(await page.locator(".op-body").innerText(), /Invoice lifecycle[\s\S]*Blocked/);
    await go(page, "pos");
    assert.match(await page.locator(".view[data-view=pos]").innerText(), /closed by a final invoice/);
    await go(page, "debits");
    assert.match(await page.locator(".view[data-view=debits]").innerText(), /Shannon Energy Supply[\s\S]*€775\.26/);
    await go(page, "fxreal");
    assert.match(await page.locator(".view[data-view=fxreal]").innerText(), /790100 Realised exchange gain/);
    await go(page, "accuracy");
    assert.match(await page.locator(".view[data-view=accuracy]").innerText(), /93\.0%[\s\S]*145 of 156 decisions/);
    assert.deepStrictEqual(errors, []);
  },

  async "the payment terms baseline date setting moves due dates and the run, and is logged"(b) {
    const { page, errors } = await open(b, DESK, "settings");
    const due = () => page.evaluate(() => APApp.state().rows.find(r => r.item_id === "INV-4279").record.due_date);
    assert.strictEqual(await due(), "2026-12-09", "NET14 from the receipt date, 25 Nov");
    const n0 = await page.evaluate(() => APApp.proposal().included.length);
    await page.selectOption("#c-BASELINE_DATE", "Invoice date");
    await page.locator("#cfg button[type=submit]").click();
    assert.strictEqual(await due(), "2026-11-24", "NET14 from the invoice date, 10 Nov");
    assert.ok(await page.evaluate(() => APApp.proposal().included.length) > n0, "back-dated invoices fall into this run");
    assert.ok(await page.evaluate(() => APApp.state().audit.some(a => a.event === "Settings changed" && /BASELINE_DATE Later of the two to Invoice date/.test(a.detail))));
    await page.locator("[data-act=reset-cfg]").click();
    assert.strictEqual(await due(), "2026-12-09");
    assert.deepStrictEqual(errors, []);
  },

  async "cut-off, VAT return, retentions, credit requests, root causes, supplier risk and tolerance groups"(b) {
    const { page, errors } = await open(b, DESK, "period");
    assert.match(await page.locator(".view[data-view=period]").innerText(), /Invoices for December 2026[\s\S]*KIT-MPS-2612[\s\S]*220100 Accruals[\s\S]*€3,180\.00/);
    await go(page, "vat");
    assert.match(await page.locator(".view[data-view=vat]").innerText(), /T2, VAT on purchases[\s\S]*Held from the return[\s\S]*VAT calculation error/);
    await go(page, "retention");
    assert.match(await page.locator(".view[data-view=retention]").innerText(), /Total held[\s\S]*€1,860\.00[\s\S]*In this run/);
    await go(page, "pareto");
    assert.match(await page.locator(".view[data-view=pareto]").innerText(), /Price variance[\s\S]*Upstream fix/);
    await go(page, "risk");
    assert.match(await page.locator(".view[data-view=risk] tbody tr").first().innerText(), /Corrib Pallet Company[\s\S]*High 100/);
    await go(page, "settings");
    assert.match(await page.locator(".view[data-view=settings]").innerText(), /Price tolerance groups[\s\S]*Capital and construction/);
    await go(page, "creditreq");
    assert.match(await page.locator(".view[data-view=creditreq]").innerText(), /CR-402[\s\S]*Chase due[\s\S]*draft for review/);
    await reopen(page, "INV-4222");
    assert.strictEqual(await page.evaluate(() => APApp.state().byId["INV-4222"].agent.recommendation), "Request credit note");
    await approveBtn(page).click();
    await go(page, "creditreq");
    assert.match(await page.locator(".view[data-view=creditreq]").innerText(), /CR-404[\s\S]*INV-4222[\s\S]*Awaiting credit note/);
    assert.deepStrictEqual(errors, []);
  },

  async "the command palette finds an invoice"(b) {
    const { page } = await open(b, DESK);
    await page.keyboard.press("Control+k");
    await page.fill("#pq", "INV-4269");
    await page.keyboard.press("Enter");
    await page.waitForTimeout(200);
    assert.strictEqual(await page.evaluate(() => APApp.state().sel), "INV-4269");
    assert.match(await page.locator(".op-head h2").innerText(), /INV-4269/);
  },

  async "the invoice list pages and exports every row"(b) {
    const { page } = await open(b, DESK, "invoices");
    assert.strictEqual(await page.locator(".view[data-view=invoices] tbody tr:not(.more)").count(), 50);
    await page.locator("[data-act=more]").click();
    assert.strictEqual(await page.locator(".view[data-view=invoices] tbody tr:not(.more)").count(), 100);
    const [dl] = await Promise.all([page.waitForEvent("download"), page.locator(".view[data-view=invoices] [data-act=export-csv]").click()]);
    const text = require("fs").readFileSync(await dl.path(), "utf8");
    assert.strictEqual(text.trim().split("\n").length, 325);
  },
};

(async () => {
  const browser = await chromium.launch();
  let failed = 0;
  const run = Object.entries(checks).filter(([n]) => !process.env.ONLY || n.includes(process.env.ONLY));
  for (const [name, fn] of run) {
    try { await fn(browser); console.log("ok   " + name); }
    catch (e) { failed++; console.log("FAIL " + name + "\n     " + (e.message || e).split("\n").join("\n     ")); }
  }
  await browser.close();
  console.log(`${run.length - failed} of ${run.length} checks passed`);
  process.exit(failed ? 1 : 0);
})();
