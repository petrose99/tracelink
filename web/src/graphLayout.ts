import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type Simulation, type SimulationNodeDatum } from "d3-force";

/* Layouts for the Neo4j-style drawing (research 85, principles P9–P12). d3-force (ISC) is the physics; the settings
 * are Neo4j Browser's published design values; the code is ours. Coordinates are layout units with y pointing down. */

export const CHARGE = -400;
export const LINK_GAP = 120;              // link length = r1 + r2 + 120: room for the names under the dots (4zx2)
export const COLLIDE_PAD = 25;            // collision radius = r + 25: circles never overlap
export const CENTRE_PULL = 0.03;
export const VELOCITY_DECAY = 0.4;
export const ALPHA_MIN = 0.05;
export const PRE_TICKS = 300;             // run before the first paint, so the picture arrives settled
export const DRAG_ALPHA = 0.8, DRAG_TARGET = 0.09;
export const BIG = 400;                   // above this many nodes the first settle runs in a worker

export interface LNode extends SimulationNodeDatum { id: string; r: number }
export interface LLink { source: string | LNode; target: string | LNode }

/** A force layout that keeps its nodes between updates: nodes already placed stay where they are, new ones start at a
 * given point (their parent, P11) and the rest eases around them. */
export class ForceLayout {
  readonly sim: Simulation<LNode, LLink>;
  private byId = new Map<string, LNode>();
  private frame = 0;
  onTick: () => void = () => {};
  /** Called when an animated run cools to a stop. */
  onEnd: () => void = () => {};

  constructor() {
    this.sim = forceSimulation<LNode, LLink>()
      .velocityDecay(VELOCITY_DECAY)
      .alphaMin(ALPHA_MIN)
      .force("charge", forceManyBody<LNode>().strength(CHARGE))
      .force("x", forceX<LNode>(0).strength(CENTRE_PULL))
      .force("y", forceY<LNode>(0).strength(CENTRE_PULL))
      .force("collide", forceCollide<LNode>().radius((n) => n.r + COLLIDE_PAD))
      .stop();   // we tick it ourselves: before the first paint, or one step per animation frame
  }

  node(id: string): LNode | undefined { return this.byId.get(id); }
  nodes(): LNode[] { return this.sim.nodes(); }

  /** Replace the node and link sets. `start` gives a new node its first position. */
  set(nodes: { id: string; r: number }[], links: { source: string; target: string }[], start: (id: string) => { x: number; y: number }) {
    const next = new Map<string, LNode>();
    for (const n of nodes) {
      const old = this.byId.get(n.id);
      if (old) { old.r = n.r; next.set(n.id, old); continue; }
      const p = start(n.id);
      next.set(n.id, { id: n.id, r: n.r, x: p.x, y: p.y });
    }
    this.byId = next;
    this.sim.nodes([...next.values()]);
    const usable = links.filter((l) => l.source !== l.target && next.has(l.source) && next.has(l.target));
    this.linkList = usable;
    this.sim.force("link", forceLink<LNode, LLink>(usable.map((l) => ({ ...l })))
      .id((n) => n.id)
      .distance((l) => (l.source as LNode).r + (l.target as LNode).r + LINK_GAP));
    (this.sim.force("collide") as ReturnType<typeof forceCollide<LNode>>).radius((n) => n.r + COLLIDE_PAD);
  }

  /** Run to rest without painting (at most PRE_TICKS steps). A big drawing settles in a worker instead, painting as it
   * goes, so the page never freezes (P21); `onSettled` fires when it is done. Returns true if it settled here. */
  settle(alpha = 1, onSettled: () => void = () => {}): boolean {
    this.stop();
    this.sim.alpha(alpha).alphaTarget(0);
    const ns = this.sim.nodes();
    if (ns.length > BIG && typeof Worker === "function") {
      // Start big drawings on a sunflower spiral sized to their count, then let the forces work.
      if (alpha >= 1) ns.forEach((n, i) => { const a = i * 2.39996, rr = 60 * Math.sqrt(i); n.x = rr * Math.cos(a); n.y = rr * Math.sin(a); });
      this.worker?.terminate();
      const w = new Worker(new URL("./layoutWorker.ts", import.meta.url), { type: "module" });
      this.worker = w;
      const ids = ns.map((n) => n.id);
      w.onmessage = (ev: MessageEvent<{ xy: Float64Array; done: boolean }>) => {
        if (this.worker !== w) return;
        const { xy, done } = ev.data;
        ids.forEach((id, i) => { const n = this.byId.get(id); if (n && n.fx == null) { n.x = xy[2 * i]; n.y = xy[2 * i + 1]; n.vx = 0; n.vy = 0; } });
        this.onTick();
        if (done) { w.terminate(); this.worker = null; this.sim.alpha(ALPHA_MIN); onSettled(); }
      };
      w.postMessage({
        nodes: ns.map((n) => ({ id: n.id, r: n.r, x: n.x, y: n.y, fx: n.fx, fy: n.fy })), links: this.linkList,
        charge: CHARGE, gap: LINK_GAP, pad: COLLIDE_PAD, pull: CENTRE_PULL, decay: VELOCITY_DECAY, alphaMin: ALPHA_MIN, maxTicks: PRE_TICKS,
      });
      return false;
    }
    for (let i = 0; i < PRE_TICKS && this.sim.alpha() > ALPHA_MIN; i++) this.sim.tick();
    return true;
  }
  private worker: Worker | null = null;
  private linkList: { source: string; target: string }[] = [];

