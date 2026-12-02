// 4y: point at a line of the case brief, see its records. On a case page: Brief me, then hover, press (mouse) and
// Enter (keyboard) a line; at 1440 the drawing beside the brief lights the line's records (its listbox options are
// selected) and Esc clears; at 390 a press opens the line's record list. Axe in the lit state; screenshots saved.
//   node scripts/claim-shots.mjs <base URL> <screenshot folder> [case ref, default NV-T-047]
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
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] } })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  if (v.length) errs.push(`${what}: axe ${v.join(", ")}`);
};
const lit = (page) => page.evaluate(() => ({
  dots: document.querySelectorAll(".brief-map [role=option][aria-selected=true]").length,
  say: document.querySelector(".brief-map-say")?.textContent ?? "",
  pressed: [...document.querySelectorAll(".claim-point")].filter((b) => b.getAttribute("aria-pressed") === "true").length,
}));
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: w > 500 ? 900 : 844 } });
  page.on("pageerror", (e) => errs.push(`${w}: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error" && !/GL Driver Message/.test(m.text())) errs.push(`${w} console: ${m.text()}`); });
  await page.goto(`${base}/#/case/${ref}`);
  await page.waitForSelector("main h1", { timeout: 15000 });
  await page.getByRole("button", { name: "Brief me", exact: true }).click();
  await page.waitForSelector(".brief-out .claim-point", { timeout: 180000 });
  // A kept brief comes back at once, under the pointer that pressed "Brief me": move it off so no line is hovered.
  await page.mouse.move(1, 1);
  await page.waitForTimeout(200);
  const lines = page.locator(".claim-point");
  const n = await lines.count();
  if (w > 1000) {
    await page.waitForSelector(".brief-map .rel-drawing", { timeout: 20000 });
    const idle = await lit(page);
    if (idle.dots || !/Point at a line/.test(idle.say)) errs.push(`${w}: drawing lit before any line was pointed at (${JSON.stringify(idle)})`);
    await lines.nth(0).hover();
    const hov = await lit(page);
    if (!hov.dots || !/Lit:/.test(hov.say)) errs.push(`${w}: hover lit nothing (${JSON.stringify(hov)})`);
    await page.mouse.move(5, 5);
    if ((await lit(page)).dots) errs.push(`${w}: hover did not clear`);
    await lines.nth(0).click();
    await page.mouse.move(5, 5);
    const pr = await lit(page);
    if (!pr.dots || pr.pressed !== 1) errs.push(`${w}: press did not keep the records lit (${JSON.stringify(pr)})`);
    console.log(`${w} pressed line 1 of ${n}: ${pr.dots} dots lit · ${pr.say}`);
    await page.locator(".brief-out").scrollIntoViewIfNeeded();
    await lines.nth(0).evaluate((el) => el.scrollIntoView({ block: "center" }));
    await page.mouse.move(5, 5);
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${shots}/claim-${ref}-${w}.png` });
    await axe(page, `${w} lit`);
    await page.keyboard.press("Escape");
    const esc = await lit(page);
    if (esc.dots || esc.pressed) errs.push(`${w}: Esc did not clear (${JSON.stringify(esc)})`);
    // Keyboard only: focus a line, Enter keeps it lit, Enter again clears.
    const k = Math.min(3, n - 1);
    await lines.nth(k).focus();
    await page.keyboard.press("Enter");
    const kb = await lit(page);
    if (!kb.dots || kb.pressed !== 1) errs.push(`${w}: Enter did not light line ${k + 1} (${JSON.stringify(kb)})`);
    console.log(`${w} Enter on line ${k + 1}: ${kb.dots} dots lit · ${kb.say}`);
    await page.keyboard.press("Enter");
    // The line keeps focus: the second Enter must still visibly clear the drawing.
    if ((await lit(page)).dots) errs.push(`${w}: second Enter left the records lit while the line has focus`);
    if (!/Point at or press any line/.test(await page.locator(".point-hint").textContent().catch(() => ""))) errs.push(`${w}: no hint that lines can be pointed at`);
    await page.locator("h1").first().focus().catch(() => {});
    await page.evaluate(() => document.activeElement?.blur());
    if ((await lit(page)).pressed) errs.push(`${w}: second Enter did not clear`);
  } else {
    if (await page.locator(".brief-map").count()) errs.push(`${w}: the drawing beside the brief shows on a phone`);
    await lines.nth(0).click();
    const list = page.locator(".claim-recs li");
    const m = await list.count();
    if (!m) errs.push(`${w}: press opened no record list`);
    console.log(`${w} pressed line 1: ${m} records listed · ${(await list.first().textContent().catch(() => ""))}`);
    await lines.nth(0).evaluate((el) => el.scrollIntoView({ block: "start" }));
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${shots}/claim-${ref}-${w}.png` });
    await axe(page, `${w} list open`);
    await page.keyboard.press("Escape");
    if (await page.locator(".claim-recs").count()) errs.push(`${w}: Esc did not close the record list`);
    const hs = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    if (hs) errs.push(`${w}: horizontal scroll`);
  }
  await page.close();
}
await browser.close();
for (const e of errs) console.log(`   ! ${e}`);
console.log(`problems: ${errs.length}`);
process.exitCode = errs.length ? 1 : 0;
