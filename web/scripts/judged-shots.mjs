// pd1 part 2b: Decide's "Judged before hand-over" (two-part-case-ux.md §4–§5) at 1440 and 390, with axe on each
// state. On the record-linkage case (NV-T-003 on the demo): accept its match in Prepare (through the API, the way the
// page sends it), hand over, read the signed judgment in Decide, send it back, hand over again, send the whole case
// back, and return a Decide case to Prepare to ask the agent. Moves cases for real: use a throwaway cases folder.
//   node scripts/judged-shots.mjs <base> <outdir> [ref]
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out, ref = "NV-T-003"] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
let problems = 0;
const fail = (m) => { problems++; console.log("  FAIL:", m); };
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) { problems += v.length + (scroll ? 1 : 0); console.log(`  ${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`); }
};
const api = async (path, body) => {
  const r = await fetch(`${base}/api/case/${ref}/${path}`, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  return [r.status, await r.json()];
};
const strip = async (page) => (await page.locator(".part-strip").innerText()).replace(/\s+/g, " ");

// Prepare: make the copy, weigh the case's top match and accept it, then hand over.
await api("copy", {});
let [, part] = await api("part");
if (part.part !== "prepare") fail(`${ref} opened in ${part.part}, not Prepare`);
const [, gl] = await api("guesses");
const row = (gl.matches?.rows ?? []).find((m) => m.whatIf && (m.whatIf.added.length || m.whatIf.gone.length)) ?? gl.matches?.rows?.[0];
if (!row) { fail("no match row on the case"); process.exit(1); }
const [ws, weighed] = await api("match", { a: row.a, b: row.b, cutoff: null });
if (ws !== 200) fail(`weigh: ${JSON.stringify(weighed)}`);
const g = weighed.guesses.find((x) => x.guessId === weighed.added);
const [ds, dec] = await api("decide", { guessId: g.guessId, decision: "accept", reason: "Same home address; one entry gives only the initial", seen: g.refs });
if (ds !== 200) fail(`accept: ${JSON.stringify(dec)}`);
const [hs, ho] = await api("part", { action: "handover", wrong: "Different dates of birth on the two register entries" });
if (hs !== 200 || ho.part !== "decide") fail(`hand over: ${JSON.stringify(ho).slice(0, 200)}`);

const browser = await chromium.launch({ executablePath: exe });
for (const w of [390, 1440]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${ref}`);
  await page.waitForSelector("#judged-h", { timeout: 60000 });
  await page.waitForTimeout(2000);
  const card = page.locator(".judged-card");
  const text = (await card.innerText()).replace(/\s+/g, " ");
  console.log(w, "card:", text.slice(0, 400));
  for (const words of ["are one person", "Accepted by", "raises", "What would show this is wrong"])
    if (!text.includes(words)) fail(`card lacks "${words}"`);
  if (await page.locator("#guess-h").count() && !(await page.locator(".not-judged #guess-h").count())) fail("suggestions card still in Decide's main column");
  // pd1 part 3: beside a judgment that makes a check fire, nothing says "no check fired" alone.
  const said = await page.evaluate(() => [".case-head", "section[aria-labelledby='why-h'] .band-top", ".first-look", "section[aria-labelledby='rel-h']"]
    .map((q) => document.querySelector(q)?.textContent?.replace(/\s+/g, " ") ?? ""));
  console.log(w, "head/band/look/rel:", said.map((x) => x.slice(0, 160)));
  if (said[0].match(/No check fired:/)) fail("the tag still says no check fired");
  if (said[2] && !said[2].includes("fires on this case's copy")) fail("the first question does not name the check on the copy");
  if (!said[3].includes("also fires")) fail("Relationships does not say the check fires on the copy");
  // The card comes before the brief.
  const before = await page.evaluate(() => {
    const a = document.getElementById("judged-h"), b = document.getElementById("brief-me");
    return !!a && !!b && !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  });
  if (!before) fail("judged card is not before Brief me");
  await axe(page, `judged ${w}`);
  await card.screenshot({ path: `${out}/judged-${ref}-${w}.png` });
  await page.screenshot({ path: `${out}/decide-judged-${ref}-${w}.png` });
  await card.locator("summary", { hasText: "Rests on" }).first().click();
  if (w === 1440) {
    // Send back the judgment.
    await card.getByRole("button", { name: "Send back", exact: true }).click();
    const submit = card.getByRole("button", { name: "Send back to Prepare" });
    if (!(await submit.isDisabled())) fail("Send back enabled with no reason");
    await card.locator(".send-back input").fill("The other entry gives a different date of birth");
    await axe(page, `send back form ${w}`);
    await card.screenshot({ path: `${out}/judged-sendback-${ref}-${w}.png` });
    await submit.click();
    await page.waitForFunction(() => document.activeElement?.id === "part-link-prepare", null, { timeout: 30000 }).catch(() => fail("focus did not move to Prepare"));
    await page.waitForSelector("#handover-h", { timeout: 30000 });
    await page.waitForTimeout(1500);
    const s = await strip(page);
    console.log(w, "after send back:", s);
    if (!s.includes("Sent back by")) fail("strip does not say Sent back");
    await axe(page, `sent back ${w}`);
    await page.screenshot({ path: `${out}/sent-back-${ref}-${w}.png` });
  }
  if (errs.length) fail(`page errors: ${errs.join("; ")}`);
  await page.close();
}

// The case is in Prepare again with its match open: hand over with it open; Decide folds it under "Not yet judged".
[, part] = await api("part");
if (part.part !== "prepare") fail(`after send back the case is in ${part.part}`);
await api("part", { action: "handover", wrong: "Different dates of birth on the two register entries" });
{
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto(`${base}/#/case/${ref}`);
  await page.waitForSelector("#judged-h", { timeout: 60000 });
  await page.waitForTimeout(2000);
  const fold = page.locator(".not-judged > summary");
  if (!(await fold.count())) fail("no Not yet judged fold");
  else {
    console.log("fold:", (await fold.innerText()).replace(/\s+/g, " "));
    await fold.click();
    await page.waitForTimeout(800);
    await axe(page, "not yet judged open");
    await page.locator(".judged-card").screenshot({ path: `${out}/not-judged-${ref}-1440.png` });
    // Asking the agent from Decide: one confirmation, then the case is in Prepare and the agent is asked there.
    await page.locator(".judged-card").getByRole("button", { name: "Ask the AI agent for missing links" }).click();
    await page.getByText("This returns the case to Prepare").waitFor();
    await axe(page, "agent confirm");
    await page.locator(".agent-return").screenshot({ path: `${out}/agent-return-${ref}-1440.png` });
    await page.getByRole("button", { name: "Return to Prepare and ask" }).click();
    await page.waitForSelector("#handover-h", { timeout: 30000 });
    await page.waitForSelector(".sugg-status", { timeout: 60000 });
    await page.waitForTimeout(1500);
    const s = await strip(page);
    console.log("after agent:", s);
    if (!s.includes("Sent back by")) fail("strip does not name the return");
    await axe(page, "returned to ask");
    await page.screenshot({ path: `${out}/agent-asked-${ref}-1440.png` });
  }
  await page.close();
}
[, part] = await api("part");
const moves = part.moves.map((m) => m.action).join(" ");
console.log("moves:", moves);
if (part.part !== "prepare" || !moves.endsWith("handover sendback handover agent")) fail(`moves: ${moves}`);
await browser.close();
console.log("problems:", problems);
process.exit(problems ? 1 : 0);
