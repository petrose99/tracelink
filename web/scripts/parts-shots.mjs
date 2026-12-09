// One case, two parts (pd1): the part strip, Prepare with Hand over, Decide with "Is there a risk to address?", at
// 1440 and 390, with axe on each state. Moves cases for real: run it on a server with a throwaway cases folder.
//   node scripts/parts-shots.mjs <base> <outdir> [prepare ref] [decide ref at 1440] [decide ref at 390]
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out, prepRef = "NV-T-003", dec1440 = "NV-T-061", dec390 = "NV-T-041"] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
let problems = 0;
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) { problems += v.length + (scroll ? 1 : 0); console.log(`  ${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`); }
};
const strip = async (page) => (await page.locator(".part-strip").innerText()).replace(/\s+/g, " ");
const fail = (m) => { problems++; console.log("  FAIL:", m); };

// Prepare at 390 first (look only), then at 1440: hand over.
for (const w of [390, 1440]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${prepRef}`);
  await page.waitForSelector(".part-strip", { timeout: 60000 });
  await page.waitForSelector("#handover-h", { timeout: 60000 });
  await page.waitForTimeout(2500);
  console.log(w, prepRef, "strip:", await strip(page));
  if (await page.locator("#next-h").count()) fail("Next step shows in Prepare");
  if (await page.locator("#brief-me").count()) fail("Brief me shows in Prepare");
  if (!(await page.locator('.part-strip a[aria-current="step"]', { hasText: "Prepare" }).count())) fail("Prepare is not the current step");
  await axe(page, `prepare ${w}`);
  await page.screenshot({ path: `${out}/prepare-${prepRef}-${w}.png`, fullPage: false });
  await page.locator(".hand-over").screenshot({ path: `${out}/handover-${prepRef}-${w}.png` });
  if (w === 1440) {
    if (!(await page.locator(".hand-over button[type=submit]").isDisabled())) fail("Hand over enabled with no line");
    await page.fill("#handover-wrong", "Different dates of birth on the two register entries");
    await page.click(".hand-over button[type=submit]");
    await page.waitForFunction(() => document.activeElement?.id === "part-link-decide", null, { timeout: 30000 }).catch(() => fail("focus did not move to Decide"));
    await page.waitForSelector("#look-h", { timeout: 30000 });
    await page.waitForTimeout(1500);
    console.log(w, prepRef, "after hand-over:", await strip(page));
    await axe(page, `handed over ${w}`);
    await page.screenshot({ path: `${out}/handed-${prepRef}-${w}.png` });
    // The Prepare view, read-only now.
    await page.click("#part-link-prepare");
    await page.waitForSelector(".part-viewing");
    await page.waitForTimeout(1500);
    if (await page.locator(".hand-over").count()) fail("Hand over still shows after hand-over");
    await axe(page, `prepare read-only ${w}`);
    await page.screenshot({ path: `${out}/prepare-readonly-${prepRef}-${w}.png` });
  }
  if (errs.length) fail(`page errors: ${errs.join("; ")}`);
  await page.close();
}

// Decide: the first question waits for a record, then Yes shows Next step (1440); No risk closes in place (390).
for (const [w, r] of [[1440, dec1440], [390, dec390]]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${r}`);
  await page.waitForSelector("#look-h", { timeout: 60000 });
  await page.waitForTimeout(2000);
  console.log(w, r, "strip:", await strip(page));
  if (await page.locator("#next-h").count()) fail("Next step shows before the first question");
  const yes = page.getByRole("button", { name: "Yes: work this case" });
  if (!(await yes.isDisabled())) fail("Yes enabled before a record was opened");
  await axe(page, `decide ${w}`);
  await page.locator(".first-look").screenshot({ path: `${out}/first-look-${r}-${w}.png` });
  await page.screenshot({ path: `${out}/decide-${r}-${w}.png` });
  await page.locator(".rec-open").first().click();
  await page.waitForTimeout(400);
  console.log(w, r, "look:", (await page.locator(".first-look").innerText()).replace(/\s+/g, " ").slice(0, 300));
  if (w === 1440) {
    await yes.click();
    await page.waitForSelector("#next-h", { timeout: 30000 });
    await page.waitForTimeout(1200);
    await axe(page, `decide yes ${w}`);
    await page.screenshot({ path: `${out}/decide-yes-${r}-${w}.png` });
  } else {
    await page.getByRole("button", { name: "No risk to address" }).click();
    await page.waitForSelector("#close-form");
    await page.fill("#close-form input[type=text]", "The 2025 return names the other firm as related");
    await axe(page, `no risk form ${w}`);
    await page.locator(".first-look").screenshot({ path: `${out}/no-risk-${r}-${w}.png` });
    await page.locator("#close-form button[type=submit]").click();
    await page.getByRole("button", { name: "Close and seal" }).click();
    await page.waitForSelector("#closed-h", { timeout: 30000 });
    await page.waitForTimeout(1500);
    console.log(w, r, "closed:", await strip(page));
    await axe(page, `closed ${w}`);
    await page.screenshot({ path: `${out}/no-risk-closed-${r}-${w}.png` });
  }
  if (errs.length) fail(`page errors: ${errs.join("; ")}`);
  await page.close();
}
await browser.close();
console.log("problems:", problems);
process.exit(problems ? 1 : 0);
