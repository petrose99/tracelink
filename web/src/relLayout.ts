import type { DrawEdge, DrawKind, DrawNode, Drawing } from "./data";

/* The fixed ring layout of the Relationships drawing (map #147, #155; research 73 §3; The Graph Interaction Rule).
 * No physics and no motion: the same answer always draws the same picture. This firm sits in the centre, the things it
 * holds or deals with (an account, an address, a director, a foreign party, a clearing agent) on an inner ring in the
 * fixed source-family order, and the other firms on an outer ring next to the thing they share. Nothing is sized or
 * ordered by importance (rule 6). */

export const FAMILY_ORDER = ["register", "bank", "customs", "invoices", "returns", "questions"];

const KIND_WORD: Record<DrawKind, string> = {
  firm: "Firm",
  person: "Person (director or owner)",
  account: "Bank account",
  address: "Address",
  agent: "Clearing agent",
  foreign: "Party abroad",
  party: "Trading partner",
};
export const kindWord = (k: DrawKind) => KIND_WORD[k] ?? "Party";

/** What a dot says on the drawing, in everyday words. */
export function nodeName(n: DrawNode): string {
  if (n.kind === "firm") return n.label ?? n.ref ?? "A firm without a case reference";
  return n.label ?? KIND_WORD[n.kind];
}

/** A hub is one counted dot, never opened through (Graph Interaction Rule 5; report 69 §4.3). */
export function hubCount(n: DrawNode): string | null {
  if (!n.hub || n.count == null) return null;
  return n.kind === "agent" ? `${n.count} clients` : `${n.count} taxpayers`;
}

const famIdx = (f: string | null) => (f == null ? -1 : (FAMILY_ORDER.indexOf(f) + 1 || FAMILY_ORDER.length + 1));
const kindIdx = (k: DrawKind) => ["firm", "account", "address", "person", "foreign", "party", "agent"].indexOf(k);

/** The one order everything uses (drawing ring, keyboard, table): this firm, then source family, then type, then name. */
export function tableOrder(a: DrawNode, b: DrawNode): number {
  if (a.seed !== b.seed) return a.seed ? -1 : 1;
  return famIdx(a.family) - famIdx(b.family) || kindIdx(a.kind) - kindIdx(b.kind) || nodeName(a).localeCompare(nodeName(b)) || a.key.localeCompare(b.key);
}

export interface Placed { x: number; y: number; angle: number }

/** Spread wanted angles so that no two sit closer than `gap` radians, keeping their order around the ring. */
function spread(wanted: { key: string; a: number }[], gap: number): Map<string, number> {
  const out = new Map<string, number>();
  const xs = [...wanted].sort((p, q) => p.a - q.a || p.key.localeCompare(q.key));
  const n = xs.length;
  if (!n) return out;
  if (n * gap >= 2 * Math.PI) gap = (2 * Math.PI) / n;
  const a = xs.map((p) => p.a);
  for (let pass = 0; pass < 50; pass++) {
    let moved = false;
    for (let i = 1; i < n; i++)
      if (a[i] - a[i - 1] < gap - 1e-9) { a[i] = a[i - 1] + gap; moved = true; }
    if (n > 1 && a[0] + 2 * Math.PI - a[n - 1] < gap - 1e-9) {
      const over = gap - (a[0] + 2 * Math.PI - a[n - 1]);
      for (let i = 0; i < n; i++) a[i] -= (over * (n - i)) / n;
      moved = true;
    }
    if (!moved) break;
  }
  xs.forEach((p, i) => out.set(p.key, a[i]));
  return out;
}

/** Positions for the shown dots. `shown` is in table order; the seed is the drawing's centre. */
export function ringLayout(d: Drawing, shown: DrawNode[], edges: DrawEdge[]): Map<string, Placed> {
  const pos = new Map<string, Placed>();
  const put = (k: string, r: number, a: number) => pos.set(k, { x: r * Math.cos(a), y: r * Math.sin(a), angle: a });
  pos.set(d.seed, { x: 0, y: 0, angle: 0 });
  // A group case (4zk): the other members of the case sit close round the one asked, so what links them sits between.
  const seeds = shown.filter((n) => n.seed && n.key !== d.seed);
  seeds.forEach((n, i) => put(n.key, 0.7, (2 * Math.PI * (i + 0.5)) / seeds.length));
  const things = shown.filter((n) => !n.seed && n.kind !== "firm");
  const firms = shown.filter((n) => !n.seed && n.kind === "firm");
  const start = -Math.PI / 2;   // the first family at the top, clockwise on screen
  things.forEach((n, i) => put(n.key, 1.2, start + (2 * Math.PI * i) / Math.max(things.length, 1)));
  if (!firms.length) return pos;
  const r = things.length ? 2.3 : 1.4;
  // Each other firm sits beside the thing(s) it shares with this firm; a firm joined only by a direct line (a check's
  // own line, a possible link) takes the next free place.
  const thingAngle = new Map(things.map((n) => [n.key, pos.get(n.key)!.angle]));
  const wanted: { key: string; a: number }[] = [];
  // Free places for firms with no shared thing: the midpoints between neighbouring inner dots, so their own line never
  // runs along a thing's line and seems to start there.
  const inner = things.map((n) => thingAngle.get(n.key)!).sort((p, q) => p - q);
  const slots = inner.length ? inner.map((a, i) => (i + 1 < inner.length ? (a + inner[i + 1]) / 2 : (a + inner[0] + 2 * Math.PI) / 2)) : [];
  let free = 0;
  const direct = firms.filter((f) => !edges.some((e) => (e.from === f.key && thingAngle.has(e.to)) || (e.to === f.key && thingAngle.has(e.from))));
  firms.forEach((f) => {
    const via = edges.flatMap((e) => (e.from === f.key ? [e.to] : e.to === f.key ? [e.from] : [])).filter((k) => thingAngle.has(k));
    let a: number;
    if (via.length) {
      // circular mean of the shared things' angles
      const sx = via.reduce((s, k) => s + Math.cos(thingAngle.get(k)!), 0), sy = via.reduce((s, k) => s + Math.sin(thingAngle.get(k)!), 0);
      a = Math.atan2(sy, sx);
    } else if (slots.length) {
      const i = free++;
      a = slots[i % slots.length] + (Math.floor(i / slots.length) * Math.PI) / (3 * slots.length);
    } else {
      a = start + (2 * Math.PI * direct.indexOf(f)) / Math.max(direct.length, 1);
    }
    wanted.push({ key: f.key, a: ((a - start) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) + start });
  });
  for (const [k, a] of spread(wanted, Math.PI / 7)) put(k, r, a);
  return pos;
}

/** Where a dot's name goes, so names point away from the centre and never cross it. */
export function labelSide(p: Placed, seed: boolean): "right" | "left" | "above" | "below" {
  if (seed) return "below";
  const c = Math.cos(p.angle), s = Math.sin(p.angle);
  if (Math.abs(c) >= 0.5) return c > 0 ? "right" : "left";
  return s > 0 ? "above" : "below";
}
