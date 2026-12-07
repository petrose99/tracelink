// The drawing's look (4zx2): NV-T-047's case drawing at 40%, 80% and 100% zoom, at 1440 and 390, with axe on each
// page, plus a paint benchmark on a made-up 2,000-dot, 2,500-line drawing (the 10% budget of research 87).
//   node scripts/drawing-shots.mjs <base> <outdir> [--tag before|after] [--bench-only]
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const args = process.argv.slice(2);
const [base, out] = args;
const tag = args.includes("--tag") ? args[args.indexOf("--tag") + 1] : "after";
const benchOnly = args.includes("--bench-only");
const ref = "NV-T-047";
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: exe });
let problems = 0;
const axe = async (page, what) => {
  await page.addScriptTag({ content: axeSrc });
  const v = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map((x) => `${x.id}: ${x.nodes.length}`));
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (v.length || scroll) { problems += v.length + (scroll ? 1 : 0); console.log(`  ${what}: axe ${JSON.stringify(v)}${scroll ? " + horizontal scroll" : ""}`); }
};
const frame = (page) => page.evaluateHandle(() => [...document.querySelectorAll("*")].find((e) => e.neoGraph));

for (const w of [1440, 390]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const errs = [];
  page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(`${base}/#/case/${ref}`);
  await page.waitForFunction(() => [...document.querySelectorAll("*")].some((e) => e.neoGraph && e.neoGraph.keys().length), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  const el = await frame(page);
  await el.asElement().scrollIntoViewIfNeeded();
  if (!benchOnly) {
    await axe(page, `${w} case page`);
    for (const z of [1, 0.8, 0.4]) {
      await page.evaluate(([e, z]) => { const v = e.neoGraph; v.fit(false); v.zoomBy(z / v.scale()); }, [el, z]);
      await page.waitForTimeout(700);
      const box = await el.asElement().boundingBox();
      await page.screenshot({ path: `${out}/drawing-${tag}-${w}-${Math.round(z * 100)}.png`, clip: box });
    }
  }
  if (w === 1440) {
    // 2,000 dots in 8 kinds, 2,500 lines (a fifth of them "Same …"), painted 40 times at fit and at 100%.
    const r = await page.evaluate((e) => {
      const v = e.neoGraph;
      const sw = [{ fill: "#1D4F91", border: "#143765", text: "#FFFFFF" }, { fill: "#157347", border: "#0E5031", text: "#FFFFFF" },
        { fill: "#0F766E", border: "#0A524D", text: "#FFFFFF" }, { fill: "#D8D2C4", border: "#9A9383", text: "#232733" }];
      const icons = ["building-2", "user", "landmark", "map-pin"];
      const nodes = Array.from({ length: 2000 }, (_, i) => ({ key: `b${i}`, caption: `Firm number ${i} Holdings`, r: 25, swatch: sw[i % 4],
        title: `Firm ${i}`, icon: icons[i % 4], kind: "firm", isCase: i === 0 }));
      let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      const links = Array.from({ length: 2500 }, (_, i) => { const a = Math.floor(rnd() * 2000), b = (a + 1 + Math.floor(rnd() * 40)) % 2000;
        return { key: `l${i}`, from: `b${a}`, to: `b${b}`, caption: i % 5 ? "Holds this bank account" : "Same director", arrow: i % 5 !== 0 }; });
      const pos = {};
      nodes.forEach((n, i) => { pos[n.key] = [(i % 50) * 140, Math.floor(i / 50) * 140]; });
      v.setData(nodes, links, null);
      v.place(pos, []);
      const time = (zoom) => {
        v.fit(false);
        if (zoom) v.zoomBy(zoom / v.scale());
        v.paint();
        const t0 = performance.now();
        for (let k = 0; k < 150; k++) v.paint();
        return (performance.now() - t0) / 150;
      };
      const fit = time(0), at100 = time(1), at50 = time(0.5);
      return { fit, at100, at50, scaleFit: v.scale() };
    }, el);
    console.log(`bench ${tag}: ms per paint, fit ${r.fit.toFixed(2)}, 50% ${r.at50.toFixed(2)}, 100% ${r.at100.toFixed(2)}`);
  }
  if (errs.length) { problems += errs.length; console.log(`  ${w} page errors: ${errs.join(" | ")}`); }
  await page.close();
}
await browser.close();
console.log(`problems: ${problems}`);
