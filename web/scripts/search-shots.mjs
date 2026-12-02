// The search on #/graph with names as other records spell them: types a misspelt name, checks the right taxpayer comes
// first with the record that says why, picks it, and checks the node panel lists its other spellings. Axe on both
// states, at 1440 and 390 px; screenshots saved.
//   node scripts/search-shots.mjs <base URL> <screenshot folder>
import { createRequire } from "node:module";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const base = process.argv[2] ?? "http://127.0.0.1:8000";
const shots = process.argv[3] ?? "/tmp/tracelink-shots";
mkdirSync(shots, { recursive: true });
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const browser = await chromium.launch({ executablePath: exe });
const errs = [];
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  if (v.length) errs.push(`${what}: ${v.join(", ")}`);
};
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: w > 500 ? 900 : 844 } });
  page.on("pageerror", (e) => errs.push(`${w}: ${e.message}`));
  await page.goto(`${base}/#/graph`, { waitUntil: "networkidle" });
  // #/graph opens on the top case with the Cypher box shown; switch the bar to Search.
  const toSearch = page.getByRole("group", { name: "Ask the graph by" }).getByRole("button", { name: "Search", exact: true });
  await toSearch.waitFor({ timeout: 60000 });
  await toSearch.click();
  const box = page.getByRole("combobox", { name: "Search the graph" });
  await box.waitFor({ timeout: 60000 });
  await box.fill("Pie Trading");
  const first = page.getByRole("listbox", { name: "Matches" }).getByRole("option").first();
  await first.waitFor({ timeout: 30000 });
  await page.getByRole("listbox", { name: "Matches" }).getByText("Pine Trading").first().waitFor({ timeout: 30000 }).catch(() => {});
  const text = await first.innerText();
  if (!text.includes("Pine Trading") || !text.includes("PIE TRADING")) errs.push(`${w}: first option was ${JSON.stringify(text)}`);
  await page.screenshot({ path: `${shots}/search-spelling-${w}.png` });
  await axe(page, `${w} search open`);
  await first.click();
  const panel = page.getByText("Written differently in other records");
  await panel.waitFor({ timeout: 30000 }).catch(() => errs.push(`${w}: node panel has no other spellings`));
  await page.waitForTimeout(500);
  await panel.scrollIntoViewIfNeeded().catch(() => {});
  await page.screenshot({ path: `${shots}/search-picked-${w}.png` });
  await axe(page, `${w} node picked`);
  await page.close();
}
await browser.close();
console.log(errs.length ? errs.join("\n") : "");
console.log(`problems: ${errs.length}`);
process.exit(errs.length ? 1 : 0);
