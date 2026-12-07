import type { DrawEdge, DrawKind } from "./data";
import { ICON_MIN_PX, ICON_SHARE, iconPath, type IconName } from "./graphIcons";

/* The drawing style (research 85, principles P1–P8; DESIGN.md The Drawing Rule): a property-graph look (round dots,
 * captions inside, arrowed lines) drawn by our own code with Tracelink's own colours. No Neo4j code or palette is used
 * and nothing here implies Neo4j's endorsement. Everything is drawn in layout units (pixels at zoom 1): one canvas
 * transform scales the whole picture. The drawing look (4zx2, drawing-look-ux.md): an outline icon inside each dot,
 * the name under it, the case larger with a "This case" line, arrows only on lines with a direction, 1.5px grey
 * shafts with 10px captions. */

export const NODE_R = 25;                 // diameter 50px
export const NODE_BORDER = 2;
export const CASE_BORDER = 4;            // the case dot's thicker ring
export const NODE_FONT = 11;            // the name, under the dot
export const NAME_WIDTH = 96, NAME_LINES = 2, NAME_GAP = 4, NAME_LINE = 13, NAME_HALO = 2;
export const NAME_TEXT = "#232733";     // 14.9:1 on white
export const CASE_LINE = "This case";   // the case dot's second caption line, weight 500
export const REL_WIDTH = 1.5;
export const REL_COLOR = "#8A909C";       // 3.2:1 on white
export const REL_FONT = 10;
export const REL_PAD = 3;
export const REL_TEXT = "#232733";        // 14.9:1 on white
export const HEAD = 9;                    // arrowhead width = length, for a 1.5px shaft
export const DEFLECTION_STEP = 30;        // degrees between parallel lines
export const DEFLECTION_MAX = 150;
export const RING_GAP = 4, RING_WIDTH = 8;  // ring at r + 4, 8px stroke → covers r..r+8
export const REL_BAND = 16;               // hover/selection band along a line
/* Halos round a hovered, focused or selected dot (and bands along a line). Opaque, so the pale blue reads the same on
 * any fill; selection is a pale form of the case's orange. */
export const HOVER = "#CFDDEF";
export const FOCUS = "#9DB8DB";         // keyboard focus: the hover halo, stronger so it is seen
export const SELECTED = "#F5C9B3";
export const ZOOM_MIN = 0.1, ZOOM_MAX = 2, ZOOM_FIT_PAD = 0.05;
/* Captions are drawn only while they can be read (P8): below these on-screen sizes they are left out whole, as Neo4j
 * NVL and Explore do when zoomed out, and come back on zoom-in. Desktop keeps 5 px. Phones (step 14) need more: an
 * expand there left 5 px specks, so dot captions (10 units) go below 70% zoom and line captions (8 units) below 75%. */
/** The phone breakpoint the graph page uses (drawing, time strip, Cypher cheat sheet); matches styles.css 760 px. */
export const PHONE_MEDIA = "(max-width: 760px)";
export const MIN_CAPTION_PX = 5;
/** Line captions are drawn while they are 6px or more on screen (4zx2). */
export const REL_CAPTION_MIN_PX = 6;
export const PHONE_NODE_CAPTION_MIN_PX = 7;
export const PHONE_REL_CAPTION_MIN_PX = 6;
/** On a phone, a fit after an expand stops here (dot captions 8 px, line captions 6.4 px) and pans to the new dots
 * instead of zooming out further; the rest of the drawing is reached by panning. */
export const READABLE_FIT = 0.8;
export const FADED_ALPHA = 0.18;          // what hover leaves outside the neighbourhood (P17)
export const FONT_FAMILY = "Roboto, system-ui, sans-serif";
export const SIZE_STEPS = [20, 35, 50, 65, 80];   // diameters offered by the style editor

export interface Swatch { fill: string; border: string; text: string; width?: number }
/** A drawing kind, the case itself, or a graph label the drawing has no kind for ("l:VatReturn"): each such label is
 * its own kind; record labels (returns, payments, declarations, invoices, ledger entries) share the records grey. */
export type KindKey = DrawKind | "seed" | `l:${string}`;

/** The palette (fill, darker border, caption text). 0–8 are the fixed kinds; 9–23 a muted cycle for other graph labels.
 * Only the case is orange. Captions are WCAG AA (4.5:1) on their fill, borders 3:1 on the white frame (WCAG 1.4.11);
 * ratios below. The case fill is #F05A28 lightened a little (#F26535) so its dark caption passes (4.4 → 4.75:1), and the
 * address border #A39C8C darkened to #9A9383 (2.7 → 3.05:1), hues kept. The index is what a viewer's saved style
 * stores: append, never reorder (the saved-style key went to v2 when this palette replaced the first one). */
