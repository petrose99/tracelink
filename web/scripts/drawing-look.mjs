// The drawing look's rules (4zx2), for tests/test_drawing_look.py: bundles web/src/graphStyle.ts + graphIcons.ts with
// esbuild (Vite's own) and prints what they decide, as JSON on stdout.
import { build } from "esbuild";
import { fileURLToPath } from "node:url";

const src = fileURLToPath(new URL("../src/", import.meta.url));
const entry = `
import { CASE_DIAMETER, DEFAULT_DIAMETER, HEAD, NODE_FONT, REL_FONT, REL_WIDTH, defaultStyle, hasDirection, nameLines,
  relGeometry, shortCaption, showsIcon } from "./graphStyle";
import { ICONS, iconOf } from "./graphIcons";
const measure = (s) => s.length * 6;   // 6px a character: 16 characters fit in 96px
const kinds = ["seed", "firm", "person", "foreign", "account", "address", "agent", "party",
  "l:Payment", "l:Declaration", "l:Invoice", "l:VatReturn", "l:CitReturn", "l:WhtReturn", "l:LedgerEntry", "l:Vessel"];
const geom = (arrow) => { const g = relGeometry({ x: 0, y: 0 }, { x: 200, y: 0 }, 25, 25, 0, 0, "Director", measure, arrow);
  return { end: g.pts[g.pts.length - 1].x, arrow: g.arrow, gap: g.gap }; };
out = {
  sizes: { node: DEFAULT_DIAMETER, case: CASE_DIAMETER, seedStyle: defaultStyle("seed").diameter, firmStyle: defaultStyle("firm").diameter,
    nodeFont: NODE_FONT, relFont: REL_FONT, relWidth: REL_WIDTH, head: HEAD },
  icons: Object.fromEntries(kinds.map((k) => [k, iconOf(k)])),
  iconNames: Object.keys(ICONS),
  names: { short: nameLines("Rosa Lima", measure), two: nameLines("Elm Minerals Trading Company", measure),
    long: nameLines("Northern Industrial Development Holdings of Norvale", measure), word: nameLines("Supercalifragilisticexpialidocious", measure) },
  arrows: Object.fromEntries(["Director", "Pays", "Same director", "Same bank account", "May be the same entry (record linkage)", "Holds this bank account"]
    .map((l) => [l, hasDirection({ label: l })]).concat([["check line", hasDirection({ label: "Shared clearing agent", directed: false })]])),
  icon: { at40: showsIcon(25, 0.4), at39: showsIcon(25, 0.39), at100: showsIcon(25, 1) },
  geom: { withHead: geom(true), noHead: geom(false) },
  // fx1: a long caption on a short line takes its short wording before any "…"; a long line keeps the whole caption.
  caption: { short: relGeometry({ x: 0, y: 0 }, { x: 150, y: 0 }, 25, 25, 0, 0, "Holds this bank account", measure, true).caption,
    long: relGeometry({ x: 0, y: 0 }, { x: 400, y: 0 }, 25, 25, 0, 0, "Holds this bank account", measure, true).caption,
    step: shortCaption("2 · At this address") },
};
`;
const r = await build({ stdin: { contents: `let out; ${entry}; globalThis.__out = out;`, resolveDir: src, loader: "ts" },
  bundle: true, write: false, format: "esm", platform: "neutral", logLevel: "silent" });
globalThis.localStorage = { getItem: () => null, setItem: () => {} };
await import(`data:text/javascript;base64,${Buffer.from(r.outputFiles[0].text).toString("base64")}`);
process.stdout.write(JSON.stringify(globalThis.__out));
