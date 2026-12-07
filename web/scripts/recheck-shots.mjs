// Sealed cases that re-check themselves (rc1): the worklist's badge and the line under "Case closed", at 1440 and
// 390, with axe on each. Needs a server whose cases folder holds closed cases already re-checked:
//   close NV-T-047 and NV-T-067, then python -m tracelink.recheck --cases <folder> --apply-all --demo
//   node scripts/recheck-shots.mjs <base> <outdir> [refs...]
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out, ...given] = process.argv.slice(2);
const refs = given.length ? given : ["NV-T-047", "NV-T-067"];
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
let problems = 0;
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) { problems += v.length + (scroll ? 1 : 0); console.log(`  ${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`); }
};
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/`);
  await page.locator(".closed-status .badge.amber:visible").first().waitFor({ timeout: 30000 }).catch(() => { problems++; console.log(`  ${w} worklist: no "No longer holds" badge`); });
  await page.waitForTimeout(800);
  await page.locator(".closed-status .badge.amber:visible").first().scrollIntoViewIfNeeded().catch(() => {});
  await page.screenshot({ path: `${out}/recheck-worklist-${w}.png`, fullPage: false });
  const badges = await page.locator(".closed-status .badge:visible").allInnerTexts();
  console.log(w, "worklist badges:", JSON.stringify(badges));
  await axe(page, `${w} worklist`);
  for (const r of refs) {
    await page.goto(`${base}/#/case/${r}`);
    await page.waitForSelector(".recheck-line", { timeout: 30000 }).catch(() => { problems++; console.log(`  ${w} ${r}: no re-check line`); });
    await page.waitForTimeout(800);
    const line = page.locator(".closed-line");
    if (await line.count()) {
      await line.scrollIntoViewIfNeeded();
      await line.screenshot({ path: `${out}/recheck-line-${r}-${w}.png` });
      console.log(w, r, (await line.innerText()).replace(/\s+/g, " "));
    }
    await page.screenshot({ path: `${out}/recheck-case-${r}-${w}.png` });
    await axe(page, `${w} ${r}`);
  }
  if (errs.length) { problems += errs.length; console.log(`  ${w} page errors: ${errs.join("; ")}`); }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
process.exit(problems ? 1 : 0);
