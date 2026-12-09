// The letter's second look (4zv part 3), at 1440 and 390, with axe on each state. Signs off, looks and closes for
// real: run it on a server with a throwaway cases folder (python server.py --cases /tmp/...), or on the static site.
//   1440: ask a colleague → the colleague's view from the link (own name refused, a change needs a line) → change
//         asked → Change the letter → sign off again ("needs a new look") → ask again → agreed → sent → closed.
//   390:  ask a colleague → "No second look: {reason}" → sent → closed.
//   node scripts/look-shots.mjs <base> <outdir> <ref at 1440> <ref at 390>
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
const text = async (page, sel) => (await page.locator(sel).first().innerText()).replace(/\s+/g, " ");

async function signOff(page, errs, edit) {
  const draftBtn = page.getByRole("button", { name: "Draft information request" });
  if ((await draftBtn.getAttribute("aria-expanded")) !== "true") await draftBtn.click();
  await page.waitForSelector(".letter-checks");
  await page.waitForTimeout(1200);
  if (await page.locator(".letter-checks li.fail").count()) {
    await page.getByRole("button", { name: "Edit the text" }).click();
    for (const li of await page.locator(".letter-recs li", { has: page.locator(".badge.amber") }).all()) await li.locator("input[type=checkbox]").uncheck();
    await page.getByRole("button", { name: "Show the letter" }).click();
  }
  if (edit) { await edit(); await page.getByRole("button", { name: "Show the letter" }).click(); }
  await page.getByRole("button", { name: "Sign off the letter" }).click();
  await page.waitForSelector("text=Letter signed off by", { timeout: 15000 }).catch(() => errs.push("not signed off"));
}