export const PALETTE: Swatch[] = [
  { fill: "#F26535", border: "#9F3309", text: "#232733", width: CASE_BORDER },  //  0 this case: caption 4.75, border 7.1
  { fill: "#1D4F91", border: "#143765", text: "#FFFFFF" },   //  1 firm: caption 8.1, border 11.9
  { fill: "#157347", border: "#0E5031", text: "#FFFFFF" },   //  2 person: caption 5.9, border 9.5
  { fill: "#6B2E5F", border: "#4A2042", text: "#FFFFFF" },   //  3 party abroad: caption 9.6, border 13.3
  { fill: "#0F766E", border: "#0A524D", text: "#FFFFFF" },   //  4 bank account: caption 5.5, border 9.0
  { fill: "#D8D2C4", border: "#9A9383", text: "#232733" },   //  5 address: caption 9.9, border 3.05
  { fill: "#E3E6EB", border: "#8A909C", text: "#232733" },   //  6 records: caption 11.9, border 3.2
  { fill: "#4B5D73", border: "#344150", text: "#FFFFFF" },   //  7 trading partner: caption 6.7, border 10.4
  { fill: "#5B4B8A", border: "#3F3460", text: "#FFFFFF" },   //  8 clearing agent: caption 7.5, border 11.2
  { fill: "#3E6B8A", border: "#2B4A60", text: "#FFFFFF" },   //  9 steel: caption 5.7, border 9.3
  { fill: "#5E6E2F", border: "#414D20", text: "#FFFFFF" },   // 10 moss: caption 5.6, border 9.1
  { fill: "#8C4A5A", border: "#62333E", text: "#FFFFFF" },   // 11 rose: caption 6.5, border 10.2
  { fill: "#2F5D50", border: "#204138", text: "#FFFFFF" },   // 12 pine: caption 7.5, border 11.2
  { fill: "#B4C3D3", border: "#6F7882", text: "#232733" },   // 13 pale steel: caption 8.3, border 4.5
  { fill: "#C3CFB0", border: "#78806D", text: "#232733" },   // 14 pale sage: caption 9.1, border 4.1
  { fill: "#CDBFD8", border: "#7F7685", text: "#232733" },   // 15 pale lilac: caption 8.5, border 4.3
  { fill: "#A9CFCA", border: "#68807D", text: "#232733" },   // 16 pale teal: caption 8.8, border 4.2
  { fill: "#EADFB0", border: "#8B856B", text: "#232733" },   // 17 pale straw: caption 11.1, border 3.7
  { fill: "#3D4451", border: "#2A2F38", text: "#FFFFFF" },   // 18 charcoal: caption 9.8, border 13.4
  { fill: "#7B5C7E", border: "#564058", text: "#FFFFFF" },   // 19 mauve: caption 5.7, border 9.3
  { fill: "#7A6E2E", border: "#554D20", text: "#FFFFFF" },   // 20 olive gold: caption 5.1, border 8.4
  { fill: "#A3B18A", border: "#656D55", text: "#232733" },   // 21 sage: caption 6.5, border 5.4
  { fill: "#9AA8C8", border: "#5F687C", text: "#232733" },   // 22 periwinkle: caption 6.2, border 5.6
  { fill: "#B8B2A7", border: "#726E67", text: "#232733" },   // 23 stone: caption 7.1, border 5.1
];

const FIXED_NAME: Record<DrawKind | "seed", string> = {
  seed: "This case", firm: "Firm", account: "Bank account", address: "Address", person: "Person",
  foreign: "Party abroad", party: "Trading partner", agent: "Clearing agent",
};
export const KIND_ORDER: KindKey[] = ["seed", "firm", "account", "address", "person", "foreign", "party", "agent"];
const isLabelKey = (k: KindKey): k is `l:${string}` => k.startsWith("l:");

export type CaptionKey = "name" | "ref" | "kind";
/** A style rule per kind (P19): colour, diameter, caption, and optionally size by "other taxpayers linked". */
export interface KindStyle { color: number; diameter: number; caption: CaptionKey; sizeByCount: boolean }
const DEFAULT_COLOR: Record<DrawKind | "seed", number> = { seed: 0, firm: 1, person: 2, foreign: 3, account: 4, address: 5, party: 7, agent: 8 };
export const RECORDS_COLOR = 6;
/** Records: the evidence a link rests on (payments, customs declarations, returns, invoices, ledger entries). */
export const isRecordLabel = (label: string) => /return|payment|declaration|customs|invoice|ledger|entry|transaction|statement|evidence|record/i.test(label);

