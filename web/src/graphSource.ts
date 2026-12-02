import type { KindKey } from "./graphStyle";
import { loadExpand, type DrawEdge, type ExpandFilter, type DrawKind, type DrawNode, type Drawing, type GNode, type GRel } from "./data";

/* Where "expand" (double-click, Ctrl/Cmd+E, the inspector's button; research 85 P11/P14) gets a node's neighbours.
 * 1. The case's own answer first: `/api/case/<ref>/drawing` already holds every "Show more" step, so a dot whose
 *    neighbours are in it opens with no call.
 * 2. Otherwise the read-only graph API: `GET /api/graph/expand/<id>` (branch graph-api-neo4j; contract
 *    docs/wayfinder-reports/147/graph-api-neo4j.md). Its nodes and lines are turned into the drawing's own shape and
 *    merged by id, so a node already on screen is never drawn twice.
 * 3. If that call fails (an older server, real `X-` ids, network), the drawing says so and stays as it was. */

export interface Expansion {
  /** Keys from the answer to show (route 1). */
  keys: string[];
  /** New nodes and lines from the API (route 2). */
  nodes: DrawNode[];
  edges: DrawEdge[];
  /** "Showing x of y" from the API, or the local count. */
  shown: number; total: number; capped: boolean;
  source: "answer" | "api" | "none";
  /** Why nothing was added, in words. */
  why?: string;
}

/** The graph id behind a drawing key: "firm:NV-T-041" → "NV-T-041". */
export const graphId = (key: string) => key.slice(key.indexOf(":") + 1);

export function localNeighbours(d: Drawing, key: string, onScreen: ReadonlySet<string>): string[] {
  const n = d.nodes.find((x) => x.key === key);
  if (!n || n.hub) return [];
  const linked = d.edges.flatMap((e) => (e.from === key ? [e.to] : e.to === key ? [e.from] : []));
  return [...new Set(linked)].filter((k) => !onScreen.has(k));
}

const KIND: [RegExp, DrawKind][] = [
  [/taxpayer|firm|company|entity/i, "firm"], [/account/i, "account"], [/address|location/i, "address"],
  [/person|director|owner/i, "person"], [/agent/i, "agent"], [/foreign/i, "foreign"],
];
/** The drawing's kind for a graph label ("Taxpayer" → firm). Also colours the schema legend. */
export const kindOfLabel = (label: string): DrawKind => KIND.find(([re]) => re.test(label))?.[1] ?? "party";
const kindOf = (g: GNode): DrawKind => kindOfLabel(g.kind);
const known = (label: string) => KIND.some(([re]) => re.test(label));
/** The style key for a graph label: the drawing's kind when it has one, else the label itself ("l:VatReturn"). */
export const kindKeyOfLabel = (label: string): KindKey => (known(label) ? kindOfLabel(label) : `l:${label}`);

/** A graph node in the drawing's own shape (a search pick or an expand's far end). */
export function toDrawNode(g: GNode, family: string | null = null): DrawNode {
  const kind = kindOf(g);
  return {
    key: `g:${g.id}`, kind, label: g.caption, ref: kind === "firm" && /^NV-T-/.test(g.id) ? g.id : null, seed: false,
    family, hub: g.hub, count: g.degree ?? null, group: [], fired: false, step: 0,
    ...(known(g.kind) ? {} : { glabel: g.kind }),
    expandable: g.opens ?? (g.expandable || g.hub),
  };
}

/** A graph relationship in the drawing's own shape; `keyOf` maps a graph id to its drawing key. */
export function toDrawEdge(r: GRel, keyOf: (id: string) => string): DrawEdge {
  return {
    key: `g:${r.id}`, from: keyOf(r.start), to: keyOf(r.end), label: r.caption, phrase: r.caption,
    status: r.status === "possible" ? "possible" : "record", family: r.family,
    n: typeof r.properties?.n === "number" ? (r.properties.n as number) : 1, total: null, records: [], question: null, step: 0,
    dateKind: r.dateKind, date: r.date, dates: r.dates, validFrom: r.validFrom, validTo: r.validTo, period: r.period,
    byMonth: r.byMonth ?? null,
  };
}

