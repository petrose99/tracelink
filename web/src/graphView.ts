import Graph from "graphology";
import Sigma from "sigma";
import type { MouseCoords } from "sigma/types";
import { ForceLayout, DRAG_ALPHA, DRAG_TARGET, treeLayout } from "./graphLayout";
import {
  FADED_ALPHA, FOCUS, HOVER, MIN_CAPTION_PX, NODE_FONT, PHONE_NODE_CAPTION_MIN_PX, PHONE_REL_CAPTION_MIN_PX, READABLE_FIT, REL_CAPTION_MIN_PX, REL_FONT, SELECTED, ZOOM_FIT_PAD, ZOOM_MAX, ZOOM_MIN,
  HEAD, NAME_LINES, NAME_WIDTH, NODE_BORDER, REL_COLOR, REL_WIDTH, REL_TEXT,
  distToPath, fanOut, nameDepth, nameLines, nodeFont, paintCallout, paintName, paintNode, paintRel, relGeometry, showsIcon, traceHead, traceRel, widestGap,
  type CaptionLine, type Pt, type RelGeom, type Swatch,
} from "./graphStyle";
import { ICON_SHARE, iconPath, type IconName } from "./graphIcons";

/* The Neo4j-style graph view (research 85). Sigma.js 4 owns the camera, the pointer, touch and wheel handling and the
 * render loop; our canvas layer, drawn after each sigma render, paints the Neo4j look (graphStyle.ts) from the
 * layout (graphLayout.ts). Principles: P7 rings, P8 captions by zoom, P9–P12 layout, P13–P18 interaction, P21 scale. */

/** A dot: `icon` is its kind's outline icon (null: a plain dot), `kind` the kind in words for the hover callout
 * ("Rosa Lima · person"), `isCase` the case dot (its name gets the "This case" line). */
export interface ViewNode { key: string; caption: string; r: number; swatch: Swatch; title: string; icon?: IconName | null; kind?: string; isCase?: boolean }
/** A line: `arrow` false for a link with no direction ("Same director", a check between two firms). */
export interface ViewLink { key: string; from: string; to: string; caption: string; arrow?: boolean }
export type LayoutMode = "force" | "tree";

export interface ViewEvents {
  /** A click on a node or line (additive = Shift/Cmd/Ctrl held), or on empty space (null). */
  pick(target: { t: "node" | "edge"; key: string } | null, additive: boolean): void;
  /** A box drawn with Shift-drag: the nodes inside it. */
  box(keys: string[], additive: boolean): void;
  /** A double-click on a node (P14). */
  expand(key: string): void;
  /** The pinned set changed (drag pins, P10). */
  pins(keys: string[]): void;
}

/** Fit never zooms a small graph past this (Neo4j Browser caps fit at its maximum zoom; we stop at 150% so a
 * three-dot answer is not blown up to twice its size). */
const FIT_MAX = 1.5;
/** Selected lines show their whole caption (step 15) only while this few are selected, so a "select these lines"
 * chip does not cover the drawing in labels. */
const CALLOUT_MAX = 3;
/** How faint an item outside the time window is drawn (fainter than hover's fade, so the two read apart). */
const OUT_ALPHA = 0.08;
/** How faint the rest of the drawing is while a route is open (4zy, owner 4 Dec; Bloom greys the rest the same way).
 * Still clickable. A route closes the time strip, so this and OUT_ALPHA are never on at once. */
const DIM_ALPHA = 0.25;
const FIT_TOP = 56;              // px kept clear at the top of the frame for the floating search bar
/** Touch (step 14): a double-tap is a second finger down up to DOUBLE_TAP_MS after the first lift, within
 * DOUBLE_TAP_MOVE px of it; a tap moves less than TAP_MOVE px; a tap takes the nearest dot within TAP_SLOP px. */
const DOUBLE_TAP_MS = 400, DOUBLE_TAP_MOVE = 30, TAP_MOVE = 12, TAP_SLOP = 10;

/** Scale switches (research 87). Each is on by default; a script can turn one off before the page loads with
 * `window.__neoPerf = { cache: false }` to measure what it buys.
 * cache: line geometry is kept until a dot moves (zoom, pan, hover and selection reuse it), text widths are memoised,
 *        and paints asked for between frames are merged into one.
 * batch: all plain lines go in one path and one stroke, all heads in one fill, dots one path per colour.
 * motion: while the camera moves, captions and heads are left out; the full picture is painted 120 ms after it stops.
 * react: the hidden listbox holds only the active option; the hidden table copy ignores the selection and is capped.
 * cpu2d: our canvas asks for a CPU-backed 2D context (willReadFrequently), so the GPU process does not switch between
 *        Sigma's WebGL context and a GPU canvas context every frame; on software GL that switch cost ~1 s a frame. */
export const PERF = { cache: true, batch: true, motion: true, react: true, cpu2d: true,
  ...((globalThis as { __neoPerf?: Partial<Record<"cache" | "batch" | "motion" | "react" | "cpu2d", boolean>> }).__neoPerf ?? {}) };

const reduceMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

