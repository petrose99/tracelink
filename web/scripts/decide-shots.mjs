// Screenshots of the agent's suggestions card with the officer's part (4ze) at 1440 and 390.
//   node scripts/decide-shots.mjs <base> <outdir> <ref>...   (each case: the card as it stands, after opening its records)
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
    const card = page.locator("section[aria-labelledby='guess-h']");
    await card.waitFor();
    if (!(await card.locator("article.guess").count())) {
      await card.getByRole("button", { name: /Ask the AI agent/ }).click();
      await card.locator("article.guess, .guess-blocked").first().waitFor({ timeout: 60000 }).catch(() => null);
    }
    for (const c of await card.locator(".sugg-cites").all()) await c.click();
    for (const s of await card.locator(".sugg-ref").all()) await s.click();
    await card.screenshot({ path: `${out}/guesses-${r}-${w}.png` });
    console.log(w, r, (await card.innerText()).replace(/\s+/g, " ").slice(0, 300));
  }
  await page.close();
}
await browser.close();