/* Graph labels with no drawing kind: records take the records grey; any other label gets a colour of the muted cycle
 * (9–23) in order of first appearance, then round the fixed kinds' colours once those run out; never the case's
 * orange or the records grey by default. The order and the everyday names are kept per viewer (localStorage, like the
 * style rules), so a label keeps its colour across cases, the search, the legend and reloads. */
const LABELS_KEY = "tracelink.graph.labelColours.v1";
type LabelReg = { order: string[]; names: Record<string, string> };
const labelReg: LabelReg = (() => {
  try {
    const r = JSON.parse(localStorage.getItem(LABELS_KEY) ?? "null");
    if (r && Array.isArray(r.order) && r.order.every((x: unknown) => typeof x === "string") && r.names && typeof r.names === "object")
      return { order: r.order, names: r.names };
  } catch { /* no storage: colours still follow first appearance in this tab */ }
  return { order: [], names: {} };
})();
const saveReg = () => { try { localStorage.setItem(LABELS_KEY, JSON.stringify(labelReg)); } catch { /* ignore */ } };
const ORDER = [...PALETTE.keys()].filter((i) => i > 8).concat([7, 8, 2, 4, 5, 1, 3]);
/** Note a graph label (and its everyday word) so it has a colour; idempotent. */
export function noteLabel(label: string, name?: string | null): void {
  let dirty = false;
  if (!labelReg.order.includes(label)) { labelReg.order.push(label); dirty = true; }
  if (name && labelReg.names[label] !== name) { labelReg.names[label] = name; dirty = true; }
  if (dirty) saveReg();
}
function labelColor(label: string): number {
  if (isRecordLabel(label)) return RECORDS_COLOR;
  noteLabel(label);
  const i = labelReg.order.filter((l) => !isRecordLabel(l)).indexOf(label);
  return ORDER[i % ORDER.length];
}
/** "VatReturn" → "Vat return", unless the schema gave a word ("VAT return"). */
export const labelWord = (label: string): string => {
  if (labelReg.names[label]) return labelReg.names[label];
  const w = label.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return w.charAt(0).toUpperCase() + w.slice(1);
};
/** The everyday name of a kind ("Firm", "This case", "VAT return"). */
export const kindName = (k: KindKey): string => (isLabelKey(k) ? labelWord(k.slice(2)) : FIXED_NAME[k]);
const defaultColor = (k: KindKey): number => (isLabelKey(k) ? labelColor(k.slice(2)) : DEFAULT_COLOR[k]);
/** Every kind starts at 50px (Neo4j's default); the name sits under the dot, so the dot no longer has to hold it. */
export const DEFAULT_DIAMETER = 50;
/** The case dot is 1.3 times the others (4zx2): one of the four things that set it apart, with the orange fill, the
 * 4px border and the "This case" line. */
export const CASE_DIAMETER = 65;
export const defaultStyle = (k: KindKey): KindStyle => ({ color: defaultColor(k), diameter: k === "seed" ? CASE_DIAMETER : DEFAULT_DIAMETER, caption: "name", sizeByCount: false });
export type StyleRules = Partial<Record<string, KindStyle>>;
export const styleOf = (rules: StyleRules, k: KindKey): KindStyle => rules[k] ?? defaultStyle(k);
export const swatchOf = (rules: StyleRules, k: KindKey): Swatch => PALETTE[styleOf(rules, k).color] ?? PALETTE[0];

/** The radius a rule gives a node: its diameter, or (size by count) from the smallest step up to it with the count. */
export function radiusOf(s: KindStyle, count: number | null, maxCount: number): number {
  if (!s.sizeByCount || !maxCount) return s.diameter / 2;
  const lo = SIZE_STEPS[0] / 2, hi = Math.max(s.diameter / 2, lo + 10);
  return lo + ((hi - lo) * Math.sqrt(Math.max(0, count ?? 0))) / Math.sqrt(maxCount);   // area grows with the value
}

export const nodeFont = (size = NODE_FONT) => `${size}px ${FONT_FAMILY}`;

/* ---------- Node captions: fitted inside the circle (P2) ---------- */

export interface CaptionLine { text: string; y: number }

/** Lay a caption out inside a circle of radius r: try 1, 2, 3… lines, each no wider than the circle at that height,
 * filling words greedily; the first count that holds every word wins. If none does, the most lines that fit are used
 * and the last one ends in "…". Words are never split across lines. */