export class NeoGraphView {
  private sigma: Sigma;
  private canvas: HTMLCanvasElement;
  private layout = new ForceLayout();
  private nodes: ViewNode[] = [];
  private links: ViewLink[] = [];
  private byKey = new Map<string, ViewNode>();
  private neighbours = new Map<string, Set<string>>();
  private captions = new Map<string, { text: string; lines: CaptionLine[] }>();
  private geoms = new Map<string, RelGeom>();
  private measureCtx: CanvasRenderingContext2D;
  private k1 = 1;                         // screen px per layout unit at camera ratio 1
  private mode: LayoutMode = "force";
  private pinned = new Set<string>();
  private selNodes = new Set<string>();
  private selEdges = new Set<string>();
  private focusKey: string | null = null;
  /** Outside the time slider's window: drawn faint and not clickable (Neo4j's filtered items). */
  private out = new Set<string>();
  private dim = new Set<string>();
  private hover: { t: "node" | "edge"; key: string } | null = null;
  private drag: { key: string; x0: number; y0: number; moving: boolean } | null = null;
  private boxSel: { a: Pt; b: Pt; additive: boolean } | null = null;
  private tween = 0;
  private fitted = false;
  /** A phone-sized drawing (set by RelDrawing): fits after an expand stop at READABLE_FIT and pan to the new dots. */
  narrow = false;
  /** false: no search bar floats over this frame (the drawing beside the brief), so fit uses the whole height. */
  searchBar = true;
  /** Every dot's force place when Tree was chosen, so Force comes back to the same picture (step 13). */
  private forceSnap: Map<string, { x: number; y: number }> | null = null;
  /** Bumped whenever a dot moves; the line geometry is rebuilt only when it changes (PERF.cache). */
  private moved = 0;
  private geomAt = -1;
  private pairs = new Map<string, ViewLink[]>();
  private widths = new Map<string, number>();
  private pending = 0;
  private lastCam = "";
  private camMoving = false;
  private camTimer = 0;

  constructor(private container: HTMLElement, private on: ViewEvents) {
    const g = new Graph({ multi: true, type: "directed" });
    this.sigma = new Sigma(g, container, {
      styles: { nodes: { visibility: "hidden" }, edges: { visibility: "hidden" } },
      settings: {
        enableEdgeEvents: false, enableNodeDrag: false, enableCameraRotation: false, enableCameraMouseRotation: false,
        enableCameraZooming: true, enableCameraPanning: true, gestureTarget: "shared", renderLabels: false,
        renderEdgeLabels: false, stagePadding: 0, zoomDuration: reduceMotion() ? 0 : 250, inertiaDuration: reduceMotion() ? 0 : 200,
      },
    });
    // A fixed frame, so the camera alone decides scale and position (layout units never re-normalise).
    this.sigma.setCustomBBox({ x: [-1000, 1000], y: [-1000, 1000] });
    this.canvas = this.sigma.createCanvas("neo4j", { beforeLayer: "mouse", style: { inset: "0", width: "100%", height: "100%", pointerEvents: "none" } });
    // The first getContext call fixes the context's attributes (PERF.cpu2d).
    this.canvas.getContext("2d", PERF.cpu2d ? { willReadFrequently: true } : undefined);
    this.measureCtx = document.createElement("canvas").getContext("2d")!;
    this.measureCtx.font = nodeFont();
    this.layout.onTick = () => { this.moved++; this.request(); };
    // Captions and line-caption widths are cached; if Roboto arrives after the first paint, measure again with it.
    document.fonts?.addEventListener("loadingdone", this.onFonts);
    this.sigma.on("afterRender", () => this.afterRender());
    this.sigma.on("resize", () => { this.measure(); if (this.fitted) this.fit(false); this.paint(); });
    this.measure();
    this.wire();
    // For the screenshot and check scripts: where a dot is on screen.
    (container as HTMLElement & { neoGraph?: NeoGraphView }).neoGraph = this;
  }

  /** A node's centre in viewport pixels (scripts and tests). */
  screenOf(key: string): { x: number; y: number } | null {
    const n = this.layout.node(key);
    if (!n) return null;
    const o = this.origin(), s = this.scale();
    return { x: o.x + s * (n.x ?? 0), y: o.y + s * (n.y ?? 0) };
  }
  keys() { return this.nodes.map((n) => n.key); }

  private onFonts = () => { this.captions.clear(); this.widths.clear(); this.moved++; this.request(); };
  kill() { this.taps.abort(); document.fonts?.removeEventListener("loadingdone", this.onFonts); this.layout.stop(); cancelAnimationFrame(this.tween); cancelAnimationFrame(this.pending); clearTimeout(this.camTimer); this.sigma.kill(); }

  /** Paint on the next frame, once, however many times it is asked for before then (PERF.cache). */
  request() {
    if (!PERF.cache) return this.paint();
    if (this.pending) return;
    this.pending = requestAnimationFrame(() => { this.pending = 0; this.paint(); });
  }

  /** Sigma rendered a frame (camera move, resize): paint now, so the picture never lags the camera. While the camera
   * is moving, paint the light version, and the full one once it has been still for 120 ms (PERF.motion). */
  private afterRender() {
    if (PERF.motion) {
      const c = this.sigma.getCamera().getState();
      const key = `${c.x},${c.y},${c.ratio}`;
      if (key !== this.lastCam) {
        if (this.lastCam) {
          this.camMoving = true;
          clearTimeout(this.camTimer);
          this.camTimer = window.setTimeout(() => { this.camMoving = false; this.paint(); }, 120);
        }
        this.lastCam = key;
      }
    }
    cancelAnimationFrame(this.pending); this.pending = 0;
    this.paint();
  }

  /* ---------- Data ---------- */

  /** Replace what is drawn. New nodes start at `from` (the expanded node) and grow out of it (P11). */
  setData(nodes: ViewNode[], links: ViewLink[], from: string | null) {
    const before = new Set(this.byKey.keys());
    this.nodes = nodes;
    this.links = links;
    this.byKey = new Map(nodes.map((n) => [n.key, n]));
    this.neighbours = new Map(nodes.map((n) => [n.key, new Set<string>()]));
    for (const l of links) { this.neighbours.get(l.from)?.add(l.to); this.neighbours.get(l.to)?.add(l.from); }
    for (const k of [...this.pinned]) if (!this.byKey.has(k)) this.pinned.delete(k);
    this.moved++;
    // Lines grouped per pair (P5) and per loop (P6), once per data change rather than once per paint.
    this.pairs = new Map();
    for (const l of links) {
      const id = l.from === l.to ? `loop:${l.from}` : l.from < l.to ? `${l.from}\u0000${l.to}` : `${l.to}\u0000${l.from}`;
      (this.pairs.get(id) ?? this.pairs.set(id, []).get(id)!).push(l);
    }
    const origin = from ? this.layout.node(from) : undefined;
    const fresh = nodes.filter((n) => !before.has(n.key));
    this.layout.set(nodes.map((n) => ({ id: n.key, r: n.r })), links.map((l) => ({ source: l.from, target: l.to })), (id) => {
      if (origin) {
        const i = fresh.findIndex((n) => n.key === id);
        const a = (2 * Math.PI * i) / Math.max(1, fresh.length);
        return { x: (origin.x ?? 0) + Math.cos(a) * 2, y: (origin.y ?? 0) + Math.sin(a) * 2 };
      }
      return this.seedPos(id);
    });
    if (this.mode === "tree") { this.applyTree(!!before.size); return; }
    if (!before.size || reduceMotion()) {
      const first = !this.fitted;
      this.layout.settle(before.size ? 0.5 : 1, () => { if (first || fresh.length) this.fit(first); this.paint(); });
      if (!this.fitted) { this.fit(false); requestAnimationFrame(() => { this.fit(false); this.paint(); }); }
      this.paint();
    } else if (fresh.length || nodes.length !== before.size) this.grow(fresh.map((n) => n.key), from);
    else this.paint();
  }

