// sh1 part 9: the no-install site shows the demo's starting state read-only. On a site built by
// `python -m tracelink.site`, at 390 and 1440: the worklist says the group case NV-T-047 + NV-T-048 is closed and came back and
// NV-T-067 is closed, with no "New records since the copy"; the closed case page shows the close line, "Made when this
// site was built.", the re-check line, and "Check this case again" checks the shipped export in the browser
// ("Checked in your browser"); "See a check fail" is not offered. Axe on each page.
//   node scripts/site-demo-shots.mjs <site base> <outdir>
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
let problems = 0;
const bad = (m) => { problems++; console.log(`  ${m}`); };
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) bad(`${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`);
};
for (const w of [390, 1440]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  page.on("pageerror", (e) => bad(`${w}: page error ${e}`));
  await page.goto(`${base}/#/`);
  await page.getByText("Closed · ").first().waitFor({ timeout: 30000 }).catch(() => bad(`${w}: no closed case on the worklist`));
  await page.getByText("No longer holds").first().waitFor({ timeout: 15000 }).catch(() => bad(`${w}: no "No longer holds" badge`));
  if (!(await page.getByText("Still holds").count())) bad(`${w}: no "Still holds" badge`);
  if (await page.getByText("New records since the copy").count()) bad(`${w}: the site shows changes waiting`);
  await page.waitForTimeout(400);
  await axe(page, `${w} worklist`);
  await page.screenshot({ path: `${out}/site-worklist-${w}.png`, fullPage: false });
  for (const ref of ["NV-T-047+NV-T-048", "NV-T-067"]) {
    await page.goto(`${base}/#/case/${ref}`);
    const card = page.locator(".closed-line");
    await card.waitFor({ timeout: 30000 }).catch(() => bad(`${w} ${ref}: no Case closed card`));
    await card.locator(".recheck-line").waitFor({ timeout: 15000 }).catch(() => bad(`${w} ${ref}: no re-check line`));
    if (!(await card.getByText("Made when this site was built.").count())) bad(`${w} ${ref}: no site marker`);
    if (await page.locator("#next-h").count()) bad(`${w} ${ref}: Next step shown on a closed case`);
    if (await card.locator(".see-fail").count()) bad(`${w} ${ref}: "See a check fail" offered on the site`);
    const go = card.getByRole("button", { name: "Check this case again" });
    await go.waitFor({ timeout: 15000 }).catch(() => bad(`${w} ${ref}: no Check this case again`));
    if (await go.count()) {
      await go.click();
      await card.getByText("Checked in your browser:").waitFor({ timeout: 60000 })
        .catch(async () => bad(`${w} ${ref}: no in-browser result: ${await card.locator("#check-again-out").innerText().catch(() => "?")}`));
    }
    await page.waitForTimeout(400);
    await axe(page, `${w} ${ref}`);
    await card.screenshot({ path: `${out}/site-closed-${ref.replace("+", "_")}-${w}.png` });
    await page.screenshot({ path: `${out}/site-page-${ref.replace("+", "_")}-${w}.png`, fullPage: false });
  }
  if (w === 1440) {
    // The same check on an altered export (one register row taken out, as examples/case-file/NV-T-047-altered): it must
    // say the fingerprint differs and the officer's finding is gone, not "Checked in your browser".
    await page.route("**/data/demo/NV-T-048.json", async (route) => {
      const r = await route.fetch();
      const d = await r.json();
      for (const b of d.batches) if (b.rows) b.rows = b.rows.filter((x) => !JSON.stringify(x).includes("company-register:NV-T-048:NV-P-047"));
      await route.fulfill({ response: r, body: JSON.stringify(d) });
    });
    await page.goto(`${base}/#/case/NV-T-047+NV-T-048`);
    const card = page.locator(".closed-line");
    await card.getByRole("button", { name: "Check this case again" }).click({ timeout: 30000 }).catch(() => bad("altered: no button"));
    await card.getByText("Not the same result as the officer").waitFor({ timeout: 60000 })
      .catch(async () => bad(`altered: no difference shown: ${await card.locator("#check-again-out").innerText().catch(() => "?")}`));
    const said = await card.locator(".verify-problems").innerText().catch(() => "");
    if (!/fingerprint/.test(said) || !/not found now/.test(said)) bad(`altered: expected fingerprint + finding gone, got: ${said}`);
    await card.screenshot({ path: `${out}/site-closed-altered-1440.png` });
    await page.unroute("**/data/demo/NV-T-048.json");
    // the shipped copy card, its fold open
    await page.goto(`${base}/#/case/NV-T-067`);
    const copy = page.locator(".copy-row");
    await copy.waitFor({ timeout: 30000 }).catch(() => bad("no copy card on NV-T-067"));
    for (const s of await copy.locator("details > summary").all()) await s.click();
    if (!(await copy.getByText("sealed by the demo setup when this site was built").count())) bad("copy card: no site line");
    await axe(page, "1440 NV-T-067 copy card");
    await copy.screenshot({ path: `${out}/site-copy-NV-T-067-1440.png` });
  }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
process.exit(problems ? 1 : 0);