for (const [i, w] of [1440, 390].entries()) {
  const r = refs[i];
  const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${r}`);
  await toNextStep(page);
  await page.click("#brief-me");
  await page.waitForSelector(".brief-out", { timeout: 60000 }).catch(() => errs.push("no brief"));
  await signOff(page, errs);
  const shot = async (name) => { await page.locator(".next-step").screenshot({ path: `${out}/look-${name}-${r}-${w}.png` }); await axe(page, `${w} ${r} ${name}`); };
  await page.locator("summary", { hasText: "Ask for a second look anyway" }).click();
  await shot("0-signed");
  // asking the signer is refused
  await page.getByLabel("Who will look?").fill("Officer on this computer");
  await page.getByRole("button", { name: "Ask for a second look" }).click();
  await page.waitForSelector("text=A second look needs someone else", { timeout: 10000 }).catch(() => errs.push("asking the signer was not refused"));
  await page.getByLabel("Who will look?").fill("Lindiwe P.");
  await page.getByRole("button", { name: "Ask for a second look" }).click();
  await page.waitForSelector("text=Waiting for Lindiwe P.", { timeout: 10000 }).catch(() => errs.push("no waiting line"));
  if ((await page.getByRole("button", { name: "Mark as sent" }).getAttribute("aria-disabled")) !== "true") errs.push("Mark as sent not waiting on the look");
  await shot("1-asked");
  const link = await page.locator(".second-look-link").inputValue();
  if (!link.includes("?look=1")) errs.push(`bad look link ${link}`);
  console.log(w, r, "asked:", await text(page, ".second-look"));

  if (w === 1440) {
    // the colleague opens the link (same server, same browser storage on the static site)
    const rev = await ctx.newPage();
    rev.on("pageerror", (e) => errs.push(String(e)));
    await rev.goto(link);
    await rev.waitForSelector(".second-look-review", { timeout: 20000 }).catch(() => errs.push("no review view"));
    await rev.screenshot({ path: `${out}/look-2-review-${r}-${w}.png`, fullPage: false });
    await rev.locator(".second-look-review").screenshot({ path: `${out}/look-2b-review-card-${r}-${w}.png` });
    await axe(rev, `${w} ${r} review`);
    await rev.getByLabel("Your name").fill("officer on this computer");
    await rev.getByRole("button", { name: "Agree" }).click();
    await rev.waitForSelector("text=A second look needs someone else", { timeout: 10000 }).catch(() => errs.push("the signer's own look was not refused"));
    await rev.getByLabel("Your name").fill("Lindiwe P.");
    await rev.getByRole("button", { name: "Ask for a change" }).click();
    await rev.waitForSelector("text=Write one line on what should change", { timeout: 5000 }).catch(() => errs.push("a change without a line was not stopped"));
    await rev.getByLabel(/One line/).fill("Say in the first part which payments we mean");
    await rev.getByRole("button", { name: "Ask for a change" }).click();
    await rev.waitForSelector("text=No second look is waiting", { timeout: 10000 }).catch(() => errs.push("review result not shown"));
    await rev.close();
    await page.reload();
    await page.waitForSelector("text=asked for a change", { timeout: 15000 }).catch(() => errs.push("officer does not see the change asked"));
    if (await page.getByRole("button", { name: "Mark as sent" }).count()) errs.push("Mark as sent shown after a change was asked");
    await shot("3-change");
    await page.getByRole("button", { name: "Change the letter" }).click();
    await page.waitForTimeout(800);
    const editPart = async () => {      // the change the colleague asked for: the same text signed again keeps their result
      if (!(await page.getByLabel("Why we are writing").count())) await page.getByRole("button", { name: "Edit the text" }).click();
      const why = page.getByLabel("Why we are writing");
      await why.fill(`${await why.inputValue()} The payments we mean are listed under question 1.`);
    };
    if (!(await page.locator(".letter-checks").count())) {       // after a reload the brief is made again first
      await page.click("#brief-me");
      await page.waitForSelector(".brief-out", { timeout: 60000 });
      await signOff(page, errs, editPart);
    } else {
      await editPart();
      await page.getByRole("button", { name: "Show the letter" }).click().catch(() => {});
      await page.getByRole("button", { name: "Sign off the letter" }).click();
    }
    await page.waitForSelector("text=It needs a new look", { timeout: 15000 }).catch(() => errs.push("no 'needs a new look' after the change"));
    await shot("4-stale");
    await page.getByRole("button", { name: "Ask Lindiwe P. again" }).click();
    await page.waitForSelector("text=Waiting for Lindiwe P.", { timeout: 10000 });
    const rev2 = await ctx.newPage();
    await rev2.goto(link);
    await rev2.waitForSelector(".second-look-review", { timeout: 20000 });
    await rev2.getByLabel("Your name").fill("Lindiwe P.");
    await rev2.getByRole("button", { name: "Agree" }).click();
    await rev2.waitForSelector("text=No second look is waiting", { timeout: 10000 }).catch(() => errs.push("agree not shown"));
    await rev2.close();
    await page.reload();
    await page.waitForSelector("text=agreed.", { timeout: 15000 }).catch(() => errs.push("officer does not see the agreement"));
    await shot("5-agreed");
    await page.click("#brief-me");          // closing wants the brief read on this page (4zq), and the page was reloaded
    await page.waitForSelector(".brief-out", { timeout: 60000 });
  } else {
    await page.locator("summary", { hasText: "No one else can look" }).click();
    await page.getByLabel("No second look:").fill("One officer in this demo");
    await page.getByRole("button", { name: "Record why" }).click();
    await page.waitForSelector("text=No second look: “One officer", { timeout: 10000 }).catch(() => errs.push("no waiver line"));
    await shot("5-waived");
  }
  await page.getByRole("button", { name: "Mark as sent" }).click();
  await page.waitForSelector("text=please answer by", { timeout: 15000 }).catch(() => errs.push("not sent"));
  await shot("6-sent");
  if (!(await page.locator("#close-form").count())) await page.getByRole("button", { name: "Close the case" }).first().click();
  await page.waitForSelector("#close-form");
  await page.getByLabel("Information request sent").check();
  await page.locator("#close-form input[type=text]").first().fill("Asked the firm for the contracts behind the payments");
  for (const n of await page.locator(".close-notes input[type=text]").all()) await n.fill("Left for the reply");
  await page.waitForTimeout(800);
  if (await page.locator("#close-form button[type=submit]").isDisabled()) console.log("  close blocked:", await text(page, "#close-form"));
  await page.locator("#close-form button[type=submit]").click({ timeout: 5000 });
  await page.getByRole("button", { name: "Close and seal" }).click();
  await page.waitForSelector(".closed-line", { timeout: 30000 }).catch(() => errs.push("not closed"));
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `${out}/look-7-closed-${r}-${w}.png`, fullPage: true });
  const closed = await text(page, ".closed-line");
  console.log(w, r, "closed:", closed);
  if (!(w === 1440 ? /second look by Lindiwe P\., [^,]+, agreed/ : /no second look: "One officer in this demo"/).test(closed)) errs.push("the closed line does not show the look");
  await axe(page, `${w} ${r} closed`);
  if (errs.length) { problems += errs.length; console.log("  problems:", errs); }
  await ctx.close();
}
await browser.close();
console.log(`problems: ${problems}`);
