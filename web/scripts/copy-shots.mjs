// Screenshots of the case copy card (open and sealed) at 1440 and 390.
//   node scripts/copy-shots.mjs <base> <outdir> <openRef> <sealedRef>
import { createRequire } from "node:module";
import { existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const [base, out, ...refs] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  for (const r of refs) {
    await page.goto(`${base}/#/case/${r}`);
    await page.reload();
    const card = page.locator("section[aria-labelledby='copy-h']");
    await card.waitFor();
    await page.waitForFunction(() => !document.querySelector("section[aria-labelledby='copy-h'] [role=status]"), null, { timeout: 30000 });
    await card.locator("details > summary").first().click().catch(() => {});
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${out}/copy-${r}-${w}.png` });
    console.log(w, r, (await card.innerText()).replace(/\s+/g, " ").slice(0, 400));
  }
  await page.close();
}
await browser.close();
