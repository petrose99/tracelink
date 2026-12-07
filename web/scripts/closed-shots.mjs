// sh1 part 6: the closed case page (Case closed card with the amendment and decisions folds, hit-card badges, no
// Next step) and the case copy card's waiting amendment, at 390 and 1440, axe on each. Needs a server started on an
// empty cases folder: the demo setup closes NV-T-048 (addressee of NV-T-047 + NV-T-048) and NV-T-067, re-checks them,
// and leaves an open copy of NV-T-044 with an amendment waiting. The last pass (1440) presses "Pull it in" on NV-T-043 + NV-T-044, which changes the folder.
//   node scripts/closed-shots.mjs <base> <outdir>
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
  for (const ref of ["NV-T-047+NV-T-048", "NV-T-067"]) {
    await page.goto(`${base}/#/case/${ref}`);
    const card = page.locator(".closed-line");
    await card.waitFor({ timeout: 30000 }).catch(() => bad(`${w} ${ref}: no Case closed card`));
    await card.locator(".recheck-line").waitFor({ timeout: 15000 }).catch(() => bad(`${w} ${ref}: no re-check line`));
    if (await page.locator("#next-h").count()) bad(`${w} ${ref}: Next step still shown on a closed case`);
    if (await page.locator(".hit .badge.amber").count()) bad(`${w} ${ref}: a hit card still says Open question`);
    for (const s of await card.locator("details > summary").all()) await s.click();
    if (ref === "NV-T-047+NV-T-048") {
      if (!(await card.getByText("Replaces").count())) bad(`${w} ${ref}: amendment fold has no Replaces line`);
      if (!(await card.getByText("Decisions on this case").count())) bad(`${w} ${ref}: no decisions fold`);
      if (!(await page.locator(".gone-line").count())) bad(`${w} ${ref}: no gone-finding line on the R4 card`);
    }
    await page.waitForTimeout(400);
    await axe(page, `${w} ${ref}`);
    await card.screenshot({ path: `${out}/closed-${ref.replace("+", "_")}-${w}.png` });
    await page.screenshot({ path: `${out}/page-${ref.replace("+", "_")}-${w}.png`, fullPage: false });
  }
  await page.goto(`${base}/#/case/NV-T-043+NV-T-044`);
  const btn = page.getByRole("button", { name: "Pull it in" });
  await btn.waitFor({ timeout: 30000 }).catch(() => bad(`${w} NV-T-043+044: no Pull it in`));
  const copyCard = page.locator(".copy-row");
  await axe(page, `${w} NV-T-043+044 waiting`);
  await copyCard.screenshot({ path: `${out}/copy-waiting-${w}.png` });
  if (w === 1440 && await btn.count()) {
    await btn.click();
    await copyCard.getByText("ulled in and marked as pulled").waitFor({ timeout: 30000 }).catch(() => bad(`${w} NV-T-043+044: no line after the pull`));
    await axe(page, `${w} NV-T-043+044 pulled`);
    await copyCard.screenshot({ path: `${out}/copy-pulled-${w}.png` });
  }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
