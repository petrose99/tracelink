import type { DrawKind } from "./data";

/* The Neo4j drawing style (research 85, principles P1–P8; DESIGN.md The Neo4j Drawing Rule). Design values only, from
 * Neo4j Browser's published defaults; the code is ours (Neo4j Browser is GPL-3.0 and NVL is licensed to Neo4j products,
 * so neither is copied or depended on). Everything is drawn in layout units, which are Neo4j's pixels at zoom 1: one
 * canvas transform scales the whole picture, as Browser's SVG does. */

export const NODE_R = 25;                 // diameter 50px
export const NODE_BORDER = 2;
export const NODE_FONT = 10;
export const REL_WIDTH = 1;
export const REL_COLOR = "#A5ABB6";
export const REL_FONT = 8;
export const REL_PAD = 3;
export const REL_TEXT = "#000000";
export const HEAD = REL_WIDTH + 6;        // arrowhead width = length = shaft + 6
export const DEFLECTION_STEP = 30;        // degrees between parallel lines
export const DEFLECTION_MAX = 150;
export const RING_GAP = 4, RING_WIDTH = 8;  // ring at r + 4, 8px stroke → covers r..r+8
export const REL_BAND = 16;               // hover/selection band along a line
export const HOVER = "rgba(106, 198, 255, 0.3)";    // #6ac6ff at 30%
export const FOCUS = "rgba(106, 198, 255, 0.6)";    // keyboard focus: the hover ring, stronger so it is seen
export const SELECTED = "rgba(253, 204, 89, 0.3)";  // #fdcc59 at 30%
export const ZOOM_MIN = 0.1, ZOOM_MAX = 2, ZOOM_FIT_PAD = 0.05;
/* Captions are drawn only while they can be read (P8): below these on-screen sizes they are left out whole, as Neo4j
 * NVL and Explore do when zoomed out, and come back on zoom-in. Desktop keeps 5 px. Phones (step 14) need more: an
 * expand there left 5 px specks, so dot captions (10 units) go below 70% zoom and line captions (8 units) below 75%. */
/** The phone breakpoint the graph page uses (drawing, time strip, Cypher cheat sheet); matches styles.css 760 px. */
export const PHONE_MEDIA = "(max-width: 760px)";
export const MIN_CAPTION_PX = 5;
export const PHONE_NODE_CAPTION_MIN_PX = 7;
export const PHONE_REL_CAPTION_MIN_PX = 6;
/** On a phone, a fit after an expand stops here (dot captions 8 px, line captions 6.4 px) and pans to the new dots
 * instead of zooming out further; the rest of the drawing is reached by panning. */
export const READABLE_FIT = 0.8;
export const FADED_ALPHA = 0.18;          // what hover leaves outside the neighbourhood (P17)
export const FONT_FAMILY = "Roboto, system-ui, sans-serif";
export const SIZE_STEPS = [20, 35, 50, 65, 80];   // diameters offered by the style editor

export interface Swatch { fill: string; border: string; text: string }
/** A drawing kind, the case itself, or a graph label the drawing has no kind for ("l:VatReturn"): each such label is
 * its own kind with its own colour, as in Neo4j, instead of all sharing the trading-partner colour. */
export type KindKey = DrawKind | "seed" | `l:${string}`;

/** The palette (fill, darker border, caption text): Neo4j's twelve pairs, then twelve more (step 10) so the 8 drawing
 * kinds and every graph label get a colour of their own by default. Every caption meets WCAG AA (4.5:1) on its fill:
 * three of Neo4j's white captions are dark here, and three fills are darkened 14–20% to carry white text (research 85).
 * The twelve added colours avoid red and orange hues, are at least ΔE2000 16 from every other colour (Neo4j's own
 * closest pair, 2 and 8, is 12.4), stay apart under deuteranopia and protanopia simulation, and have a border at
 * least 3:1 against the white frame (WCAG 1.4.11). The index is what a viewer's saved style stores: append, never reorder. */
/* Borders are 3:1 or better on the white frame (WCAG 1.4.11). Step 13 darkened Neo4j's four pale outlines that fell
 * short (cyan, beige, green, yellow: 2.35–2.52:1 → 3.10–3.12:1), same hue, fills and captions unchanged. */
