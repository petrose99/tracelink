import type { DrawEdge, DrawNode, GraphMode } from "./data";
import { graphId } from "./graphSource";

/* Research 86 features drawn from what is already on screen (map #147, step 11): the time window (§2 Slicer, T1–T4),
 * the shortest path between two dots (§7, research 73 §8 limits) and the keys a saved view or an export sends
 * (§3 V4, §4). Pure functions; the controls are in GraphTools.tsx. */

/* ---------- Time (research 86 §2) ---------- */

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2025-03" → "March 2025". */
export const monthWords = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1] ?? "?"} ${m.slice(0, 4)}`;
/** "2025-03" → "Mar 2025". */
export const monthShort = (m: string) => `${(MONTHS[Number(m.slice(5, 7)) - 1] ?? "?").slice(0, 3)} ${m.slice(0, 4)}`;

/** The month of a date or period: "2025-03-14" → "2025-03", "2024Q2" → "2024-04", "2024" → "2024-01". */
function monthOf(s: string | null | undefined): string | null {
  if (!s) return null;
  const q = /^(\d{4})Q([1-4])$/.exec(s);
  if (q) return `${q[1]}-${String((Number(q[2]) - 1) * 3 + 1).padStart(2, "0")}`;
  const m = /^(\d{4})(?:-(\d{2}))?/.exec(s);
  return m ? `${m[1]}-${m[2] ?? "01"}` : null;
}

/** When a line starts (and, for a state, ends), in months. `null` start = the line has no date. */
export function lineSpan(e: DrawEdge): { from: string | null; to: string | null } {
  switch (e.dateKind) {
    case "event": return { from: monthOf(e.byMonth?.[0]?.month ?? e.date ?? e.dates?.first), to: null };
    case "period": return { from: monthOf(e.dates?.first ?? e.period), to: null };
    case "state": return { from: monthOf(e.validFrom), to: monthOf(e.validTo) };
    default: return { from: null, to: null };
  }
}

/** Every month from the first dated line to the last, oldest first, and records per month for the histogram (T2):
 * a summed line's months from `byMonth`, else the line counted once where it starts or ends. */
export function timeline(edges: DrawEdge[]): { months: string[]; counts: number[] } {
  const per = new Map<string, number>();
  const add = (m: string | null, n = 1) => { if (m) per.set(m, (per.get(m) ?? 0) + n); };
  let last: string | null = null;
  for (const e of edges) {
    if (e.byMonth?.length) e.byMonth.forEach((b) => add(monthOf(b.month), b.n));
    else add(lineSpan(e).from);
    const end = monthOf(e.dates?.last) ?? lineSpan(e).to;
    if (end && (!last || end > last)) last = end;
  }
  const have = [...per.keys()].sort();
  if (!have.length) return { months: [], counts: [] };
  const months: string[] = [];
  const stop = last && last > have[have.length - 1] ? last : have[have.length - 1];
  for (let [y, m] = have[0].split("-").map(Number); ; m++) {
    if (m > 12) { m = 1; y++; }
    const k = `${y}-${String(m).padStart(2, "0")}`;
    months.push(k);
    if (k >= stop || months.length > 1200) break;
  }
  return { months, counts: months.map((k) => per.get(k) ?? 0) };
}

/** The drawing as it stood at the end of `month` (T3, T4): lines that had not started yet, or a state that had already
 * ended, are out; a dot is out when every line it has is out (the case's own dot never is). Lines with no date stay. */
export function outsideAt(nodes: DrawNode[], edges: DrawEdge[], month: string) {
  const outE = new Set<string>();
  let undated = 0;
  for (const e of edges) {
    const { from, to } = lineSpan(e);
    if (!from) { undated++; continue; }
    if (from > month || (to && to < month)) outE.add(e.key);
  }
  const lines = new Map<string, { all: number; out: number }>();
  for (const e of edges) for (const k of [e.from, e.to]) {
    const c = lines.get(k) ?? { all: 0, out: 0 };
    c.all++; if (outE.has(e.key)) c.out++;
    lines.set(k, c);
  }
  const outN = nodes.filter((n) => !n.seed && (lines.get(n.key)?.all ?? 0) > 0 && lines.get(n.key)!.out === lines.get(n.key)!.all).map((n) => n.key);
  return { edges: [...outE], nodes: outN, undated };
}

/* ---------- Shortest path (research 86 §7; research 73 §8: at most 4 steps, never through a hub, records first) ---------- */

export const PATH_MAX = 4;
export interface Path { nodes: string[]; edges: string[]; possible: number }

/** The first shortest path between two dots among the lines drawn, at most PATH_MAX steps, never through a hub. Lines
 * from records are tried first; a possible link is used only when records alone give no path. Null when none. */
export function shortestPath(nodes: DrawNode[], edges: DrawEdge[], a: string, b: string, skip: ReadonlySet<string> = new Set()): Path | null {
  const hub = new Set(nodes.filter((n) => n.hub).map((n) => n.key));
  const on = new Set(nodes.map((n) => n.key));
  const search = (withPossible: boolean): Path | null => {
    const adj = new Map<string, { to: string; e: DrawEdge }[]>();
    for (const e of edges) {
      if (e.from === e.to || skip.has(e.key) || !on.has(e.from) || !on.has(e.to)) continue;
      if (!withPossible && e.status === "possible") continue;
      (adj.get(e.from) ?? adj.set(e.from, []).get(e.from)!).push({ to: e.to, e });
      (adj.get(e.to) ?? adj.set(e.to, []).get(e.to)!).push({ to: e.from, e });
    }
    const prev = new Map<string, { k: string; e: DrawEdge }>([[a, { k: "", e: null as unknown as DrawEdge }]]);
    let ring = [a];
    for (let step = 0; step < PATH_MAX && ring.length; step++) {
      const next: string[] = [];
      for (const k of ring) {
        if (k !== a && hub.has(k)) continue;              // a hub is counted, never walked through
        for (const { to, e } of adj.get(k) ?? []) {
          if (prev.has(to)) continue;
          prev.set(to, { k, e });
          if (to === b) {
            const ns = [b], es: DrawEdge[] = [];
            for (let c = b; c !== a;) { const p = prev.get(c)!; es.unshift(p.e); ns.unshift(p.k); c = p.k; }
            return { nodes: ns, edges: es.map((x) => x.key), possible: es.filter((x) => x.status === "possible").length };
          }
          next.push(to);
        }
      }
      ring = next;
    }
    return null;
  };
  return search(false) ?? search(true);
}

/* ---------- Lasting keys (research 86 §3 V4; contract "Workspace") ---------- */

const KEY = /^[A-Za-z0-9_.:|/-]{1,160}$/;

/** The key a saved view stores for a drawing key: the drawing key itself, or null when it has none that lasts. */
export function lastingKey(key: string, _mode?: GraphMode): string | null {
  return KEY.test(key) ? key : null;
}
/** The graph id an export sends. */
export function exportKey(key: string): string | null {
  const id = graphId(key);
  return KEY.test(id) ? id : null;
}