  /** First positions: the caller's seeds (a ring in family order), so the same answer settles into the same picture. */
  seedPos: (id: string) => { x: number; y: number } = () => ({ x: 0, y: 0 });

  setSelection(nodes: string[], edges: string[]) { this.selNodes = new Set(nodes); this.selEdges = new Set(edges); this.request(); }
  setFocus(key: string | null) { this.focusKey = key; this.request(); }
  getPinned() { return [...this.pinned]; }
  /** Node and line keys outside the time window (step 11): faint, and the pointer passes through them. */
  setOut(keys: string[]) { this.out = new Set(keys); this.request(); }
  /** Dots and lines drawn at 25% while a route is open (everything not on the route). */
  setDim(keys: string[]) { this.dim = new Set(keys); this.request(); }
  /** Every dot's place in layout units, for a saved view. */
  positions(): Record<string, [number, number]> {
    const out: Record<string, [number, number]> = {};
    for (const n of this.layout.nodes()) out[n.id] = [Math.round((n.x ?? 0) * 10) / 10, Math.round((n.y ?? 0) * 10) / 10];
    return out;
  }
  /** Put dots back where a saved view had them; `pinned` ones stay put. Stops any settle or tween first. */
  place(pos: Record<string, [number, number]>, pinned: string[]) {
    cancelAnimationFrame(this.tween);
    this.layout.stop();
    const pin = new Set(pinned.filter((k) => this.byKey.has(k)));
    for (const n of this.layout.nodes()) {
      const p = pos[n.id];
      if (p) { n.x = p[0]; n.y = p[1]; n.vx = 0; n.vy = 0; }
      if (this.mode === "force") { n.fx = pin.has(n.id) ? n.x : null; n.fy = pin.has(n.id) ? n.y : null; }
    }
    this.pinned = pin;
    if (this.mode === "tree") this.forceSnap = null;   // the remembered force picture no longer matches; Force lays out afresh
    this.on.pins([...pin]);
    this.moved++;
    this.fit(false);
    this.paint();
  }
  unpin(keys: string[]) {
    for (const k of keys) {
      this.pinned.delete(k);
      const n = this.layout.node(k);
      if (n && this.mode === "force") { n.fx = null; n.fy = null; }
    }
    this.on.pins([...this.pinned]);
    if (this.mode === "force") this.layout.animate(0.3);
  }

  /* ---------- Layout mode (P9, P12) ---------- */