export function fitCaption(text: string, r: number, font: number, measure: (s: string) => number): CaptionLine[] {
  const budget = Math.floor((Math.PI * r * r) / (font * font));       // about as many characters as the area holds
  // Words, plus a break after each hyphen ("NV-T-" / "042"): a piece glued to the one before it has no space.
  // Over budget: cut at the last whole word and mark the cut.
  const cut = text.length > budget ? `${text.slice(0, budget).replace(/\s+\S*$/, "")}…` : text;
  const pieces = cut.split(/\s+/).filter(Boolean)
    .flatMap((w) => w.split(/(?<=-)(?=.)/).map((p, i) => ({ p, glued: i > 0 })));
  const words = pieces.map((x) => x.p);
  const join = (line: string, i: number) => (line ? `${line}${pieces[i].glued ? "" : " "}${words[i]}` : words[i]);
  if (!words.length || r < font) return [];
  const maxLines = Math.max(1, Math.floor((2 * r) / font) - 1);
  const room = (count: number, i: number) => {
    const top = (i - count / 2) * font, bottom = top + font;          // the line's band, relative to the centre
    const d = Math.min(Math.max(Math.abs(top), Math.abs(bottom)), r);
    return { y: bottom - font * 0.2, width: 2 * Math.sqrt(r * r - d * d) - 4 };
  };
  const fill = (count: number) => {
    const lines: (CaptionLine & { width: number })[] = [];
    let w = 0;
    for (let i = 0; i < count; i++) {
      const { y, width } = room(count, i);
      let line = "";
      while (w < words.length && measure(join(line, w)) <= width) { line = join(line, w); w++; }
      lines.push({ text: line, y, width });
    }
    return { lines, used: w };
  };
  let best = fill(1);
  for (let count = 1; count <= maxLines; count++) {
    const f = fill(count);
    const full = f.lines.every((l) => l.text);
    if (f.used === words.length && full) return f.lines.map(({ text, y }) => ({ text, y }));
    if (full) best = f;
  }
  const out = best.lines.filter((l) => l.text);
  const tail = out.length ? out[out.length - 1] : { ...room(1, 0), text: "" };
  let next = words[best.used] ?? "";
  let t = tail.text;
  while (next.length > 1 && measure(`${t} ${next}…`.trim()) > tail.width) next = next.slice(0, -1);
  t = next.length > 1 ? `${t} ${next}…`.trim() : `${t}…`;
  while (t.length > 2 && measure(t) > tail.width) t = `${t.slice(0, -2)}…`;
  if (!out.length) return [{ text: t, y: tail.y }];
  out[out.length - 1] = { ...tail, text: t };
  return out.map(({ text, y }) => ({ text, y }));
}

/** Whether a line has a direction worth an arrowhead (4zx2): not a "Same …" line, a possible match, or a check drawn
 * between two firms (the server marks those `directed: false`). */
export const hasDirection = (e: Pick<DrawEdge, "label" | "directed">): boolean =>
  e.directed !== false && !/^(same |may be the same)/i.test(e.label);

/* ---------- Names under the dots (4zx2) ---------- */

/** A dot's name laid out under it: at most NAME_LINES lines no wider than NAME_WIDTH, words kept whole where they fit,
 * the last line ending in "…" when the name is longer. `y` is the baseline below the dot's rim. */
export function nameLines(text: string, measure: (s: string) => number): CaptionLine[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let i = 0;
  const cutTo = (t: string) => { while (t.length > 1 && measure(`${t}…`) > NAME_WIDTH) t = t.slice(0, -1); return `${t.trimEnd()}…`; };
  while (i < words.length && lines.length < NAME_LINES) {
    let line = words[i];
    if (measure(line) > NAME_WIDTH) { lines.push(cutTo(line)); i++; continue; }
    i++;
    while (i < words.length && measure(`${line} ${words[i]}`) <= NAME_WIDTH) line = `${line} ${words[i++]}`;
    if (i < words.length && lines.length + 1 === NAME_LINES) line = measure(`${line}…`) <= NAME_WIDTH ? `${line}…` : cutTo(line);
    lines.push(line);
  }
  return lines.map((t, k) => ({ text: t, y: NAME_GAP + NODE_FONT * 0.8 + k * NAME_LINE }));
}

/** How far below its centre a dot's caption reaches (layout units): the fit keeps names inside the frame. */
export const nameDepth = (r: number, lines: number) => r + NAME_GAP + lines * NAME_LINE + 2;

/* ---------- Relationship geometry (P3–P6) ---------- */