/** A Cypher answer in the drawing's shape. Against `d` (Add to it): a node already drawn keeps its key and is not sent
 * again, a line already drawn (same ends and caption) is left out. Without `d` (Replace the drawing): everything. */
export function fromCypher(nodes: GNode[], rels: GRel[], d?: Drawing): { nodes: DrawNode[]; edges: DrawEdge[]; keys: string[] } {
  const byId = new Map((d?.nodes ?? []).map((m) => [graphId(m.key), m.key]));
  const keyOf = (id: string) => byId.get(id) ?? `g:${id}`;
  const fam = (id: string) => rels.find((r) => r.start === id || r.end === id)?.family ?? null;
  const fresh = nodes.filter((g) => !byId.has(g.id)).map((g) => toDrawNode(g, fam(g.id)));
  const seen = new Set((d?.edges ?? []).map((e) => `${e.from}|${e.to}|${e.label}`));
  const edges: DrawEdge[] = [];
  for (const r of rels) {
    const e = toDrawEdge(r, keyOf);
    const k = `${e.from}|${e.to}|${e.label}`;
    if (!seen.has(k)) { seen.add(k); edges.push(e); }
  }
  return { nodes: fresh, edges, keys: nodes.map((g) => keyOf(g.id)) };
}

/** The drawing key a graph id already has (the case's answer keeps its own keys), or null. */
export const keyOfId = (d: Drawing, id: string): string | null => d.nodes.find((m) => graphId(m.key) === id)?.key ?? null;

/** Whether the graph API opens a dot (counts, expand, the "Expand by" menu). One rule, the API's: it sends `expandable`. */
export const opens = (n: DrawNode) => n.expandable !== false;
/** Why a dot the API does not open stays as it is (said in the status line, so screen readers hear it too). */
export const CLOSED = "cannot be opened further: only a taxpayer's dot opens to more links";

/** Expand a dot. With a filter (the inspector's "Expand by" menu: one type and direction, or one family) it always asks
 * the graph API; without one the case's own answer is tried first. */
export async function expandNode(d: Drawing, key: string, onScreen: ReadonlySet<string>, filter?: ExpandFilter): Promise<Expansion> {
  const n = d.nodes.find((x) => x.key === key);
  if (n?.hub) return { keys: [], nodes: [], edges: [], shown: 0, total: n.count ?? 0, capped: false, source: "none", why: "a hub: it is counted, not opened" };
  const local = filter ? [] : localNeighbours(d, key, onScreen);
  if (local.length) return { keys: local, nodes: [], edges: [], shown: local.length, total: local.length, capped: false, source: "answer" };
  if (n && !opens(n)) return { keys: [], nodes: [], edges: [], shown: 0, total: 0, capped: false, source: "none", why: `it ${CLOSED}` };
  const a = await loadExpand(graphId(key), filter);
  if (a.state !== "ok") return { keys: [], nodes: [], edges: [], shown: 0, total: 0, capped: false, source: "none", why: a.state === "absent" ? "the graph cannot open it" : "the graph did not answer" };
  const x = a.data;
  if (x.state === "hub") return { keys: [], nodes: [], edges: [], shown: 0, total: x.total, capped: x.capped, source: "none", why: x.refused ?? "a hub: it is counted, not opened" };
  // Map graph ids to the drawing's keys: a node already in the answer keeps its key.
  const byId = new Map(d.nodes.map((m) => [graphId(m.key), m.key]));
  const keyOf = (id: string) => byId.get(id) ?? `g:${id}`;
  const nodes: DrawNode[] = x.nodes.filter((g) => !byId.has(g.id))
    .map((g) => toDrawNode(g, x.relationships.find((r) => r.start === g.id || r.end === g.id)?.family ?? null));
  const seen = new Set(d.edges.map((e) => `${e.from}|${e.to}|${e.label}`));
  const edges: DrawEdge[] = x.relationships.map((r) => toDrawEdge(r, keyOf)).filter((e) => !seen.has(`${e.from}|${e.to}|${e.label}`));
  const keys = [...new Set(edges.flatMap((e) => [e.from, e.to]))].filter((k) => !onScreen.has(k) && byId.has(graphId(k)));
  return { keys, nodes, edges, shown: x.shown, total: x.total, capped: x.capped, source: "api", why: nodes.length || edges.length ? undefined : "nothing more is linked to it" };
}
