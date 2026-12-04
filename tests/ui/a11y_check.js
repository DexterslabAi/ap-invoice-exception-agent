/* Accessibility scan of every screen with axe-core against WCAG 2.2 level AA.
   Run with `node tests/ui/a11y_check.js` after `npm ci` (axe-core is a dev dependency). */
const path = require("path");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..");
const URL = "file://" + path.join(ROOT, "docs", "index.html");
const AXE = require.resolve("axe-core/axe.min.js");
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const SCREENS = ["home", "inbox", "inbox/INV-4222", "inbox/VC-306", "inbox/PRQ-502", "inbox/SQ-603", "queries", "doa", "invoices", "suppliers", "changes", "screening", "credits", "statements", "grir", "intake", "ic", "recovery", "early", "proposal", "urgent", "runs", "paycal", "report", "evidence", "agent", "practices", "kpis", "audit", "period", "roles", "integrations", "controls", "settings"];

async function scan(page, label, failures) {
  await page.addScriptTag({ path: AXE });
  const res = await page.evaluate(tags => axe.run(document, { runOnly: { type: "tag", values: tags }, resultTypes: ["violations"] }), TAGS);
  for (const v of res.violations) failures.push(`${label}: ${v.id} (${v.impact}) ${v.help}\n       ${v.nodes.slice(0, 3).map(n => n.target.join(" ")).join("\n       ")}`);
  console.log(`${res.violations.length ? "FAIL" : "ok  "} ${label}`);
}

(async () => {
  const browser = await chromium.launch(), failures = [];
  for (const [name, opts] of [["desktop", { viewport: { width: 1440, height: 900 } }], ["phone", { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }]]) {
    const page = await browser.newPage({ ...opts, reducedMotion: "reduce" });
    await page.goto(URL + "#home");
    await page.waitForSelector(".view[data-view=home] h1");
    for (const s of SCREENS) {
      await page.evaluate(h => { location.hash = h; }, s);
      await page.waitForTimeout(200);
      await scan(page, `${name} ${s}`, failures);
    }
    if (name === "desktop") {
      await page.evaluate(() => { location.hash = "invoices"; });
      await page.waitForTimeout(200);
      await page.locator('.view[data-view=invoices] .lnk[data-id="INV-4269"]').click();
      await page.waitForTimeout(300);
      await scan(page, "desktop item drawer", failures);
      await page.keyboard.press("Escape");
      await page.evaluate(() => { location.hash = "inbox/INV-4218"; });
      await page.waitForTimeout(200);
      await page.locator(".view[data-view=inbox] .op-head button[data-act=override]").click();
      await scan(page, "desktop override dialog", failures);
    }
    await page.close();
  }
  await browser.close();
  if (failures.length) console.log("\n" + failures.join("\n"));
  console.log(`${failures.length} accessibility violations`);
  process.exit(failures.length ? 1 : 0);
})();
