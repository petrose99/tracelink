/* Who else does this party deal with (4u), drawn: a party's firms as dots and lines in a drawing, and the names of the
 * separate groups a query draws. Pure functions; the panel is pages/Dealings.tsx. */
import type { Dealings, DrawEdge, DrawKind, DrawNode, Drawing } from "./data";
import { graphId } from "./graphSource";
import { nodeName } from "./relLayout";

/** A tie's short line label and which way it runs (party → firm, or firm → party), as the case drawing draws them. */
const LINE: Record<string, [string, "out" | "in"]> = {
  DIRECTS: ["Director", "out"], OWNS: ["Owner", "out"], LOCATED_AT: ["At this address", "in"],
  HOLDS: ["Holds this bank account", "in"], DECLARED_BY: ["Cleared by (clearing agent)", "in"],
  SUPPLIED_BY: ["Supplied by", "out"], DISCLOSES_RELATED: ["Named as related party", "in"],
  REPORTS_PAYEE: ["Reported as paid abroad", "in"], PAID_FROM: ["Pays", "out"], PAID_TO: ["Pays", "in"],
};
const FAMILY: Record<string, string> = {
  DIRECTS: "register", OWNS: "register", LOCATED_AT: "register", HOLDS: "bank", PAID_FROM: "bank", PAID_TO: "bank",
  DECLARED_BY: "customs", SUPPLIED_BY: "customs", DISCLOSES_RELATED: "returns", REPORTS_PAYEE: "returns",
};

/** New dots and lines for `partyKey`'s firms, against what `d` already holds (a firm already drawn keeps its dot; a
 * line already drawn between the same two dots with the same label is not drawn twice). At most `most` firms. */
export function dealingsPart(d: Drawing, partyKey: string, a: Dealings, most = 200, step = 0): { nodes: DrawNode[]; edges: DrawEdge[]; keys: string[] } {
  const byId = new Map(d.nodes.map((m) => [graphId(m.key), m.key]));
  const seen = new Set(d.edges.map((e) => `${e.from}|${e.to}|${e.label}`));
  const nodes: DrawNode[] = [], edges: DrawEdge[] = [], keys: string[] = [];
  for (const f of a.firms.slice(0, most)) {
    let k = byId.get(f.id);
    if (!k) {
      k = `g:${f.id}`;
      byId.set(f.id, k);
      nodes.push({ key: k, kind: "firm" as DrawKind, label: f.name, ref: f.id, seed: false, family: FAMILY[f.ways[0]?.how.split(":")[0]] ?? null,
        hub: false, count: null, group: [], fired: false, step, expandable: true });
    }
    keys.push(k);
    for (const w of f.ways) {
      const how = w.how.split(":")[0];
      const [label, dir] = LINE[how] ?? [w.caption, "out"];
      const [from, to] = dir === "out" ? [partyKey, k] : [k, partyKey];
      const id = `${from}|${to}|${label}`;
      if (seen.has(id)) continue;
      seen.add(id);
      edges.push({ key: `deal:${graphId(partyKey)}:${f.id}:${w.how}`, from, to, label, phrase: w.caption, status: "record",
        family: FAMILY[how] ?? "register", n: w.count, total: w.count, records: w.records, question: null, step });
    }
  }
  return { nodes, edges, keys };
}

function andList(xs: string[]): string {
  return xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}

export interface DrawnGroup { nodes: string[]; edges: string[]; name: string }

/** The separate groups in a drawing (dots joined by lines), largest first, each named by its busiest dot and the firms
 * around it: "Rosa Lima: director of Elm Minerals and Zephyr Pharma". */
export function drawnGroups(nodes: DrawNode[], edges: DrawEdge[]): DrawnGroup[] {
  const by = new Map(nodes.map((n) => [n.key, n]));
  const adj = new Map<string, DrawEdge[]>(nodes.map((n) => [n.key, []]));
  for (const e of edges) if (adj.has(e.from) && adj.has(e.to)) { adj.get(e.from)!.push(e); adj.get(e.to)!.push(e); }
  const seen = new Set<string>();
  const out: DrawnGroup[] = [];
  for (const n of nodes) {
    if (seen.has(n.key)) continue;
    const keys: string[] = [], es = new Set<string>();
    const todo = [n.key];
    seen.add(n.key);
    while (todo.length) {
      const k = todo.pop()!;
      keys.push(k);
      for (const e of adj.get(k)!) {
        es.add(e.key);
        const o = e.from === k ? e.to : e.from;
        if (!seen.has(o)) { seen.add(o); todo.push(o); }
      }
    }
    out.push({ nodes: keys, edges: [...es], name: groupName(keys, adj, by) });
  }
  return out.sort((a, b) => b.nodes.length - a.nodes.length || a.name.localeCompare(b.name));
}

function groupName(keys: string[], adj: Map<string, DrawEdge[]>, by: Map<string, DrawNode>): string {
  const deg = (k: string) => new Set(adj.get(k)!.map((e) => (e.from === k ? e.to : e.from))).size;
  // The busiest dot; on a tie a shared party (person, address, account, party abroad) before a firm.
  const centre = [...keys].sort((a, b) => deg(b) - deg(a) || Number(by.get(a)!.kind === "firm") - Number(by.get(b)!.kind === "firm") || a.localeCompare(b))[0];
  const c = by.get(centre)!;
  const name = (n: DrawNode) => (n.kind === "account" && !n.label ? `account ${graphId(n.key)}` : nodeName(n));
  if (keys.length === 1) return `${name(c)} on its own`;
  const near = [...new Set(adj.get(centre)!.map((e) => (e.from === centre ? e.to : e.from)))].map((k) => by.get(k)!);
  const firms = near.filter((n) => n.kind === "firm");
  const rest = (firms.length ? firms : near).map(name).sort();
  const shown = rest.length > 3 ? [...rest.slice(0, 3), `${rest.length - 3} more`] : rest;
  const labels = adj.get(centre)!.map((e) => e.label);
  const verb = c.kind === "person" ? (labels.every((l) => l === "Owner") ? "owner of" : "director of")
    : c.kind === "address" ? "registered address of"
    : c.kind === "account" ? "bank account linked to"
    : c.kind === "foreign" ? "party abroad dealing with"
    : c.kind === "agent" ? "clearing agent for"
    : "linked to";
  return `${name(c)}: ${verb} ${andList(shown)}`;
}