export interface Pt { x: number; y: number }
export interface RelGeom {
  /** The line's centre path, sampled from the source's rim to the arrow tip on the target's rim. */
  pts: Pt[];
  /** Cumulative length at each point. */
  len: number[];
  /** Caption anchor, its angle (radians, turned to read left to right) and the gap it cuts in the shaft. */
  mid: Pt; angle: number; caption: string; gap: number;
  /** The whole caption, before any cut: shown on hover, focus or selection when `caption` is shorter (step 15). */
  full: string;
  loop: boolean;
  /** An arrowhead at the end: only where the link has a direction (no head on "Same …" lines). */
  arrow: boolean;
}

const sub = (a: Pt, b: Pt) => ({ x: a.x - b.x, y: a.y - b.y });
const add = (a: Pt, b: Pt) => ({ x: a.x + b.x, y: a.y + b.y });
const mul = (a: Pt, k: number) => ({ x: a.x * k, y: a.y * k });
const norm = (a: Pt) => { const l = Math.hypot(a.x, a.y) || 1; return { x: a.x / l, y: a.y / l }; };
const turn = (a: Pt, t: number) => ({ x: a.x * Math.cos(t) - a.y * Math.sin(t), y: a.x * Math.sin(t) + a.y * Math.cos(t) });

function cumulative(pts: Pt[]): number[] {
  const out = [0];
  for (let i = 1; i < pts.length; i++) out.push(out[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y));
  return out;
}

/** The point and direction at arc length s along a sampled path. */
export function along(pts: Pt[], len: number[], s: number): { p: Pt; dir: Pt } {
  let i = 1;
  while (i < len.length - 1 && len[i] < s) i++;
  const a = pts[i - 1], b = pts[i];
  const seg = len[i] - len[i - 1] || 1;
  const t = Math.max(0, Math.min(1, (s - len[i - 1]) / seg));
  return { p: add(a, mul(sub(b, a), t)), dir: norm(sub(b, a)) };
}

/** Bends (degrees) for n lines between one pair: the middle one straight, the others 30° apart, at most 150° in all. */
export function fanOut(n: number): number[] {
  if (n <= 1) return [0];
  const mid = (n - 1) / 2;
  const step = Math.min(DEFLECTION_STEP, DEFLECTION_MAX / (n - 1));
  return Array.from({ length: n }, (_, i) => step * (i - mid));
}

