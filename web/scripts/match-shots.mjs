// Screenshots of the record-linkage suggestions (4zu part 4) at 1440 and 390: the worklist's demo card, then on the
// demo firm's case page the matches at the run's cutoff, a weighed match with what the checks would find, and a
// cutoff the officer raised past every pair.
//   node scripts/match-shots.mjs <base> <outdir>
import { createRequire } from "node:module";
import { existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const meta = await (await fetch(`${base}/data/meta.json`)).json();
const ref = meta.demo.linkage;
if (!ref) { console.log("no linkage demo in this store"); process.exit(1); }
const browser = await chromium.launch({ executablePath: exe });
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  await page.goto(`${base}/#/`);
  const demo = page.locator(".demo-strip");
  await demo.waitFor();
  await demo.screenshot({ path: `${out}/match-worklist-${w}.png` });
  await page.goto(`${base}/#/case/${ref}`);
  await page.reload();
  const card = page.locator("section[aria-labelledby='guess-h']");
  await card.locator(".matches").waitFor({ timeout: 30000 });
  await card.screenshot({ path: `${out}/match-list-${w}.png` });
  const weigh = card.getByRole("button", { name: "See what the checks would find" }).first();
  if (await weigh.count()) {
    await weigh.click();
    await card.locator("article.guess").first().waitFor({ timeout: 30000 });
  }
  await card.locator(".matches article.guess").first().waitFor({ timeout: 30000 });
  const lead = await card.locator(".matches article.guess .sugg-lead").first().textContent();
  if (!/check R4 would raise/.test(lead ?? "")) { console.log("FAIL lead:", lead); process.exitCode = 1; }
  await card.screenshot({ path: `${out}/match-weighed-${w}.png` });
  console.log(w, (await card.innerText()).replace(/\s+/g, " ").slice(0, 900));
  await card.locator("details.match-line > summary").click();
  await card.getByLabel("Lowest score listed").fill("12");
  await card.getByRole("button", { name: "Show pairs", exact: true }).click();
  await card.getByText(/No pair in this case scores 12 or more/).waitFor({ timeout: 10000 });
  await card.locator(".matches").screenshot({ path: `${out}/match-cut12-${w}.png` });
  await page.close();
}
await browser.close();