  /** Run step by step on animation frames until the layout cools (or forever while a target is held, e.g. a drag). */
  animate(alpha: number, target = 0) {
    this.sim.alpha(Math.max(this.sim.alpha(), alpha)).alphaTarget(target);
    if (this.frame) return;
    const step = () => {
      this.sim.tick();
      this.onTick();
      if (this.sim.alpha() > ALPHA_MIN || this.sim.alphaTarget() > 0) this.frame = requestAnimationFrame(step);
      else { this.frame = 0; this.onEnd(); }
    };
    this.frame = requestAnimationFrame(step);
  }

  release() { this.sim.alphaTarget(0); }
  stop() { if (this.frame) cancelAnimationFrame(this.frame); this.frame = 0; this.worker?.terminate(); this.worker = null; }
}

/** A top-down layered layout along line direction (P12): each node's layer is the longest chain of arrows above it
 * (cycles broken where a depth-first walk meets a node still open), then each layer is ordered by the average place of
 * its neighbours in the layers above and below (a few sweeps) to cut crossings, and centred. */
export function treeLayout(ids: string[], links: { source: string; target: string }[], gapX = 110, gapY = 130): Map<string, { x: number; y: number }> {
  const out = new Map<string, string[]>(), inn = new Map<string, string[]>();
  for (const id of ids) { out.set(id, []); inn.set(id, []); }
  // Drop back edges so the arrows form a DAG.
  const state = new Map<string, 1 | 2>();
  const keep: { source: string; target: string }[] = [];
  const adj = new Map<string, string[]>(ids.map((id) => [id, []]));
  for (const l of links) if (l.source !== l.target && adj.has(l.source) && adj.has(l.target)) adj.get(l.source)!.push(l.target);
  const visit = (v: string) => {
    state.set(v, 1);
    for (const w of adj.get(v)!) {
      if (state.get(w) === 1) continue;            // back edge: dropped
      keep.push({ source: v, target: w });
      if (!state.has(w)) visit(w);
    }
    state.set(v, 2);
  };
  for (const id of ids) if (!state.has(id)) visit(id);
  for (const l of keep) { out.get(l.source)!.push(l.target); inn.get(l.target)!.push(l.source); }
  // Longest path layering.
  const layer = new Map<string, number>();
  const depth = (v: string): number => {
    const known = layer.get(v);
    if (known != null) return known;
    layer.set(v, 0);
    const d = Math.max(0, ...inn.get(v)!.map((u) => depth(u) + 1));
    layer.set(v, d);
    return d;
  };
  ids.forEach(depth);
  const layers: string[][] = [];
  for (const id of ids) (layers[layer.get(id)!] ??= []).push(id);
  // Barycentre sweeps, down then up.
  const place = new Map<string, number>();
  const index = () => layers.forEach((L) => L.forEach((v, i) => place.set(v, i)));
  index();
  const avg = (vs: string[]) => (vs.length ? vs.reduce((s, v) => s + (place.get(v) ?? 0), 0) / vs.length : Infinity);
  for (let pass = 0; pass < 4; pass++) {
    for (let i = 1; i < layers.length; i++) { layers[i]?.sort((a, b) => avg(inn.get(a)!) - avg(inn.get(b)!)); index(); }
    for (let i = layers.length - 2; i >= 0; i--) { layers[i]?.sort((a, b) => avg(out.get(a)!) - avg(out.get(b)!)); index(); }
  }
  const pos = new Map<string, { x: number; y: number }>();
  const top = -((layers.length - 1) * gapY) / 2;
  layers.forEach((L, li) => (L ?? []).forEach((v, i) => pos.set(v, { x: (i - (L.length - 1) / 2) * gapX, y: top + li * gapY })));
  return pos;
}