/** The middle of the widest free gap around a node, given the directions (radians) of its other lines. */
export function widestGap(angles: number[]): number {
  if (!angles.length) return -Math.PI / 2;   // straight up
  const a = [...angles].map((x) => ((x % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)).sort((p, q) => p - q);
  let best = 0, at = 0;
  for (let i = 0; i < a.length; i++) {
    const next = i + 1 < a.length ? a[i + 1] : a[0] + 2 * Math.PI;
    if (next - a[i] > best) { best = next - a[i]; at = a[i] + best / 2; }
  }
  return at;
}

const bezier2 = (s: Pt, c: Pt, e: Pt, n: number) => Array.from({ length: n + 1 }, (_, i) => {
  const t = i / n, v = 1 - t;
  return { x: v * v * s.x + 2 * v * t * c.x + t * t * e.x, y: v * v * s.y + 2 * v * t * c.y + t * t * e.y };
});
const bezier3 = (p0: Pt, c1: Pt, c2: Pt, p3: Pt, n: number) => Array.from({ length: n + 1 }, (_, i) => {
  const s = i / n, u = 1 - s;
  return {
    x: u * u * u * p0.x + 3 * u * u * s * c1.x + 3 * u * s * s * c2.x + s * s * s * p3.x,
    y: u * u * u * p0.y + 3 * u * u * s * c1.y + 3 * u * s * s * c2.y + s * s * s * p3.y,
  };
});

/** One relationship's geometry: straight, bent (bend ≠ 0, leaving each rim at that angle) or a loop on the rim. */
export function relGeometry(a: Pt, b: Pt | null, ra: number, rb: number, bendDeg: number, loopAt: number,
  caption: string, measure: (s: string) => number, arrow = true): RelGeom {
  let pts: Pt[];
  const loop = !b;
  if (!b) {
    const w = (15 * Math.PI) / 180;
    const ray = (t: number, r: number) => add(a, mul({ x: Math.cos(t), y: Math.sin(t) }, r));
    pts = bezier3(ray(loopAt - w, ra), ray(loopAt - 3 * w, ra + 40), ray(loopAt + 3 * w, ra + 40), ray(loopAt + w, ra), 24);
  } else {
    const u = norm(sub(b, a));
    const d = (bendDeg * Math.PI) / 180;
    const s = add(a, mul(turn(u, d), ra));
    const e = add(b, mul(turn(mul(u, -1), -d), rb));
    if (Math.abs(bendDeg) < 1e-6) pts = [s, e];
    else {
      const chord = sub(e, s);
      const half = Math.hypot(chord.x, chord.y) / 2;
      const n = norm({ x: -chord.y, y: chord.x });
      pts = bezier2(s, add(add(s, mul(chord, 0.5)), mul(n, half * Math.tan(d))), e, 24);
    }
  }
  const len = cumulative(pts);
  const total = len[len.length - 1];
  const { p, dir } = along(pts, len, total / 2);
  let angle = Math.atan2(dir.y, dir.x);
  if (angle > Math.PI / 2 || angle < -Math.PI / 2) angle += Math.PI;   // never upside down
  if (loop) {
    // The caption sits outside the loop's far end, level, with no gap.
    return { pts, len, mid: add(p, mul(norm(sub(p, a)), REL_FONT)), angle: 0, caption, gap: 0, full: caption, loop, arrow };
  }
  // The caption is cut to the shaft (the line less its head) and dropped when even "x…" does not fit. A long caption
  // that does not fit first tries its short wording (fx1), so a short line reads "Holds account", not "Holds this bank acco…".
  const shaft = total - (arrow ? HEAD : 0) - 4;
  let text = caption, w = measure(text) + 2 * REL_PAD;
  if (w > shaft) { text = shortCaption(caption); w = measure(text) + 2 * REL_PAD; }
  while (w > shaft && text.length > 2) { text = `${text.slice(0, -2).trimEnd()}…`; w = measure(text) + 2 * REL_PAD; }
  if (w > shaft) { text = ""; w = 0; }
  return { pts, len, mid: p, angle, caption: text, gap: w, full: caption, loop, arrow };
}

/** The short wording of the long line captions, used on the drawing only when the whole caption does not fit its line
 * (the hover callout, legend and table keep the whole caption). */
const SHORT: [string, string][] = [
  ["Holds this bank account", "Holds account"], ["At this address", "Address"],
  ["Cleared by (clearing agent)", "Clearing agent"], ["Related party (company income tax return)", "Related party"],
  ["Named as related party", "Related party"], ["Paid abroad (withholding tax return)", "Paid abroad"],
  ["Reported as paid abroad", "Paid abroad"], ["Charged to (taxpayer account)", "Charged to"],
  ["Lives at (company register)", "Lives at"], ["May be the same entry (record linkage)", "May be the same"],
  ["Entity of this entry (record linkage)", "Entity"], ["Same bank account", "Same account"],
  ["Same clearing agent", "Same agent"],
];
export function shortCaption(caption: string): string {
  for (const [long, short] of SHORT) if (caption.includes(long)) return caption.replace(long, short);
  return caption;
}

/** Distance from a point to a sampled path. */
export function distToPath(q: Pt, pts: Pt[]): number {
  let best = Infinity;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1], b = pts[i];
    const ab = sub(b, a), aq = sub(q, a);
    const l2 = ab.x * ab.x + ab.y * ab.y || 1;
    const t = Math.max(0, Math.min(1, (aq.x * ab.x + aq.y * ab.y) / l2));
    best = Math.min(best, Math.hypot(q.x - (a.x + ab.x * t), q.y - (a.y + ab.y * t)));
  }
  return best;
}

/* ---------- Painting ---------- */

export interface NodePaint {
  x: number; y: number; r: number; caption: CaptionLine[]; swatch: Swatch; ring: string | null; alpha: number;
  /** The kind's icon, drawn when `iconScale` (screen px per layout unit) makes it ICON_MIN_PX or more; 0 = no icon. */
  icon?: IconName | null; iconScale?: number;
  /** The case dot: its caption gets the "This case" line. */
  isCase?: boolean;
}
export interface RelPaint { geom: RelGeom; band: string | null; alpha: number }

function strokePath(ctx: CanvasRenderingContext2D, pts: Pt[], len: number[], from: number, to: number) {
  if (to <= from) return;
  const a = along(pts, len, from).p;
  ctx.beginPath();
  ctx.moveTo(a.x, a.y);
  for (let i = 1; i < pts.length; i++) if (len[i] > from && len[i] < to) ctx.lineTo(pts[i].x, pts[i].y);
  const b = along(pts, len, to).p;
  ctx.lineTo(b.x, b.y);
  ctx.stroke();
}

