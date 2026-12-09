// Closing a case (4zv): the close form in Next step, then the closed line at the top of the rail, at 1440 and 390,
// with axe on both states and on the worklist (which marks the case closed). Closes the case for real: run it on a
// server with a throwaway cases folder (python server.py --cases /tmp/...).
//   node scripts/close-shots.mjs <base> <outdir> <ref at 1440> <ref at 390>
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
  await page.click("#brief-me");
  await page.waitForSelector(".brief [tabindex='-1'], .brief-out, #brief-h ~ *", { timeout: 60000 }).catch(() => {});
  await page.waitForTimeout(2500);
  await page.getByRole("button", { name: "Close the case" }).first().click();
  await page.waitForSelector("#close-form");
  await page.waitForTimeout(1200);
  const form = page.locator("#close-form");
  await form.scrollIntoViewIfNeeded();
  await page.locator(".next-step").screenshot({ path: `${out}/close-form-${r}-${w}.png` });
  console.log(w, r, "form:", (await form.innerText()).replace(/\s+/g, " ").slice(0, 500));
  await axe(page, `${w} ${r} form`);
  await page.getByLabel("Passed on for review").check();
  await page.locator("#close-form input[type=text]").first().fill("The payments need a second look by the review team");
  for (const n of await page.locator(".close-notes input[type=text]").all()) await n.fill("Left for the reviewer");
  await page.locator("#close-form button[type=submit]").click();
  await page.locator(".next-step").screenshot({ path: `${out}/close-confirm-${r}-${w}.png` });
  await page.getByRole("button", { name: "Close and seal" }).click();
  await page.waitForSelector(".closed-line", { timeout: 30000 });
  await page.waitForTimeout(1000);
  await page.locator(".rail").screenshot({ path: `${out}/closed-rail-${r}-${w}.png` });
  console.log(w, r, "closed:", (await page.locator(".closed-line").innerText()).replace(/\s+/g, " "));
  await axe(page, `${w} ${r} closed`);
  await page.getByRole("button", { name: "Check this case again" }).click();
  await page.locator(".check-again .cmd-line").first().waitFor({ timeout: 60000 });
  console.log(w, r, "check again:", (await page.locator("#check-again-out").innerText()).replace(/\s+/g, " ").slice(0, 400));
  await page.locator(".closed-line").screenshot({ path: `${out}/closed-check-${r}-${w}.png` });
  await page.locator(".see-fail summary").click();
  await page.getByRole("button", { name: "Check the altered copy" }).click();
  await page.locator(".see-fail .verify-problems").waitFor({ timeout: 60000 });
  console.log(w, r, "altered:", (await page.locator(".see-fail").innerText()).replace(/\s+/g, " ").slice(0, 400));
  await page.locator(".closed-line").screenshot({ path: `${out}/closed-fail-${r}-${w}.png` });
  await axe(page, `${w} ${r} checked again`);
  await page.screenshot({ path: `${out}/closed-page-${r}-${w}.png`, fullPage: true });
  await page.goto(`${base}/#/`);
  await page.waitForSelector("main h1");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${out}/worklist-closed-${w}.png` });
  console.log(w, "worklist closed marks:", await page.locator(".closed-status").count());
  await axe(page, `${w} worklist`);
  if (errs.length) { problems += errs.length; console.log("  page errors:", errs); }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