  setMode(mode: LayoutMode) {
    if (mode === this.mode) return;
    if (mode === "tree") this.forceSnap = new Map(this.layout.nodes().map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    this.mode = mode;
    if (mode === "tree") this.applyTree(true);
    else this.backToForce();
  }

  /** Tree → Force (step 13). Shaking the tree with the forces left a worse picture than the first one (more crossings)
   * and the camera fitted it before it had settled (a dot on the frame edge). Instead every dot goes back to its force
   * place from before Tree; a dot added while in Tree starts beside a neighbour that has one. The layout settles there
   * (barely moving if nothing changed; from the seeds, like a first layout, if there is no remembered picture), the
   * dots ease in over 600 ms and the camera fits the settled picture with the first fit's margins. Pinned dots stay
   * pinned, at their force place. */
  private backToForce() {
    cancelAnimationFrame(this.tween);
    this.layout.stop();
    const snap = this.forceSnap;
    this.forceSnap = null;
    const ns = this.layout.nodes();
    const from = new Map(ns.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    let added = 0;
    for (const [i, n] of ns.entries()) {
      let p = snap?.get(n.id);
      if (!p) {
        added++;
        const near = snap && [...(this.neighbours.get(n.id) ?? [])].map((k) => snap.get(k)).find(Boolean);
        const a = 2.39996 * i;
        p = near ? { x: near.x + Math.cos(a) * 2, y: near.y + Math.sin(a) * 2 } : this.seedPos(n.id);
      }
      n.x = p.x; n.y = p.y; n.vx = 0; n.vy = 0;
      const pin = this.pinned.has(n.id);
      n.fx = pin ? n.x : null; n.fy = pin ? n.y : null;
    }
    const changed = !snap || added > 0 || snap.size !== ns.length;
    const alpha = !snap ? 1 : changed ? 0.5 : 0.1;
    this.moved++;
    const animate = !reduceMotion();
    if (!this.layout.settle(alpha, () => { this.fit(animate); this.paint(); })) return;
    this.fit(animate);
    if (!animate) { this.paint(); return; }
    this.easeFrom(from);
  }

  /** After an expand (or a hide), settle the new picture first, then ease the dots into it over 600ms while the camera
   * fits the final picture (P11, P18): new dots never end up cut off at the edges, however slowly the machine draws.
   * The canvas is the drawing's own grid column, so the inspector never covers a dot; fit stops at FIT_MAX. A big
   * drawing settles in the worker, painting as it goes, and fits when it is done. */
  private grow(fresh: string[], origin: string | null) {
    cancelAnimationFrame(this.tween);
    const ns = this.layout.nodes();
    const from = new Map(ns.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    // On a phone the fit keeps captions readable and centres the new neighbourhood (step 14).
    const near = fresh.length ? [...(origin && this.byKey.has(origin) ? [origin] : []), ...fresh] : [];
    if (!this.layout.settle(0.6, () => { if (near.length) this.fit(true, undefined, near); this.paint(); })) return;
    if (near.length) this.fit(true, undefined, near);
    this.easeFrom(from);
  }

  /** Ease every dot from `from` to where the layout has it now, over 600 ms. */
  private easeFrom(from: Map<string, { x: number; y: number }>) {
    cancelAnimationFrame(this.tween);
    const ns = this.layout.nodes();
    const to = new Map(ns.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    for (const n of ns) { const a = from.get(n.id) ?? to.get(n.id)!; n.x = a.x; n.y = a.y; }
    const t0 = performance.now();
    const step = (t: number) => {
      const s = Math.min(1, (t - t0) / 600), e = s < 0.5 ? 2 * s * s : 1 - (-2 * s + 2) ** 2 / 2;
      for (const n of ns) {
        const a = from.get(n.id) ?? to.get(n.id)!, b = to.get(n.id)!;
        n.x = a.x + (b.x - a.x) * e; n.y = a.y + (b.y - a.y) * e;
        if (s === 1) { n.vx = 0; n.vy = 0; }
      }
      this.moved++;
      this.paint();
      if (s < 1) this.tween = requestAnimationFrame(step);
    };
    this.tween = requestAnimationFrame(step);
  }

  private applyTree(animate: boolean) {
    this.layout.stop();
    const target = treeLayout(this.nodes.map((n) => n.key), this.links.map((l) => ({ source: l.from, target: l.to })));
    const ns = this.layout.nodes();
    const from = new Map(ns.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    const end = () => {
      for (const n of ns) { const p = target.get(n.id)!; n.x = n.fx = p.x; n.y = n.fy = p.y; n.vx = n.vy = 0; }
      this.moved++;
      this.fit(animate && !reduceMotion());
      this.paint();
    };
    cancelAnimationFrame(this.tween);
    if (!animate || reduceMotion()) return end();
    const t0 = performance.now();
    const step = (t: number) => {
      const s = Math.min(1, (t - t0) / 400), e = s < 0.5 ? 2 * s * s : 1 - (-2 * s + 2) ** 2 / 2;
      for (const n of ns) {
        const a = from.get(n.id)!, b = target.get(n.id)!;
        n.x = a.x + (b.x - a.x) * e; n.y = a.y + (b.y - a.y) * e;
      }
      this.moved++;
      this.paint();
      if (s < 1) this.tween = requestAnimationFrame(step); else end();
    };
    this.tween = requestAnimationFrame(step);
  }

  /* ---------- Camera (P18) ---------- */

  private measure() {
    const { width, height } = this.sigma.getDimensions();
    const dpr = window.devicePixelRatio || 1;
    this.canvas.width = Math.round(width * dpr);
    this.canvas.height = Math.round(height * dpr);
  }

  /** Sigma's graph → viewport map, computed from the camera as it is now (not the last rendered frame). */
  private gv(x: number, y: number, ratio?: number) {
    const st = this.sigma.getCamera().getState();
    return this.sigma.graphToViewport({ x, y }, { cameraState: ratio == null ? st : { ...st, ratio } });
  }
  /** Screen px per layout unit at camera ratio 1; zoom limits follow from it. */
  private unit() {
    const a = this.gv(0, 0, 1), b = this.gv(1, 0, 1);
    this.k1 = Math.hypot(b.x - a.x, b.y - a.y) || this.k1;
    this.sigma.setSettings({ minCameraRatio: this.k1 / ZOOM_MAX, maxCameraRatio: this.k1 / ZOOM_MIN });
    return this.k1;
  }
  /** Where layout (0, 0) is on screen. */
  private origin() { return this.gv(0, 0); }

  /** The current zoom: screen px per layout unit (1 = Neo4j's 100%). */
  scale() { const a = this.gv(0, 0), b = this.gv(1, 0); return Math.hypot(b.x - a.x, b.y - a.y) || 1; }

  zoomBy(f: number) {
    const cam = this.sigma.getCamera();
    cam.animate({ ratio: cam.getBoundedRatio(cam.ratio / f) }, { duration: reduceMotion() ? 0 : 400 });
  }

  /** Fit everything with 5% padding, below the search bar, never past FIT_MAX (150%), so a small graph is not blown up.
   * `near` (after an expand): on a phone, when fitting everything would take the zoom below READABLE_FIT, stop there
   * and centre the expanded dot and its new neighbours instead; the rest stays a pan away (step 14). */
  fit(animate = true, only?: string[], near?: string[]) {
    const all = this.layout.nodes();
    const ns = only?.length ? all.filter((n) => only.includes(n.id)) : all;
    if (!ns.length) return;
    const box = (list: typeof ns) => {
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const n of list) {
        // Names sit under the dots (4zx2): the box reaches half a name's width to the sides and two lines below.
        const m = n.r + 14, side = Math.max(m, NAME_WIDTH / 2 + 4), below = Math.max(m, nameDepth(n.r, NAME_LINES + 1));
        x0 = Math.min(x0, (n.x ?? 0) - side); x1 = Math.max(x1, (n.x ?? 0) + side);
        y0 = Math.min(y0, (n.y ?? 0) - m); y1 = Math.max(y1, (n.y ?? 0) + below);
      }
      return { x0, x1, y0, y1 };
    };
    let { x0, x1, y0, y1 } = box(ns);
    const { width, height } = this.sigma.getDimensions();
    if (!width || !height) return;
    // The search bar floats over the top of the frame (.rel-search: 10px + 36px + a gap): fit below it, so no dot sits under it.
    const top = this.searchBar && height > 2 * FIT_TOP ? FIT_TOP : 0, h = height - top;
    let s = Math.max(ZOOM_MIN, Math.min(FIT_MAX, ((1 - ZOOM_FIT_PAD) * width) / (x1 - x0), ((1 - ZOOM_FIT_PAD) * h) / (y1 - y0)));
    const focus = this.narrow && near?.length && s < READABLE_FIT ? all.filter((n) => near.includes(n.id)) : [];
    if (focus.length) { s = READABLE_FIT; ({ x0, x1, y0, y1 } = box(focus)); }
    // Set the zoom, then pan so the layout's centre lands on the frame's centre (measured, so it holds for any aspect).
    const cam = this.sigma.getCamera();
    const before = cam.getState();
    cam.setState({ ratio: this.unit() / s });
    const o = this.origin();
    const p = { x: o.x + s * ((x0 + x1) / 2), y: o.y + s * ((y0 + y1) / 2) };
    const now = { cameraState: cam.getState() };
    const a = this.sigma.viewportToFramedGraph(p, now), b = this.sigma.viewportToFramedGraph({ x: width / 2, y: top + h / 2 }, now);
    const state = { ...cam.getState(), x: cam.x + (a.x - b.x), y: cam.y + (a.y - b.y) };
    if (animate && !reduceMotion()) { cam.setState(before); cam.animate(state, { duration: 400 }); } else cam.setState(state);
    this.fitted = true;
  }

  /* ---------- Coordinates ---------- */

  private toLayout(p: { x: number; y: number }): Pt {
    // Our own inverse of the paint transform (screen = origin + scale · layout), so painting and picking always agree.
    const o = this.origin(), s = this.scale();
    return { x: (p.x - o.x) / s, y: (p.y - o.y) / s };
  }

  /* ---------- Hit tests ---------- */

  /** The dot under p (the top one); `slop` (layout units, for a finger) also takes the nearest dot that close. */
  private nodeAt(p: Pt, slop = 0): string | null {
    let near: string | null = null, nearD = Infinity;
    for (let i = this.nodes.length - 1; i >= 0; i--) {
      const n = this.nodes[i], l = this.layout.node(n.key);
      if (!l || this.out.has(n.key)) continue;
      const d = Math.hypot((l.x ?? 0) - p.x, (l.y ?? 0) - p.y) - (n.r + 2);
      if (d <= 0) return n.key;
      if (d <= slop && d < nearD) { nearD = d; near = n.key; }
    }
    return near;
  }

  private edgeAt(p: Pt): string | null {
    const tol = Math.max(4, 6 / this.scale());
    let best: string | null = null, bestD = tol;
    for (const [k, g] of this.geoms) {
      if (this.out.has(k)) continue;
      const d = distToPath(p, g.pts);
      if (d < bestD) { bestD = d; best = k; }
    }
    return best;
  }

  /* ---------- Pointer (P10, P13–P17) ---------- */

  private wire() {
    const mc = this.sigma.getMouseCaptor();
    const additive = (e: MouseCoords) => {
      const o = e.original as MouseEvent;
      return !!(o.shiftKey || o.metaKey || o.ctrlKey);
    };
    mc.on("mousedown", (e) => {
      const p = this.toLayout(e);
      const k = this.nodeAt(p);
      const o = e.original as MouseEvent;
      if (k) this.drag = { key: k, x0: e.x, y0: e.y, moving: false };
      else if (o.shiftKey) { this.boxSel = { a: p, b: p, additive: true }; e.preventSigmaDefault(); }
    });
    mc.on("mousemovebody", (e) => {
      if (this.drag) {
        if (!this.drag.moving && Math.hypot(e.x - this.drag.x0, e.y - this.drag.y0) < 3) { e.preventSigmaDefault(); return; }
        this.drag.moving = true;
        const p = this.toLayout(e);
        const n = this.layout.node(this.drag.key);
        if (n) { n.fx = p.x; n.fy = p.y; n.x = p.x; n.y = p.y; }
        this.moved++;
        if (this.mode === "force") this.layout.animate(DRAG_ALPHA, DRAG_TARGET); else this.request();
        e.preventSigmaDefault();
        (e.original as MouseEvent).preventDefault();
      } else if (this.boxSel) {
        this.boxSel.b = this.toLayout(e);
        this.request();
        e.preventSigmaDefault();
        (e.original as MouseEvent).preventDefault();
      }
    });
    mc.on("mouseup", () => {
      if (this.drag?.moving) {
        this.pinned.add(this.drag.key);            // a dropped node stays where it is put
        this.layout.release();
        this.on.pins([...this.pinned]);
      }
      this.drag = null;
      if (this.boxSel) {
        const { a, b, additive: add } = this.boxSel;
        this.boxSel = null;
        const [x0, x1] = [Math.min(a.x, b.x), Math.max(a.x, b.x)], [y0, y1] = [Math.min(a.y, b.y), Math.max(a.y, b.y)];
        if (x1 - x0 > 2 || y1 - y0 > 2) {
          const inside = this.layout.nodes().filter((n) => (n.x ?? 0) >= x0 && (n.x ?? 0) <= x1 && (n.y ?? 0) >= y0 && (n.y ?? 0) <= y1).map((n) => n.id);
          this.on.box(inside, add);
          this.suppressClick = true;
        }
        this.paint();
      }
    });
    mc.on("mousemove", (e) => {
      if (this.drag || this.boxSel) return;
      const p = this.toLayout(e);
      const k = this.nodeAt(p);
      const next = k ? { t: "node" as const, key: k } : (() => { const ek = this.edgeAt(p); return ek ? { t: "edge" as const, key: ek } : null; })();
      if (next?.key !== this.hover?.key || next?.t !== this.hover?.t) {
        this.hover = next;
        this.container.style.cursor = next ? "pointer" : "";
        this.request();
      }
    });
    mc.on("mouseleave", () => { if (this.hover) { this.hover = null; this.request(); } });
    // A finger is wider than a pointer: taps also take the nearest dot within TAP_SLOP screen px.
    const isTouch = (e: MouseCoords) => typeof TouchEvent !== "undefined" && e.original instanceof TouchEvent;
    const slop = (e: MouseCoords) => (isTouch(e) ? TAP_SLOP / this.scale() : 0);
    const pick = (e: MouseCoords) => {
      if (this.suppressClick) { this.suppressClick = false; return; }
      const p = this.toLayout(e);
      const k = this.nodeAt(p, slop(e));
      if (k) return this.on.pick({ t: "node", key: k }, additive(e));
      const ek = this.edgeAt(p);
      this.on.pick(ek ? { t: "edge", key: ek } : null, additive(e));
    };
    this.sigma.on("clickStage", ({ event }) => pick(event));
    this.sigma.on("doubleClickStage", ({ event, preventSigmaDefault }) => {
      preventSigmaDefault();             // a double-click on empty space does nothing (as in Neo4j); nor does sigma's double-tap zoom
      if (isTouch(event)) return;        // double-taps are ours (below)
      const k = this.nodeAt(this.toLayout(event));
      if (k) this.on.expand(k);
    });
    this.wireDoubleTap(slop);
  }
  private suppressClick = false;
  private taps = new AbortController();

  /** Double-tap to expand (step 14). Sigma times a double-tap by when its handler runs (300 ms), so a phone busy
   * drawing the first tap's selection missed normal double-taps. Here the gap is the events' own timestamps: the
   * second finger down at most DOUBLE_TAP_MS after the first lift, within DOUBLE_TAP_MOVE px of it, one finger, no drag.
   * The dot is the one the first tap found (a finger drifts between taps). Pinch and pan never count. */
  private wireDoubleTap(slop: (e: MouseCoords) => number) {
    const c = this.container;
    let down: { x: number; y: number; t: number } | null = null;
    let prev: { x: number; y: number; t: number; key: string | null } | null = null;
    const local = (t: Touch) => { const r = c.getBoundingClientRect(); return { x: t.clientX - r.left, y: t.clientY - r.top }; };
    const opts = { passive: true, capture: true, signal: this.taps.signal } as const;
    c.addEventListener("touchstart", (e) => {
      if (e.touches.length !== 1) { down = null; prev = null; return; }
      down = { ...local(e.touches[0]), t: e.timeStamp };
    }, opts);
    c.addEventListener("touchmove", (e) => {
      if (!down) return;
      const q = e.touches.length === 1 ? local(e.touches[0]) : null;
      if (!q || Math.hypot(q.x - down.x, q.y - down.y) > TAP_MOVE) { down = null; prev = null; }
    }, opts);
    c.addEventListener("touchend", (e) => {
      const d = down;
      down = null;
      if (!d || e.touches.length) return;
      if (prev && d.t - prev.t <= DOUBLE_TAP_MS && Math.hypot(d.x - prev.x, d.y - prev.y) <= DOUBLE_TAP_MOVE) {
        const k = prev.key;
        prev = null;
        if (k) this.on.expand(k);
        return;
      }
      const key = this.nodeAt(this.toLayout(d), slop({ original: e } as unknown as MouseCoords));
      prev = { x: d.x, y: d.y, t: e.timeStamp, key };
    }, opts);
  }

  /* ---------- Painting ---------- */

  private captionOf(n: ViewNode): CaptionLine[] {
    const c = this.captions.get(n.key);
    if (c && c.text === n.caption) return c.lines;
    this.measureCtx.font = nodeFont();
    const lines = nameLines(n.caption, (s) => this.measureCtx.measureText(s).width);
    this.captions.set(n.key, { text: n.caption, lines });
    return lines;
  }

  private nodePaint(n: ViewNode, x: number, y: number, caps: boolean, ring: string | null, alpha: number, iconScale: number) {
    return { x, y, r: n.r, caption: caps ? this.captionOf(n) : [], swatch: n.swatch, ring, alpha, icon: n.icon ?? null, iconScale, isCase: !!n.isCase };
  }

  /** The pre-87 grouping, rebuilt every paint (kept so PERF.cache = false measures the old cost). */
  private legacyPairs() {
    this.pairs = new Map();
    for (const l of this.links) {
      const id = l.from === l.to ? `loop:${l.from}` : [l.from, l.to].sort().join("\u0000");
      (this.pairs.get(id) ?? this.pairs.set(id, []).get(id)!).push(l);
    }
  }

  /** Every line's geometry from the dots' current places: fan out per pair (P5), loops in the widest gap (P6).
   * `onlyIf` keeps the old behaviour of building only the lines in view (PERF.cache off). */
  private buildGeoms(measure: (t: string) => number, onlyIf: ((x: number, y: number, m: number) => boolean) | null) {
    this.geoms.clear();
    this.geomAt = this.moved;
    const pos = (k: string) => { const n = this.layout.node(k); return { x: n?.x ?? 0, y: n?.y ?? 0 }; };
    for (const [id, group] of this.pairs) {
      const loop = id.startsWith("loop:");
      const first = loop ? group[0].from : group[0].from < group[0].to ? group[0].from : group[0].to;
      const bends = fanOut(group.length);
      let loopAt = 0;
      if (loop) {
        const c = pos(first);
        const angles = PERF.cache
          ? [...(this.neighbours.get(first) ?? [])].filter((k) => k !== first).map((k) => { const q = pos(k); return Math.atan2(q.y - c.y, q.x - c.x); })
          : this.links.filter((l) => l.from !== l.to && (l.from === first || l.to === first))
            .map((l) => { const q = pos(l.from === first ? l.to : l.from); return Math.atan2(q.y - c.y, q.x - c.x); });
        loopAt = widestGap(angles);
      }
      group.forEach((l, i) => {
        const a = pos(l.from), b = pos(l.to);
        const ra = this.byKey.get(l.from)?.r ?? 25, rb = this.byKey.get(l.to)?.r ?? 25;
        if (onlyIf && !loop && !onlyIf((a.x + b.x) / 2, (a.y + b.y) / 2, Math.hypot(a.x - b.x, a.y - b.y) / 2 + 40)) return;
        const bend = loop ? 0 : (l.from === first ? bends[i] : -bends[i]);
        const at = loop ? loopAt + ((i - (group.length - 1) / 2) * Math.PI) / 6 : 0;
        this.geoms.set(l.key, relGeometry(a, loop ? null : b, ra, rb, bend, at, l.caption, measure, l.arrow !== false));
      });
    }
  }

  paint() {
    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    if (!this.nodes.length) return;
    const s = this.scale();
    const o = this.origin();
    ctx.setTransform(dpr * s, 0, 0, dpr * s, dpr * o.x, dpr * o.y);
    const { width, height } = this.sigma.getDimensions();
    const v0 = this.toLayout({ x: 0, y: 0 }), v1 = this.toLayout({ x: width, y: height });
    const visible = (x: number, y: number, m: number) => x + m >= v0.x && x - m <= v1.x && y + m >= v0.y && y - m <= v1.y;
    const nodeMin = this.narrow ? PHONE_NODE_CAPTION_MIN_PX : MIN_CAPTION_PX, relMin = this.narrow ? PHONE_REL_CAPTION_MIN_PX : REL_CAPTION_MIN_PX;
    const nodeCaps = s * NODE_FONT >= nodeMin, relCaps = s * REL_FONT >= relMin;
    // Hover lights the neighbourhood and fades the rest (P17).
    const hn = this.hover?.t === "node" ? this.hover.key : null;
    const near = hn ? new Set([hn, ...(this.neighbours.get(hn) ?? [])]) : null;
    const he = this.hover?.t === "edge" ? this.links.find((l) => l.key === this.hover!.key) : null;
    const nearE = he ? new Set([he.from, he.to]) : null;
    const faded = (k: string) => (this.out.has(k) ? OUT_ALPHA : this.dim.has(k) ? DIM_ALPHA : 1);
    const nodeAlpha = (k: string) => Math.min(faded(k), near ? (near.has(k) ? 1 : FADED_ALPHA) : nearE ? (nearE.has(k) ? 1 : FADED_ALPHA) : 1);

    const light = PERF.motion && this.camMoving;            // camera moving: no captions, no heads
    const showRelCaps = relCaps && !light, showNodeCaps = nodeCaps && !light;
    const pos = (k: string) => { const n = this.layout.node(k); return { x: n?.x ?? 0, y: n?.y ?? 0 }; };
    ctx.font = nodeFont(REL_FONT);
    const measure = PERF.cache
      ? (t: string) => { let w = this.widths.get(t); if (w == null) { w = ctx.measureText(t).width; this.widths.set(t, w); } return w; }
      : (t: string) => ctx.measureText(t).width;
    if (!PERF.cache) this.legacyPairs();
    // Line geometry (P3-P6) depends on the dots' places only, so zoom, pan, hover and selection reuse it.
    if (!PERF.cache || this.geomAt !== this.moved) this.buildGeoms(measure, PERF.cache ? null : visible);
    // The hovered line and the selected ones (a few at most) show their whole caption on a label when the line's own
    // caption is cut short or hidden by the zoom (step 15). Such a line is drawn without its own caption under it.
    const callouts: RelGeom[] = [];
    const wantsCallout = (key: string) => (this.hover?.t === "edge" && this.hover.key === key) || (this.selEdges.size <= CALLOUT_MAX && this.selEdges.has(key));
    // Lines: lit ones (band) and faded ones are painted one by one; the plain rest in one batch (PERF.batch).
    const plain: RelGeom[] = [];
    for (const l of this.links) {
      const geom = this.geoms.get(l.key);
      if (!geom) continue;
      if (!geom.loop) {
        const a = geom.pts[0], b = geom.pts[geom.pts.length - 1];
        if (!visible((a.x + b.x) / 2, (a.y + b.y) / 2, Math.hypot(a.x - b.x, a.y - b.y) / 2 + 40)) continue;
      }
      const lit = this.selEdges.has(l.key) ? SELECTED : this.hover?.t === "edge" && this.hover.key === l.key ? HOVER : null;
      const alpha = Math.min(faded(l.key), near ? (l.from === hn || l.to === hn ? 1 : FADED_ALPHA) : he ? (l.key === he.key ? 1 : FADED_ALPHA) : 1);
      if (PERF.batch && !lit && alpha === 1) { plain.push(geom); continue; }
      const call = !!lit && !!geom.full && (!showRelCaps || geom.caption !== geom.full) && wantsCallout(l.key);
      if (call) callouts.push(geom);
      paintRel(ctx, { geom, band: lit, alpha }, showRelCaps && !call);
    }
    if (plain.length) {
      ctx.globalAlpha = 1;
      ctx.lineCap = "butt"; ctx.lineJoin = "round";
      ctx.strokeStyle = REL_COLOR; ctx.lineWidth = REL_WIDTH;
      ctx.beginPath();
      for (const g of plain) traceRel(ctx, g, showRelCaps && g.caption && !g.loop ? g.gap / 2 : 0);
      ctx.stroke();
      if (!light && s * HEAD >= 1.5) {                       // heads smaller than 1.5 px are not drawn
        ctx.fillStyle = REL_COLOR;
        ctx.beginPath();
        for (const g of plain) if (g.arrow) traceHead(ctx, g);
        ctx.fill();
      }
      if (showRelCaps) {
        ctx.fillStyle = REL_TEXT; ctx.font = nodeFont(REL_FONT); ctx.textAlign = "center"; ctx.textBaseline = "middle";
        for (const g of plain) {
          if (!g.caption) continue;
          const c = Math.cos(g.angle), sn = Math.sin(g.angle);
          ctx.setTransform(dpr * s * c, dpr * s * sn, -dpr * s * sn, dpr * s * c, dpr * (o.x + s * g.mid.x), dpr * (o.y + s * g.mid.y));
          ctx.fillText(g.caption, 0, 0.5);
        }
        ctx.setTransform(dpr * s, 0, 0, dpr * s, dpr * o.x, dpr * o.y);
      }
    }
    // Nodes, with the ringed ones drawn last so their rings sit on top.
    const ringOf = (k: string) => (this.selNodes.has(k) ? SELECTED : this.focusKey === k ? FOCUS : hn === k ? HOVER : null);
    if (PERF.batch) {
      // Plain dots grouped by colour and fade: one path, one fill and one stroke per group; ringed dots after, alone.
      const groups = new Map<string, { sw: Swatch; alpha: number; ns: ViewNode[] }>();
      const ringed: ViewNode[] = [];
      for (const n of this.nodes) {
        const { x, y } = pos(n.key);
        if (!visible(x, y, n.r + 12)) continue;
        if (ringOf(n.key)) { ringed.push(n); continue; }
        const alpha = nodeAlpha(n.key), id = `${n.swatch.fill}|${n.swatch.border}|${alpha}`;
        (groups.get(id) ?? groups.set(id, { sw: n.swatch, alpha, ns: [] }).get(id)!).ns.push(n);
      }
      ctx.lineWidth = NODE_BORDER;
      for (const { sw, alpha, ns } of groups.values()) {
        ctx.globalAlpha = alpha;
        ctx.beginPath();
        for (const n of ns) { const { x, y } = pos(n.key); ctx.moveTo(x + n.r, y); ctx.arc(x, y, n.r, 0, Math.PI * 2); }
        ctx.fillStyle = sw.fill; ctx.fill();
        ctx.lineWidth = sw.width ?? NODE_BORDER; ctx.strokeStyle = sw.border; ctx.stroke();
        // Icons (4zx2): one path and one stroke per icon colour and dot size, while an icon is 8px or more on screen.
        if (!light) {
          const icons = new Map<number, Path2D>();
          for (const n of ns) {
            if (!n.icon || !showsIcon(n.r, s)) continue;
            const { x, y } = pos(n.key), size = 2 * n.r * ICON_SHARE, k = size / 24;
            const path = icons.get(n.r) ?? icons.set(n.r, new Path2D()).get(n.r)!;
            path.addPath(iconPath(n.icon), new DOMMatrix([k, 0, 0, k, x - size / 2, y - size / 2]));
          }
          if (icons.size) {
            ctx.strokeStyle = sw.text; ctx.lineCap = "round"; ctx.lineJoin = "round";
            for (const [r, path] of icons) { ctx.lineWidth = (2 * 2 * r * ICON_SHARE) / 24; ctx.stroke(path); }
            ctx.lineCap = "butt";
          }
        }
      }
      // Names under the dots, after every dot, so a neighbour's circle never covers one.
      if (showNodeCaps) {
        for (const { alpha, ns } of groups.values()) {
          ctx.globalAlpha = alpha;
          for (const n of ns) { const { x, y } = pos(n.key); paintName(ctx, x, y + n.r, this.captionOf(n), !!n.isCase); }
        }
      }
      ctx.globalAlpha = 1;
      for (const n of ringed) { const { x, y } = pos(n.key); paintNode(ctx, this.nodePaint(n, x, y, showNodeCaps, ringOf(n.key), nodeAlpha(n.key), light ? 0 : s), showNodeCaps); }
      if (this.mode === "force" && this.pinned.size) {
        // A pinned node carries a small pin mark at its top right.
        ctx.fillStyle = "#2A2C34";
        ctx.beginPath();
        for (const k of this.pinned) {
          const n = this.byKey.get(k); if (!n) continue;
          const { x, y } = pos(k), px = x + n.r * 0.72, py = y - n.r * 0.72;
          ctx.moveTo(px + 3.5, py); ctx.arc(px, py, 3.5, 0, Math.PI * 2);
        }
        ctx.fill();
      }
    } else {
      const order = [...this.nodes].sort((p, q) => Number(!!ringOf(p.key)) - Number(!!ringOf(q.key)));
      for (const n of order) {
        const { x, y } = pos(n.key);
        if (!visible(x, y, n.r + 12)) continue;
        paintNode(ctx, this.nodePaint(n, x, y, showNodeCaps, ringOf(n.key), nodeAlpha(n.key), light ? 0 : s), showNodeCaps);
        if (this.pinned.has(n.key) && this.mode === "force") {
          // A pinned node carries a small pin mark at its top right.
          ctx.beginPath();
          ctx.arc(x + n.r * 0.72, y - n.r * 0.72, 3.5, 0, Math.PI * 2);
          ctx.fillStyle = "#2A2C34";
          ctx.fill();
        }
      }
    }
    if (this.boxSel) {
      const { a, b } = this.boxSel;
      ctx.fillStyle = "rgba(106, 198, 255, 0.12)";
      ctx.strokeStyle = "rgba(40, 112, 194, 0.8)";
      ctx.lineWidth = 1 / s;
      ctx.fillRect(Math.min(a.x, b.x), Math.min(a.y, b.y), Math.abs(a.x - b.x), Math.abs(a.y - b.y));
      ctx.strokeRect(Math.min(a.x, b.x), Math.min(a.y, b.y), Math.abs(a.x - b.x), Math.abs(a.y - b.y));
    }
    const hovered = hn ? this.byKey.get(hn) : null;
    if (callouts.length || hovered?.kind) {
      // In screen px, over everything, kept inside the frame.
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      for (const g of callouts) paintCallout(ctx, g.full, o.x + s * g.mid.x, o.y + s * g.mid.y, width, height, FIT_TOP);
      // A hovered dot names its kind in words (never meaning by colour or icon alone): "Rosa Lima · person", above it.
      if (hovered?.kind) {
        const { x, y } = pos(hovered.key);
        paintCallout(ctx, `${hovered.title} · ${hovered.kind}`, o.x + s * x, o.y + s * (y - hovered.r) - 16, width, height, FIT_TOP);
      }
    }
  }
}
