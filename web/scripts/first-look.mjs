// pd1: before Next step shows, a case in Prepare is handed over and a case in Decide answers "Is there a risk to
// address?" (a record of the hit opened, then Yes). Shot scripts that need Next step call this after page.goto.
// A case without parts (an old copy, the static site) or one already past the first look goes straight on.
export async function toNextStep(page, wrong = "A contract or price list showing the dealings were at arm's length") {
  await page.waitForSelector("#next-h, #look-h, #handover-h", { timeout: 60000 });
  if (await page.locator("#handover-h").count()) {
    await page.fill("#handover-wrong", wrong);
    await page.click(".hand-over button[type=submit]");
    await page.waitForSelector("#next-h, #look-h", { timeout: 30000 });
  }
  if (await page.locator("#look-h").count() && !(await page.locator("#next-h").count())) {
    await page.locator("button.rec-open.mono").first().click();   // a record of the hit, in "Checks that fired"
    const yes = page.getByRole("button", { name: "Yes: work this case" });
    await page.waitForFunction(() => [...document.querySelectorAll(".first-look button")].some((x) => x.textContent === "Yes: work this case" && !x.disabled), null, { timeout: 15000 });
    await yes.click();
  }
  await page.waitForSelector("#next-h", { timeout: 30000 });
}
