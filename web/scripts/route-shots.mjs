// Routes, second group (4zz): the deep link, the switcher, Follow the money, a payment row lighting its line, and
// "See the route" from "Why these firms are linked", at 1440 and 390, with axe on each state.
//   node scripts/route-shots.mjs <base> <outdir>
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
const fail = (m) => { problems++; console.log(`  ${m}`); };
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) fail(`${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`);
};
const panelShot = async (page, path) => {
  const el = page.locator(".rel-graph").first();
  await page.screenshot({ path });
};
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  // 1. the deep link opens the route on load, the drawing scrolled into view
  await page.goto(`${base}/#/case/NV-T-047?route=NV-T-048`);
  await page.waitForSelector(".route-steps", { timeout: 30000 }).catch(() => fail(`${w} deep link: no route panel`));
  await page.waitForTimeout(900);
  const title = await page.locator(".route-title").innerText().catch(() => "");
  const inView = await page.evaluate(() => { const r = document.querySelector(".rel-graph")?.getBoundingClientRect(); return !!r && r.top < innerHeight && r.bottom > 0; });
  console.log(w, "deep link:", JSON.stringify(title), "drawing in view:", inView);
  if (!inView) fail(`${w} deep link: drawing not scrolled into view`);
  await panelShot(page, `${out}/route-deeplink-${w}.png`);
  await axe(page, `${w} deep link`);
  // 2. the money route, one way, a payment lit
  await page.locator(".route-switch button", { hasText: "Through bank payments" }).click();
  await page.waitForTimeout(300);
  const money = page.locator(".route-money");
  if (!(await money.count())) fail(`${w}: no Follow the money row`);
  await money.locator("button[aria-label$='Zephyr Pharma to Elm Minerals']").click();
  const oneLine = await money.locator(".route-filter").evaluate((el) => new Set([...el.children].map((b) => Math.round(b.getBoundingClientRect().top))).size);
  if (oneLine !== 1) fail(`${w}: Follow the money's options sit on ${oneLine} lines`);
  await page.waitForTimeout(400);
  const names = await page.locator(".route-pick .route-switch button").allInnerTexts();
  const step = await page.locator(".route-step.current .route-text").innerText();
  console.log(w, "one way:", JSON.stringify(names), JSON.stringify(step));
  if (!/^Zephyr Pharma paid Elm Minerals/.test(step)) fail(`${w}: one-way step reads ${step}`);
  const pay = page.locator(".route-pay").first();
  if (await pay.count()) {
    await pay.click();
    await page.waitForTimeout(400);
    const pressed = await pay.getAttribute("aria-pressed");
    const status = await page.locator(".rel-graph [role=status], .rel-note, .note-live").allInnerTexts().catch(() => []);
    console.log(w, "payment lit:", pressed, JSON.stringify(status.filter((x) => x.includes("Payment")).slice(0, 1)));
    if (pressed !== "true") fail(`${w}: payment row not pressed`);
  }
  await panelShot(page, `${out}/route-money-${w}.png`);
  await axe(page, `${w} follow the money`);
  // 3. the other way leaves nothing on a filtered view? Either way brings both back
  await money.locator("button", { hasText: "Either way" }).click();
  await page.waitForTimeout(300);
  const back = await page.locator(".route-pick .route-switch button").count();
  if (back !== 2) fail(`${w}: Either way shows ${back} routes`);
  // 4. Close, then "See the route" from "Why these firms are linked"
  await page.locator("button", { hasText: "Close the route" }).click();
  await page.waitForTimeout(300);
  const hash = await page.evaluate(() => location.hash);
  if (hash.includes("route=")) fail(`${w}: closing kept ?route= in the address`);
  // fin1: a register entry on the case firm itself is already the whole route, so its line offers none.
  const own = await page.locator(".why-linked-list li").evaluateAll((lis) => lis.filter((li) => /is (director|owner)[^]*of NV-T-047\b/.test(li.textContent ?? "") && li.querySelector(".why-linked-route")).length);
  if (own) fail(`${w}: a register line on NV-T-047 itself still offers See the route`);
  const see = page.locator(".why-linked-route").first();
  if (!(await see.count())) fail(`${w}: no See the route on Why these firms are linked`);
  else {
    await see.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${out}/route-why-linked-${w}.png` });
    const label = await see.getAttribute("href");
    await see.click();
    await page.waitForSelector(".route-steps", { timeout: 15000 }).catch(() => fail(`${w}: See the route opened no route`));
    await page.waitForTimeout(600);
    console.log(w, "see the route:", label, JSON.stringify(await page.locator(".route-title").innerText().catch(() => "")));
    // a second click on the same link opens it again
    await page.locator("button", { hasText: "Close the route" }).click();
    await page.evaluate((h) => { location.hash = h; }, label);
    await see.click();
    await page.waitForSelector(".route-steps", { timeout: 15000 }).catch(() => fail(`${w}: second click opened no route`));
    await panelShot(page, `${out}/route-see-${w}.png`);
  }
  // 5. "See the route" on a Brief me line
  await page.goto(`${base}/#/case/NV-T-047`);
  await page.locator("button", { hasText: "Brief me" }).first().click();
  await page.waitForSelector(".brief-findings", { timeout: 60000 }).catch(() => fail(`${w}: no brief`));
  const br = page.locator(".brief-route");
  const nBr = await br.count();
  console.log(w, "brief lines with See the route:", nBr);
  if (!nBr) fail(`${w}: no See the route on a brief line`);
  else {
    await br.first().scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${out}/route-brief-${w}.png` });
    await axe(page, `${w} brief`);
    await br.first().click();
    await page.waitForSelector(".route-steps", { timeout: 15000 }).catch(() => fail(`${w}: brief See the route opened no route`));
    console.log(w, "brief route:", JSON.stringify(await page.locator(".route-title").innerText().catch(() => "")));
  }
  if (errs.length) fail(`${w} page errors: ${errs.join(" | ")}`);
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
