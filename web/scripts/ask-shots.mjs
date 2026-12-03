// 4zp: "Ask the agent" on a case page, with a live model key. One question the records answer (the answer is labelled
// as an AI draft, every line has its records, nothing is offered for the letter) and one they do not (the page says
// so, names what is missing and offers fixed questions). Axe on both states; screenshots at 1440 and 390.
//   node scripts/ask-shots.mjs <base URL> <screenshot folder> [case ref, default NV-T-047]
import { createRequire } from "node:module";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const base = process.argv[2] ?? "http://127.0.0.1:8000";
const shots = process.argv[3] ?? "/tmp/tracelink-shots";
const ref = process.argv[4] ?? "NV-T-047";
mkdirSync(shots, { recursive: true });
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const browser = await chromium.launch({ executablePath: exe, args: ["--disable-gpu", "--no-sandbox"] });
const errs = [];
const info = {};
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] } })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  if (v.length) errs.push(`${what}: axe ${v.join(", ")}`);
};
const QS = [["answered", "Do these firms pay each other, and how much?"], ["unanswered", "Was the money between these firms a loan, and at what interest rate?"]];
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: w > 500 ? 900 : 844 } });
  page.on("pageerror", (e) => errs.push(`${w}: ${e.message}`));
  await page.goto(`${base}/#/case/${ref}`);
  await page.waitForSelector("main h1", { timeout: 15000 });
  const box = page.getByLabel("Ask the agent about this firm");
  if (!(await box.count())) { errs.push(`${w}: no ask box (is the server running with a model key?)`); break; }
  for (const [name, q] of QS) {
    await box.fill(q);
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await page.waitForFunction((q) => [...document.querySelectorAll(".brief-out p")].some((p) => p.textContent?.includes(q)), q, { timeout: 180000 });
    const out = page.locator(".brief-out");
    const label = await out.locator(".note-line").innerText();
    if (!/AI draft/.test(label) || !/never goes into the information request/.test(label)) errs.push(`${w} ${name}: no AI-draft label`);
    if (await page.locator(".brief-out .brief-request").count()) errs.push(`${w} ${name}: the answer offers request text`);
    const lines = await out.locator(".brief-findings > li").count();
    const none = await out.locator(".ask-none").count();
    info[`${w} ${name}`] = { lines, notAnswered: none > 0, label: label.slice(0, 120) };
    if (name === "unanswered" && !none) errs.push(`${w}: the loan question was answered (${lines} lines)`);
    if (name === "answered" && (!lines || none)) errs.push(`${w}: the payments question was not answered`);
    if (name === "answered") {
      const refs = await out.locator(".brief-findings > li .brief-refs").count();
      if (refs < lines) errs.push(`${w}: ${lines - refs} lines without their records`);
    }
    await axe(page, `${w} ${name}`);
    await out.scrollIntoViewIfNeeded();
    await out.screenshot({ path: `${shots}/ask-${name}-${w}.png` });
  }
  await page.close();
}
await browser.close();
console.log(JSON.stringify(info, null, 1));
console.log(errs.length ? errs.join("\n") : "");
console.log(`problems: ${errs.length}`);
process.exit(errs.length ? 1 : 0);
