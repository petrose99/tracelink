// The letter stage (4zv part 2): draft the information request from the case brief, its four checks, the text editors,
// sign off, mark as sent, then close the case as "Information request sent", at 1440 and 390, with axe on each state.
// Signs off and closes for real: run it on a server with a throwaway cases folder (python server.py --cases /tmp/...).
//   node scripts/letter-shots.mjs <base> <outdir> <ref at 1440> <ref at 390>
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { toNextStep } from "./first-look.mjs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out, ...refs] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
let problems = 0;
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) { problems += v.length + (scroll ? 1 : 0); console.log(`  ${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`); }
};
for (const [i, w] of [1440, 390].entries()) {
  const r = refs[i];
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${r}`);
  await toNextStep(page);
  await page.locator(".next-step").screenshot({ path: `${out}/letter-0-nobrief-${r}-${w}.png` });
  await page.click("#brief-me");
  await page.waitForSelector(".brief-out", { timeout: 60000 }).catch(() => errs.push("no brief"));
  await page.getByRole("button", { name: "Draft information request" }).click();
  await page.waitForSelector(".letter-checks");
  await page.waitForTimeout(1200);
  await page.locator(".next-step").screenshot({ path: `${out}/letter-1-draft-${r}-${w}.png` });
  const checks = (await page.locator(".letter-checks").innerText()).replace(/\s+/g, " ");
  console.log(w, r, "checks:", checks.slice(0, 400));
  await axe(page, `${w} ${r} draft`);
  await page.getByRole("button", { name: "Edit the text" }).click();
  await page.locator(".next-step").screenshot({ path: `${out}/letter-2-edit-${r}-${w}.png` });
  await axe(page, `${w} ${r} edit`);
  // check 2: a record the firm cannot see (another firm's payment or return) is left out before sign-off
  const theirs = page.locator(".letter-recs li", { has: page.locator(".badge.amber") });
  const nTheirs = await theirs.count();
  for (const li of await theirs.all()) await li.locator("input[type=checkbox]").uncheck();
  if (nTheirs) {
    console.log(w, r, `left out ${nTheirs} record(s) the firm cannot see`);
    if (await page.locator(".letter-checks li.fail").count()) errs.push(`checks still failing after leaving out other firms' records: ${(await page.locator(".letter-checks li.fail").allInnerTexts()).join(" | ")}`);
  }
  // an emptied part fails check 4 and holds the sign-off; putting it back clears it
  const lawful = page.getByLabel("If there is a lawful reason");
  const keep = await lawful.inputValue();
  await lawful.fill("");
  const fails = await page.locator(".letter-checks li.fail").count();
  if (fails < 1) errs.push("an emptied part did not fail a check");
  await page.getByRole("button", { name: "Sign off the letter" }).click({ force: true });   // aria-disabled: refused
  await page.waitForTimeout(800);
  if (await page.locator(".letter-stages li", { hasText: "signed off" }).count()) errs.push("signed off with a failing check");
  await lawful.fill(keep);
  await page.getByRole("button", { name: "Show the letter" }).click();
  const still = await page.locator(".letter-checks li.fail").allInnerTexts();
  if (still.length) errs.push(`checks still failing after the part came back: ${still.join(" | ")}`);
  await page.getByRole("button", { name: "Sign off the letter" }).click();
  await page.waitForSelector("text=Letter signed off by", { timeout: 15000 });
  await page.locator(".next-step").screenshot({ path: `${out}/letter-3-signed-${r}-${w}.png` });
  await axe(page, `${w} ${r} signed`);
  await page.getByRole("button", { name: "Mark as sent" }).click();
  await page.waitForSelector("text=please answer by", { timeout: 15000 });
  await page.getByRole("button", { name: "Open the letter" }).click();
  const text = await page.locator("#signed-letter").innerText();
  if (text.includes("{28 days")) errs.push("the sent letter still has no answer date");
  if (/\b(PAY|CUS|RET)-\d|\(NV-T-\d/.test(text)) errs.push("office ids in the letter");
  await page.locator(".next-step").screenshot({ path: `${out}/letter-4-sent-${r}-${w}.png` });
  console.log(w, r, "sent:", (await page.locator(".letter-stage p[role=status]").innerText()).replace(/\s+/g, " "));
  await axe(page, `${w} ${r} sent`);
  await page.getByRole("button", { name: "Close the case" }).first().click();
  await page.waitForSelector("#close-form");
  await page.getByLabel("Information request sent").check();
  await page.locator("#close-form input[type=text]").first().fill("Asked the firm for the contracts behind the payments");
  for (const n of await page.locator(".close-notes input[type=text]").all()) await n.fill("Left for the reply");
  await page.waitForTimeout(800);
  await page.locator("#close-form button[type=submit]").click();
  await page.getByRole("button", { name: "Close and seal" }).click();
  await page.waitForSelector(".closed-line", { timeout: 30000 });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `${out}/letter-5-closed-${r}-${w}.png`, fullPage: true });
  console.log(w, r, "closed:", (await page.locator(".closed-line").innerText()).replace(/\s+/g, " "));
  await axe(page, `${w} ${r} closed`);
  if (errs.length) { problems += errs.length; console.log("  problems:", errs); }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
