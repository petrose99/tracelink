// 4zs: the writing check on a case page. Brief me runs (no model key needed: the offline brief's lines are checked
// too); the page must show "Wording checked against N writing rules" with its Cypher. A second pass alters the
// server's reply in the browser to add one rule hit on the first line, to see how a marked line looks (the mark is
// drawn, the line stays). Axe on both; screenshots at 1440 and 390.
//   node scripts/writing-shots.mjs <base URL> <screenshot folder> [case ref, default NV-T-047] [--plain-only]
// --plain-only: the static site (its brief is a file, so the altered reply does not apply there).
import { createRequire } from "node:module";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const base = process.argv.slice(2).filter((a) => !a.startsWith("--"))[0] ?? "http://127.0.0.1:8000";
const shots = process.argv.slice(2).filter((a) => !a.startsWith("--"))[1] ?? "/tmp/tracelink-shots";
const pos = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const ref = pos[2] ?? "NV-T-047";
const plainOnly = process.argv.includes("--plain-only");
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
const HIT = { section: "findings", index: 0, rule: "hedge", title: "Hedges or points at no source",
              reason: "Say what the cited record shows, or leave the line out." };
for (const marked of plainOnly ? [false] : [false, true]) {
  for (const w of [1440, 390]) {
    const name = `${marked ? "marked" : "plain"}-${w}`;
    const page = await browser.newPage({ viewport: { width: w, height: w > 500 ? 900 : 844 } });
    page.on("pageerror", (e) => errs.push(`${name}: ${e.message}`));
    if (marked) {
      await page.route("**/api/case/*/brief", async (route) => {
        const res = await route.fetch();
        const b = await res.json();
        if (b.trace?.writing) b.trace.writing.hits = [{ text: "x", ...HIT }];
        await route.fulfill({ response: res, json: b });
      });
    }
    await page.goto(`${base}/#/case/${ref}`);
    await page.waitForSelector("main h1", { timeout: 15000 });
    await page.getByRole("button", { name: /Brief me/ }).first().click();
    await page.waitForSelector(".brief-out", { timeout: 120000 });
    const sec = page.locator("section[aria-labelledby='bp-wording']");
    if (!(await sec.count())) { errs.push(`${name}: no writing check shown`); await page.close(); continue; }
    const head = await sec.locator("h3").innerText();
    const marks = await page.locator(".wording-mark").count();
    await sec.locator("summary").click();
    const cy = await sec.locator("pre").first().innerText();
    if (!/=~/.test(cy) || !/BREAKS/.test(cy)) errs.push(`${name}: the Cypher is not shown`);
    if (marked && marks !== 1) errs.push(`${name}: ${marks} marks, expected 1`);
    if (!marked && marks !== 0) errs.push(`${name}: ${marks} marks on the offline brief`);
    info[name] = { head, marks, said: (await sec.locator("p").first().innerText()).slice(0, 90) };
    await axe(page, name);
    const out = page.locator(".brief-out");
    await out.screenshot({ path: `${shots}/writing-${name}.png` });
    await page.close();
  }
}
// 4zs part 3: the letter. On a firm case (NV-T-061), the brief's first question gets a "judges" hit: in the draft
// information request it shows the mark, its box cannot be ticked, and the letter does not carry it.
if (!plainOnly) {
  for (const w of [1440, 390]) {
    const name = `letter-${w}`;
    const page = await browser.newPage({ viewport: { width: w, height: w > 500 ? 900 : 844 } });
    page.on("pageerror", (e) => errs.push(`${name}: ${e.message}`));
    let q = null;
    await page.route("**/api/case/*/brief", async (route) => {
      const res = await route.fetch();
      const b = await res.json();
      q = b.ask?.[0]?.question ?? null;
      if (b.trace?.writing) b.trace.writing.hits = [{ text: "x", section: "ask", index: 0, rule: "judges", title: "Judges the firm",
        reason: "A check hit is a reason to look, not proof. Say what the records show and leave the judgement to the officer." }];
      await route.fulfill({ response: res, json: b });
    });
    await page.goto(`${base}/#/case/NV-T-061`);
    await page.waitForSelector("main h1", { timeout: 15000 });
    await page.getByRole("button", { name: /Brief me/ }).first().click();
    await page.waitForSelector(".brief-out", { timeout: 120000 });
    await page.getByRole("button", { name: "Draft information request" }).click();
    const box = page.locator(".letter-asks input[type=checkbox]").first();
    if (!q) errs.push(`${name}: the brief has no question`);
    if (!(await box.isDisabled())) errs.push(`${name}: the judged question can be ticked`);
    if (!(await page.locator(".letter-asks .wording-mark").count())) errs.push(`${name}: no mark beside the judged question`);
    const body = await page.locator(".letter").innerText();
    if (q && body.includes(q)) errs.push(`${name}: the judged question is in the letter`);
    if (/suspect/i.test(body)) errs.push(`${name}: the letter says "suspect"`);
    info[name] = { blocked: q, inLetter: q ? body.includes(q) : null };
    await axe(page, name);
    await page.locator(".next-step").screenshot({ path: `${shots}/writing-${name}.png` });
    await page.close();
  }
}
await browser.close();
console.log(JSON.stringify(info, null, 1));
console.log(errs.length ? errs.join("\n") : "");
console.log(`problems: ${errs.length}`);
process.exit(errs.length ? 1 : 0);