/** One relationship: its band (hover/selected), the shaft with a gap for its caption, the head, the caption. */
export function paintRel(ctx: CanvasRenderingContext2D, r: RelPaint, showCaption: boolean) {
  const { pts, len, gap, caption, mid, angle, loop } = r.geom;
  const total = len[len.length - 1];
  if (total < 1) return;
  ctx.globalAlpha = r.alpha;
  ctx.lineCap = "butt";
  ctx.lineJoin = "round";
  if (r.band) {
    ctx.strokeStyle = r.band;
    ctx.lineWidth = REL_BAND;
    strokePath(ctx, pts, len, 0, total);
  }
  ctx.strokeStyle = REL_COLOR;
  ctx.fillStyle = REL_COLOR;
  ctx.lineWidth = REL_WIDTH;
  const end = r.geom.arrow ? total - HEAD + 0.5 : total;
  const cut = showCaption && caption && !loop ? gap / 2 : 0;
  if (cut) {
    strokePath(ctx, pts, len, 0, total / 2 - cut);
    strokePath(ctx, pts, len, total / 2 + cut, end);
  } else strokePath(ctx, pts, len, 0, end);
  if (r.geom.arrow) {
    ctx.beginPath();
    traceHead(ctx, r.geom);
    ctx.fill();
  }
  if (showCaption && caption) {
    ctx.save();
    ctx.translate(mid.x, mid.y);
    ctx.rotate(angle);
    ctx.fillStyle = REL_TEXT;
    ctx.font = nodeFont(REL_FONT);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(caption, 0, 0.5);
    ctx.restore();
  }
  ctx.globalAlpha = 1;
}

