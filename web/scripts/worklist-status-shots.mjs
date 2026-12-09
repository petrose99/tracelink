// sh1 part 7: the worklist's statuses, badges, Status filter options and the "After a case is decided" strip, at
// 390 and 1440, axe on each. Needs a server whose cases folder holds a closed case re-checked as "No longer holds",
// one as "Still holds", and an open copy with an amendment waiting (part 8's demo setup makes exactly this).
//   node scripts/worklist-status-shots.mjs <base> <outdir>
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
  await page.goto(`${base}/#/`);
  await page.getByRole("heading", { name: "After a case is decided" }).waitFor({ timeout: 30000 }).catch(() => bad(`${w}: no "After a case is decided" strip`));
  await page.screenshot({ path: `${out}/worklist-${w}.png`, fullPage: true });
  await axe(page, `${w} worklist`);
  for (const [k, want] of [["closed", 2], ["back", 1], ["changes", 1]]) {
    await page.goto(`${base}/#/?status=${k}`);
    await page.waitForFunction((k) => document.querySelector(".count-line")?.textContent?.match(/^\d+ case/), k, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(500);
    const line = await page.locator(".count-line").first().innerText();
    console.log(w, k, line);
    if (!line.startsWith(`${want} case`)) bad(`${w} ${k}: ${line}, want ${want}`);
    await page.screenshot({ path: `${out}/worklist-${k}-${w}.png`, fullPage: false });
    await axe(page, `${w} filter ${k}`);
  }
  // pd1 part 3: the parts as statuses; the count line names both, and each part's filter shows that many.
  await page.goto(`${base}/#/`);
  await page.waitForFunction(() => /ready to decide/.test(document.querySelector(".count-line")?.textContent ?? ""), null, { timeout: 30000 })
    .catch(() => bad(`${w}: the count line does not name the parts`));
  const all = await page.locator(".count-line").first().innerText();
  const m = all.match(/(\d+) ready to decide · (\d+) preparing/);
  console.log(w, "parts", all);
  for (const [k, n] of [["decide", m?.[1]], ["prepare", m?.[2]]]) {
    await page.goto(`${base}/#/?status=${k}`);
    await page.waitForFunction(() => document.querySelector(".count-line")?.textContent?.match(/^\d+ case/), null, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(500);
    const line = await page.locator(".count-line").first().innerText();
    console.log(w, k, line);
    if (!n || !line.startsWith(`${n} case`)) bad(`${w} ${k}: ${line}, want ${n}`);
    if (k === "prepare" && !(await page.locator(".part-line").count())) bad(`${w}: no line under Preparing`);
    await page.screenshot({ path: `${out}/worklist-${k}-${w}.png`, fullPage: false });
    await axe(page, `${w} filter ${k}`);
  }
  await page.close();
}
await browser.close();
console.log("problems:", problems);