export const PALETTE: Swatch[] = [
  { fill: "#604A0E", border: "#423204", text: "#FFFFFF" },
  { fill: "#C990C0", border: "#b261a5", text: "#2A2C34" },
  { fill: "#F79767", border: "#f36924", text: "#2A2C34" },
  { fill: "#57C7E3", border: "#1f9fbf", text: "#2A2C34" },
  { fill: "#F16667", border: "#eb2728", text: "#2A2C34" },
  { fill: "#D9C8AE", border: "#b18c57", text: "#2A2C34" },
  { fill: "#8DCC93", border: "#4aa452", text: "#2A2C34" },
  { fill: "#ECB5C9", border: "#da7298", text: "#2A2C34" },
  { fill: "#4077B7", border: "#2a5f9e", text: "#FFFFFF" },
  { fill: "#FFC454", border: "#ba8a10", text: "#2A2C34" },
  { fill: "#AE5A76", border: "#8f4460", text: "#FFFFFF" },
  { fill: "#4A7F6E", border: "#3a6557", text: "#FFFFFF" },
  { fill: "#7A2097", border: "#621a79", text: "#FFFFFF" },   // 13 purple: caption 8.5:1
  { fill: "#DAE481", border: "#929956", text: "#2A2C34" },   // 14 pale lime: caption 10.2:1
  { fill: "#365A63", border: "#2b484f", text: "#FFFFFF" },   // 15 slate: caption 7.5:1
  { fill: "#A2EBE0", border: "#6d9d96", text: "#2A2C34" },   // 16 mint: caption 10.3:1
  { fill: "#63364A", border: "#4f2b3b", text: "#FFFFFF" },   // 17 plum: caption 9.7:1
  { fill: "#A9A44C", border: "#87833d", text: "#2A2C34" },   // 18 khaki: caption 5.4:1
  { fill: "#4249D7", border: "#353aac", text: "#FFFFFF" },   // 19 royal blue: caption 6.6:1
  { fill: "#8FA4D6", border: "#7283ab", text: "#2A2C34" },   // 20 periwinkle: caption 5.6:1
  { fill: "#2F3B6A", border: "#262f55", text: "#FFFFFF" },   // 21 navy: caption 10.7:1
  { fill: "#25B125", border: "#1e8e1e", text: "#2A2C34" },   // 22 green: caption 4.9:1
  { fill: "#5D7722", border: "#4a5f1b", text: "#FFFFFF" },   // 23 olive: caption 5.1:1
  { fill: "#25B1A3", border: "#1e8e82", text: "#2A2C34" },   // 24 sea green: caption 5.2:1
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
const DEFAULT_COLOR: Record<DrawKind | "seed", number> = { seed: 1, firm: 8, account: 3, address: 5, person: 6, foreign: 7, party: 9, agent: 11 };

/* Graph labels with no drawing kind get palette colours in order of first appearance (Neo4j Browser's rule): first the
 * colours no drawing kind uses, then round the palette again once those run out; never red, orange or the case's
 * colour by default. With 24 colours, 14 are free for labels: the demo graph has 9 labels without a drawing kind and
 * the real one at most 12, so no label shares a colour by default (step 10). The order and the everyday names are kept per viewer (localStorage, like the style rules), so a label keeps its colour across cases, the
 * search, the legend and reloads. */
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
const RED_ORANGE = [2, 4];   // the defaults avoid red and orange (The Neo4j Drawing Rule); a viewer may still pick them
const CYCLE = PALETTE.map((_, i) => i).filter((i) => i !== DEFAULT_COLOR.seed && !RED_ORANGE.includes(i));   // never the case's colour
const FREE = CYCLE.filter((i) => !Object.values(DEFAULT_COLOR).includes(i));
const ORDER = [...FREE, ...CYCLE.filter((i) => !FREE.includes(i))];   // unused colours first, then the kinds' colours again
/** Note a graph label (and its everyday word) so it has a colour; idempotent. */
export function noteLabel(label: string, name?: string | null): void {
  let dirty = false;
  if (!labelReg.order.includes(label)) { labelReg.order.push(label); dirty = true; }
  if (name && labelReg.names[label] !== name) { labelReg.names[label] = name; dirty = true; }
  if (dirty) saveReg();
}
function labelColor(label: string): number {
  noteLabel(label);
  const i = labelReg.order.indexOf(label);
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
/** Every kind starts the same size (Neo4j draws all nodes alike until a rule says otherwise). We use Neo4j's 65px step
 * rather than its 50px default, so a firm's name fits inside on two or three lines at 100%. */
export const DEFAULT_DIAMETER = 65;
export const defaultStyle = (k: KindKey): KindStyle => ({ color: defaultColor(k), diameter: DEFAULT_DIAMETER, caption: "name", sizeByCount: false });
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
  caption: string, measure: (s: string) => number): RelGeom {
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
    return { pts, len, mid: add(p, mul(norm(sub(p, a)), REL_FONT)), angle: 0, caption, gap: 0, full: caption, loop };
  }
  // The caption is cut to the shaft (the line less its head) and dropped when even "x…" does not fit.
  const shaft = total - HEAD - 4;
  let text = caption, w = measure(text) + 2 * REL_PAD;
  while (w > shaft && text.length > 2) { text = `${text.slice(0, -2).trimEnd()}…`; w = measure(text) + 2 * REL_PAD; }
  if (w > shaft) { text = ""; w = 0; }
  return { pts, len, mid: p, angle, caption: text, gap: w, full: caption, loop };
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

export interface NodePaint { x: number; y: number; r: number; caption: CaptionLine[]; swatch: Swatch; ring: string | null; alpha: number }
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
  const end = total - HEAD + 0.5;
  const cut = showCaption && caption && !loop ? gap / 2 : 0;
  if (cut) {
    strokePath(ctx, pts, len, 0, total / 2 - cut);
    strokePath(ctx, pts, len, total / 2 + cut, end);
  } else strokePath(ctx, pts, len, 0, end);
  const tip = pts[pts.length - 1];
  const { dir } = along(pts, len, total - 0.01);
  const base = sub(tip, mul(dir, HEAD));
  const n = { x: -dir.y, y: dir.x };
  ctx.beginPath();
  ctx.moveTo(tip.x, tip.y);
  ctx.lineTo(base.x + (n.x * HEAD) / 2, base.y + (n.y * HEAD) / 2);
  ctx.lineTo(base.x - (n.x * HEAD) / 2, base.y - (n.y * HEAD) / 2);
  ctx.closePath();
  ctx.fill();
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
  ctx.lineWidth = NODE_BORDER;
  ctx.strokeStyle = n.swatch.border;
  ctx.stroke();
  if (showCaption && n.caption.length) {
    ctx.font = nodeFont();
    ctx.fillStyle = n.swatch.text;
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    for (const l of n.caption) ctx.fillText(l.text, n.x, n.y + l.y);
  }
  ctx.globalAlpha = 1;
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
  const end = total - HEAD + 0.5;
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
