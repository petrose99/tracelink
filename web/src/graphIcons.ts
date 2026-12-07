import type { KindKey } from "./graphStyle";

/* Icons inside the drawing's dots (4zx2; DESIGN.md The Neo4j Drawing Rule, "Icons"). Outline icons from Lucide
 * (https://lucide.dev, ISC licence; see web/THIRD-PARTY.md), copied as SVG path data on Lucide's 24-unit grid. Circles,
 * rectangles and polylines are written out as paths, so every icon is one list of path strings. No npm package: the
 * strings are stroked on Tracelink's own canvas layer (graphView.ts) and drawn as inline SVG in the legend chips. */

export type IconName = "building-2" | "user" | "globe" | "landmark" | "map-pin" | "stamp" | "handshake" | "banknote" |
  "package" | "receipt" | "file-text" | "book-open";

const circle = (cx: number, cy: number, r: number) => `M${cx - r} ${cy}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;

export const ICONS: Record<IconName, string[]> = {
  "building-2": [
    "M10 12h4", "M10 8h4", "M14 21v-3a2 2 0 0 0-4 0v3",
    "M6 10H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-2",
    "M6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16",
  ],
  user: ["M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2", circle(12, 7, 4)],
  globe: [circle(12, 12, 10), "M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20", "M2 12h20"],
  landmark: [
    "M10 18v-7", "M11.119 2.205a2 2 0 0 1 1.762 0l7.84 3.846A.5.5 0 0 1 20.5 7h-17a.5.5 0 0 1-.22-.949z",
    "M14 18v-7", "M18 18v-7", "M3 22h18", "M6 18v-7",
  ],
  "map-pin": [
    "M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0",
    circle(12, 10, 3),
  ],
  stamp: [
    "M14 13V8.5C14 7 15 7 15 5a3 3 0 0 0-6 0c0 2 1 2 1 3.5V13",
    "M20 15.5a2.5 2.5 0 0 0-2.5-2.5h-11A2.5 2.5 0 0 0 4 15.5V17a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1z",
    "M5 22h14",
  ],
  handshake: [
    "m11 17 2 2a1 1 0 1 0 3-3",
    "m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.88-3.88a3 3 0 0 0-4.24 0l-.88.88a1 1 0 1 1-3-3l2.81-2.81a5.79 5.79 0 0 1 7.06-.87l.47.28a2 2 0 0 0 1.42.25L21 4",
    "m21 3 1 11h-2", "M3 3 2 14l6.5 6.5a1 1 0 1 0 3-3", "M3 4h8",
  ],
  banknote: ["M4 6h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z", circle(12, 12, 2), "M6 12h.01M18 12h.01"],
  package: [
    "M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z",
    "M12 22V12", "M3.29 7L12 12L20.71 7", "m7.5 4.27 9 5.15",
  ],
  receipt: [
    "M12 17V7", "M16 8h-6a2 2 0 0 0 0 4h4a2 2 0 0 1 0 4H8",
    "M4 3a1 1 0 0 1 1-1 1.3 1.3 0 0 1 .7.2l.933.6a1.3 1.3 0 0 0 1.4 0l.934-.6a1.3 1.3 0 0 1 1.4 0l.933.6a1.3 1.3 0 0 0 1.4 0l.933-.6a1.3 1.3 0 0 1 1.4 0l.934.6a1.3 1.3 0 0 0 1.4 0l.933-.6A1.3 1.3 0 0 1 19 2a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1 1.3 1.3 0 0 1-.7-.2l-.933-.6a1.3 1.3 0 0 0-1.4 0l-.934.6a1.3 1.3 0 0 1-1.4 0l-.933-.6a1.3 1.3 0 0 0-1.4 0l-.933.6a1.3 1.3 0 0 1-1.4 0l-.934-.6a1.3 1.3 0 0 0-1.4 0l-.933.6a1.3 1.3 0 0 1-.7.2 1 1 0 0 1-1-1z",
  ],
  "file-text": [
    "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z",
    "M14 2v5a1 1 0 0 0 1 1h5", "M10 9H8", "M16 13H8", "M16 17H8",
  ],
  "book-open": [
    "M12 7v14",
    "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z",
  ],
};

const FIXED: Record<string, IconName> = {
  seed: "building-2", firm: "building-2", person: "user", foreign: "globe", account: "landmark", address: "map-pin",
  agent: "stamp", party: "handshake",
};
/** Record labels by their graph label: payments, customs entries, invoices, returns, ledger entries. */
const RECORD: [RegExp, IconName][] = [
  [/payment|transaction/i, "banknote"], [/declaration|customs/i, "package"], [/invoice/i, "receipt"],
  [/return|statement/i, "file-text"], [/ledger|entry/i, "book-open"],
];

/** The icon a kind draws inside its dot, or null (other graph labels: a plain coloured dot). */
export function iconOf(k: KindKey): IconName | null {
  if (!k.startsWith("l:")) return FIXED[k] ?? null;
  const label = k.slice(2);
  return RECORD.find(([re]) => re.test(label))?.[1] ?? null;
}

/** The icon as one Path2D on its 24-unit grid, made once per icon. */
const cache = new Map<IconName, Path2D>();
export function iconPath(name: IconName): Path2D {
  let p = cache.get(name);
  if (!p) {
    p = new Path2D();
    for (const d of ICONS[name]) p.addPath(new Path2D(d));
    cache.set(name, p);
  }
  return p;
}

/** The icon's share of the dot's diameter, and the smallest on-screen size it is drawn at. */
export const ICON_SHARE = 0.4, ICON_MIN_PX = 8;