/** One node: its ring (hover, focus or selected), the filled circle with its darker border, the caption inside. */
export function paintNode(ctx: CanvasRenderingContext2D, n: NodePaint, showCaption: boolean) {
  ctx.globalAlpha = n.alpha;
  if (n.ring) {
    ctx.beginPath();
    ctx.arc(n.x, n.y, n.r + RING_GAP, 0, Math.PI * 2);
    ctx.strokeStyle = n.ring;
    ctx.lineWidth = RING_WIDTH;
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
  ctx.fillStyle = n.swatch.fill;
  ctx.fill();
  ctx.lineWidth = n.swatch.width ?? NODE_BORDER;
  ctx.strokeStyle = n.swatch.border;
  ctx.stroke();
  if (n.icon && showsIcon(n.r, n.iconScale ?? 0)) {
    ctx.strokeStyle = n.swatch.text;
    strokeIcon(ctx, n.icon, n.x, n.y, n.r);
  }
  if (showCaption && n.caption.length) paintName(ctx, n.x, n.y + n.r, n.caption, !!n.isCase);
  ctx.globalAlpha = 1;
}

/** Whether a dot of radius r shows its icon at this scale (an icon 8px or more on screen). */
export const showsIcon = (r: number, scale: number) => 2 * r * ICON_SHARE * scale >= ICON_MIN_PX - 0.01;   // 40% zoom, give or take rounding

/** Stroke a kind's icon centred in a dot (40% of its diameter, Lucide's 2-unit stroke on the 24-unit grid). The caller
 * sets the stroke colour; the transform is restored after. */
export function strokeIcon(ctx: CanvasRenderingContext2D, icon: IconName, x: number, y: number, r: number) {
  const size = 2 * r * ICON_SHARE, k = size / 24;
  ctx.save();
  ctx.translate(x - size / 2, y - size / 2);
  ctx.scale(k, k);
  ctx.lineWidth = 2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.stroke(iconPath(icon));
  ctx.restore();
}

/** A dot's name under it (from `bottom`, the rim), with a 2px white halo so lines behind do not cut it; the case adds
 * "This case" in weight 500. */
export function paintName(ctx: CanvasRenderingContext2D, x: number, bottom: number, lines: CaptionLine[], isCase: boolean) {
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#FFFFFF";
  ctx.lineWidth = 2 * NAME_HALO;
  ctx.fillStyle = NAME_TEXT;
  const all = isCase ? [...lines, { text: CASE_LINE, y: (lines.length ? lines[lines.length - 1].y : NAME_GAP + NODE_FONT * 0.8 - NAME_LINE) + NAME_LINE }] : lines;
  all.forEach((l, i) => {
    ctx.font = isCase && i === all.length - 1 ? `500 ${nodeFont()}` : nodeFont();
    ctx.strokeText(l.text, x, bottom + l.y);
    ctx.fillText(l.text, x, bottom + l.y);
  });
}

/* ---------- The whole caption of a hovered, focused or selected line (step 15) ---------- */

/** Screen sizes (px): the full caption reads at the size of the panel's small text whatever the zoom. */
export const CALLOUT_FONT = 12, CALLOUT_PAD_X = 6, CALLOUT_PAD_Y = 3, CALLOUT_MARGIN = 6, CALLOUT_LINE = 15;
export const CALLOUT_BG = "#FFFFFF", CALLOUT_BORDER = "#8A909C", CALLOUT_TEXT = "#000000";

/** Break a caption into lines no wider than `max` px (at word spaces; a word longer than that stays whole). */
export function wrapWords(text: string, max: number, measure: (s: string) => number): string[] {
  const out: string[] = [];
  let line = "";
  for (const w of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${w}` : w;
    if (line && measure(next) > max) { out.push(line); line = w; } else line = next;
  }
  if (line) out.push(line);
  return out;
}

/** A line's whole caption, level, on a small white label centred on (x, y) in screen px and kept inside the frame
 * (w × h), below `topClear` px (the floating search bar) when the frame is tall enough. Drawn over the dots and the
 * other lines, so it reads wherever it lands. The context is in screen px. */
export function paintCallout(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, w: number, h: number, topClear = 0) {
  ctx.font = nodeFont(CALLOUT_FONT);
  const measure = (s: string) => ctx.measureText(s).width;
  const lines = wrapWords(text, Math.max(40, w - 2 * (CALLOUT_MARGIN + CALLOUT_PAD_X)), measure);
  if (!lines.length) return;
  const bw = Math.min(w - 2 * CALLOUT_MARGIN, Math.max(...lines.map(measure)) + 2 * CALLOUT_PAD_X);
  const bh = lines.length * CALLOUT_LINE + 2 * CALLOUT_PAD_Y;
  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  const left = Math.round(clamp(x - bw / 2, CALLOUT_MARGIN, w - CALLOUT_MARGIN - bw));
  const minTop = h - bh - CALLOUT_MARGIN > topClear + CALLOUT_MARGIN ? topClear + CALLOUT_MARGIN : CALLOUT_MARGIN;
  const top = Math.round(clamp(y - bh / 2, minTop, h - CALLOUT_MARGIN - bh));
  ctx.globalAlpha = 1;
  ctx.beginPath();
  ctx.roundRect(left + 0.5, top + 0.5, bw, bh, 3);
  ctx.fillStyle = CALLOUT_BG;
  ctx.fill();
  ctx.lineWidth = 1;
  ctx.strokeStyle = CALLOUT_BORDER;
  ctx.stroke();
  ctx.fillStyle = CALLOUT_TEXT;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  lines.forEach((l, i) => ctx.fillText(l, left + bw / 2, top + CALLOUT_PAD_Y + CALLOUT_LINE * (i + 0.5) + 0.5));
}

/* ---------- Batched painting (research 87): add many shapes to one path, then fill or stroke once ---------- */

/** Add a relationship's shaft (with its caption gap when `cut` > 0) to the current path. */
export function traceRel(ctx: CanvasRenderingContext2D, g: RelGeom, cut: number) {
  const total = g.len[g.len.length - 1];
  if (total < 1) return;
  const end = g.arrow ? total - HEAD + 0.5 : total;
  const seg = (from: number, to: number) => {
    if (to <= from) return;
    const a = along(g.pts, g.len, from).p;
    ctx.moveTo(a.x, a.y);
    for (let i = 1; i < g.pts.length; i++) if (g.len[i] > from && g.len[i] < to) ctx.lineTo(g.pts[i].x, g.pts[i].y);
    const b = along(g.pts, g.len, to).p;
    ctx.lineTo(b.x, b.y);
  };
  if (cut) { seg(0, total / 2 - cut); seg(total / 2 + cut, end); } else seg(0, end);
}

/** Add a relationship's arrowhead to the current path (to be filled). */
export function traceHead(ctx: CanvasRenderingContext2D, g: RelGeom) {
  const total = g.len[g.len.length - 1];
  if (total < 1) return;
  const tip = g.pts[g.pts.length - 1];
  const { dir } = along(g.pts, g.len, total - 0.01);
  const bx = tip.x - dir.x * HEAD, by = tip.y - dir.y * HEAD, nx = -dir.y * HEAD / 2, ny = dir.x * HEAD / 2;
  ctx.moveTo(tip.x, tip.y);
  ctx.lineTo(bx + nx, by + ny);
  ctx.lineTo(bx - nx, by - ny);
  ctx.closePath();
}
