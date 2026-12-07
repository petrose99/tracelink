/**
 * A route (4zy) on the case drawing: which dots and lines each step lights, and what must be added for the route to
 * show. A drawing line belongs to a step when it rests on one of the step's records (a "Pays · 4" line carries its
 * payments' ids) and joins two of the step's dots. A stop not yet in the drawing is added; a step with no line of its
 * own gets one, carrying the step's records.
 */
import type { DrawEdge, DrawKind, DrawNode, Drawing, Route, RouteStep } from "./data";
import { graphId } from "./graphSource";

const KIND: Record<string, DrawKind> = { Taxpayer: "firm", Person: "person", BankAccount: "account", Address: "address",
  ClearingAgent: "agent", ForeignParty: "foreign" };
const LINE: Record<string, [string, string]> = {   // step kind -> [caption, family] for a line the drawing lacks
  directs: ["Director", "register"], owns: ["Owns", "register"], payments: ["Pays", "bank"], imports: ["Imports from", "customs"],
  agent: ["Lodged by", "customs"], invoices: ["Invoiced by", "invoices"], discloses: ["Names as related", "returns"],
  payee: ["Reports as payee", "returns"], possible: ["May be the same", "questions"], other: ["Linked", "register"],
};

/** The ids of a step that are dots on the drawing: its two stops, and a shared account or address between them. */
export const stepDots = (s: RouteStep): string[] =>
  s.kind === "account" || s.kind === "address" ? s.nodes.slice(0, 1).concat(s.nodes.slice(1, -1), s.nodes.slice(-1)) : s.stops;

export interface RouteInDrawing { nodes: DrawNode[]; edges: DrawEdge[]; steps: { dots: string[]; lines: string[] }[] }

/** Per step, the drawing's dot and line keys; plus the dots and lines to add first (none once they are added). */
export function routeInDrawing(d: Drawing, r: Route, kinds: Record<string, string>, names: Record<string, string>): RouteInDrawing {
  const keyOf = new Map(d.nodes.map((n) => [graphId(n.key), n.key]));
  const nodes: DrawNode[] = [], edges: DrawEdge[] = [];
  const key = (id: string) => {
    let k = keyOf.get(id);
    if (!k) {
      const kind = KIND[kinds[id]] ?? "party";
      k = `g:${id}`;
      keyOf.set(id, k);
      nodes.push({ key: k, kind, label: names[id] ?? id, ref: kind === "firm" && /^NV-T-/.test(id) ? id : null, seed: false,
        family: null, hub: false, count: null, group: [], fired: false, step: 0 });
    }
    return k;
  };
  const all = [...d.edges];
  const steps = r.steps.map((s) => {
    const dots = stepDots(s).map(key);
    const on = new Set(dots), recs = new Set(s.records);
    let lines = all.filter((e) => on.has(e.from) && on.has(e.to) && e.records.some((x) => recs.has(x))).map((e) => e.key);
    if (!lines.length) {
      const [cap, family] = LINE[s.kind] ?? (s.kind === "account" ? ["Holds this bank account", "bank"] : s.kind === "address" ? ["At this address", "register"] : LINE.other);
      const pairs: [string, string][] = dots.length === 3 ? [[dots[0], dots[1]], [dots[2], dots[1]]] : [[dots[0], dots[dots.length - 1]]];
      lines = pairs.map(([a, b], i) => {
        const e: DrawEdge = { key: `route:${s.kind}:${a}|${b}:${i}`, from: a, to: b, label: cap, phrase: cap,
          status: s.possible ? "possible" : "record", family, n: Math.max(1, s.sources[0]?.ids.length ?? 1), total: null,
          records: s.records, question: null, step: 0, directed: s.kind !== "possible" && s.kind !== "account" && s.kind !== "address" ? true : false };
        if (!all.some((x) => x.key === e.key)) { all.push(e); edges.push(e); }
        return e.key;
      });
    }
    return { dots, lines };
  });
  return { nodes, edges, steps };
}
