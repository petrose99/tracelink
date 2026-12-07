/**
 * How is this linked to the case? Routes between two records (step 4zy), a port of tracelink/routes.py for the
 * browser's worker: the same Cypher (from checks.json) on the in-memory case copy, folded the same way into routes an
 * officer can read. tests/test_routes.py holds the two to the same answer.
 */
import type { Exec } from "./explorer";

export interface RouteConf {
  query: string; hubs: string; names: string; hubAt: number; maxRoutes: number; maxTies: number;
  whoWrote: Record<string, string>; filedByFirm: string[];
  ask: Record<string, string>; maySay: Record<string, [string, string][]>;
  checkNames: Record<string, string>;
  hits: { check: string; members: string[]; refs: string[]; why: string }[];
}
type N = { id: string; kinds: string[]; name: string | null; amount: number | null; date: string | null;
           period: string | null; tax: string | null; note: string | null; shared: string | null };
type L = { type: string; from: string; to: string; row: string | null; status: string | null; since: string | null;
           share: number | null; levels: string[] | null; pay?: string; acct?: string };
type Seg = [N, N[], L[], N];
type Src = { label: string; who: string; ids: string[]; prefix: string };
export type Step = Record<string, unknown> & { kind: string; possible: boolean; stops: string[]; text: string;
  sources: Src[]; records: string[]; nodes: string[]; n: number };
export type Route = Record<string, unknown> & { steps: Step[]; stops: string[]; links: number; possible: boolean };

const MAX_LINKS = 4;
const PARTIES = ["Taxpayer", "Person", "ForeignParty", "ClearingAgent"];
const KINDS = [...PARTIES, "BankAccount", "Address", "Payment", "Declaration", "Invoice", "Return"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const POSSIBLE = "No record shows it: a question to ask, not a finding.";

function rows(exec: Exec, q: string, p: Record<string, unknown>): Record<string, unknown>[] {
  const r = exec(q, p);
  if (r.error) throw new Error(`routes: ${r.error.split("\n")[0]}`);
  return r.rows;
}
const sortedSet = (xs: Iterable<string>) => [...new Set(xs)].sort();
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);

export function day(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = String(iso).slice(0, 10).split("-");
  return `${Number(d)} ${MONTHS[Number(m) - 1]} ${y}`;
}
export function money(x: number): string {
  const [i, f] = x.toFixed(2).split(".");
  const neg = i.startsWith("-");
  const digits = neg ? i.slice(1) : i;
  return `${neg ? "-" : ""}${digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${f} XTS`;
}
function period(p: string): string {
  const m = Number(p.slice(4, 6));
  return p.length === 6 && /^\d+$/.test(p) && m >= 1 && m <= 12 ? `${MONTHS[m - 1]} ${p.slice(0, 4)}` : p;
}
const ownerS = (n: string) => n + (n.endsWith("s") ? "'" : "'s");
const round2 = (x: number) => Number(x.toFixed(2));
const kind = (n: N) => KINDS.find((k) => n.kinds.includes(k)) ?? n.kinds[0] ?? "Record";
const name = (n: { name?: string | null; id: string }) => n.name || n.id;
export const times = (n: number) => (n === 1 ? "once" : n === 2 ? "twice" : `${n} times`);
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

export function span(dates: (string | null | undefined)[]): string {
  const ds = dates.filter((d): d is string => !!d).sort();
  if (!ds.length) return "";
  if (ds[0].slice(0, 4) === ds[ds.length - 1].slice(0, 4) && ds.length > 1) return `in ${ds[0].slice(0, 4)}`;
  return ds[0] === ds[ds.length - 1] ? `on ${day(ds[0])}` : `${day(ds[0])} to ${day(ds[ds.length - 1])}`;
}

function segments(nodes: N[], links: L[]): Seg[] {
  const out: Seg[] = [];
  let start = nodes[0], mid: N[] = [], ls: L[] = [];
  links.forEach((ln, i) => {
    const nxt = nodes[i + 1];
    ls.push(ln);
    if (i + 1 === links.length || PARTIES.includes(kind(nxt))) { out.push([start, mid, ls, nxt]); start = nxt; mid = []; ls = []; }
    else mid.push(nxt);
  });
  return out;
}

function shape(_a: N, mid: N[], ls: L[]): [string, string[]] {
  const types = ls.map((x) => x.type), mids = mid.map(kind);
  const eq = (xs: string[], ys: string[]) => xs.length === ys.length && xs.every((x, i) => x === ys[i]);
  const setIs = (ys: string[]) => { const s = new Set(types); return s.size === ys.length && ys.every((y) => s.has(y)); };
  if (types.includes("MAY_BE_SAME")) return ["possible", mid.map((m) => m.id)];
  if (eq(types, ["DIRECTS"]) || eq(types, ["OWNS"])) return [types[0].toLowerCase(), []];
  if (eq(mids, ["BankAccount"]) && eq(types, ["HOLDS", "HOLDS"])) return ["account", [mid[0].id]];
  if (eq(mids, ["Address"]) && types.every((t) => t === "LOCATED_AT" || t === "LIVES_AT")) return ["address", [mid[0].id]];
  if (mids.includes("Payment")) return ["payments", []];
  if (eq(mids, ["Declaration"]) && setIs(["IMPORTED_BY", "SUPPLIED_BY"])) return ["imports", []];
  if (eq(mids, ["Declaration"]) && setIs(["IMPORTED_BY", "DECLARED_BY"])) return ["agent", []];
  if (eq(mids, ["Invoice"])) return ["invoices", []];
  if (eq(mids, ["Return"]) && types.includes("DISCLOSES_RELATED")) return ["discloses", []];
  if (eq(mids, ["Return"]) && types.includes("REPORTS_PAYEE")) return ["payee", []];
  return ["other", [...types, ...mid.map((m) => m.id)]];
}

function gather(group: Seg[]): [Map<string, N>, L[]] {
  const nodes = new Map<string, N>(), links: L[] = [], seen = new Set<string>();
  for (const [, mid, ls] of group) {
    for (const m of mid) if (!nodes.has(m.id)) nodes.set(m.id, m);
    for (const x of ls) {
      const k = JSON.stringify([x.type, x.from, x.row ?? null]);
      if (!seen.has(k)) { seen.add(k); links.push(x); }
    }
  }
  return [nodes, links];
}

function step(c: RouteConf, kind_: string, group: Seg[], prevSubject: string | null): [Step, string | null] {
  const [a, , ls0, b] = group[0];
  const [mids, links] = gather(group);
  const source = (prefix: string, label: string, ids: string[]): Src => ({ label, who: c.whoWrote[prefix] ?? "", ids, prefix });
  const s: Record<string, unknown> = { kind: kind_, possible: kind_ === "possible", stops: [a.id, b.id] };
  let subject: string | null = null;
  const rowsOf = links.map((x) => x.row).filter((r): r is string => !!r);
  const midList = [...mids.values()];
  if (kind_ === "directs" || kind_ === "owns") {
    const x = ls0[0];
    const [owner, firm] = x.from === a.id ? [a, b] : [b, a];
    subject = owner.id;
    const also = prevSubject === owner.id ? " also" : "";
    const since = x.since ? ` since ${day(x.since)}` : "";
    if (kind_ === "directs") s.text = `${name(owner)} has${also} been a director of ${name(firm)}${since}.`;
    else {
      const share = x.share !== null && x.share !== undefined ? ` (${x.share}%)` : "";
      s.text = `${name(owner)}${also ? " also" : ""} owns part of ${name(firm)}${share}${since}.`;
    }
    s.sources = [source("company-register", "Company register entry", rowsOf)];
  } else if (kind_ === "account") {
    s.text = `${name(a)} and ${name(b)} both hold bank account ${midList[0].id}.`;
    s.sources = [source("bank-registry", "Bank account register · 2 entries", rowsOf)];
  } else if (kind_ === "address") {
    const addr = midList[0];
    s.text = `${name(a)} and ${name(b)} are both registered at ${name(addr)}.`;
    let pre = sortedSet(rowsOf.map((r) => r.split(":")[0]));
    if (!pre.length) pre = ["taxpayer-register"];
    const label = pre.length === 1 && pre[0] === "taxpayer-register" ? "Taxpayer register" : "Company register";
    s.sources = [source(pre[0], `${label} · ${plural(rowsOf.length, "entry", "entries")}`, rowsOf)];
  } else if (kind_ === "payments") {
    const holders = new Map<string | null, string>();
    for (const x of links) if (x.type === "HOLDS") holders.set(x.to ? x.to : null, x.from);
    const pays: Record<string, unknown>[] = [];
    for (const [pid, p] of mids) {
      if (kind(p) !== "Payment") continue;
      let frm: string | null = null, to: string | null = null;
      for (const x of links) {
        if (x.pay === pid && x.type === "PAID_FROM") frm = holders.get(x.acct ?? null) ?? null;
        if (x.pay === pid && x.type === "PAID_TO") to = holders.get(x.acct ?? null) ?? null;
      }
      pays.push({ id: pid, date: p.date, amount: p.amount || 0, from: frm, to, note: p.note });
    }
    pays.sort((x, y) => cmp(String(x.date ?? ""), String(y.date ?? "")) || cmp(String(x.id), String(y.id)));
    const names: Record<string, string> = { [a.id]: name(a), [b.id]: name(b) };
    const nm = (k: unknown) => (names[String(k)] ?? k) as string;
    for (const p of pays) { p.fromName = nm(p.from); p.toName = nm(p.to); }
    const total = round2(sum(pays.map((p) => p.amount as number)));
    const dirKeys = new Map<string, [unknown, unknown]>();
    for (const p of pays) dirKeys.set(JSON.stringify([p.from, p.to]), [p.from, p.to]);
    const when = span(pays.map((p) => p.date as string | null));
    if (dirKeys.size > 1) s.text = `${name(a)} and ${name(b)} paid each other ${times(pays.length)} ${when}: ${money(total)}.`;
    else { const [f, t] = [...dirKeys.values()][0]; s.text = `${nm(f)} paid ${nm(t)} ${times(pays.length)} ${when}: ${money(total)}.`; }
    const notes = new Set(pays.map((p) => p.note ?? null));
    if (notes.size === 1 && !notes.has(null)) {
      const note = [...notes][0];
      s.text += pays.length > 1 ? ` Each payment says "${note}".` : ` The payment says "${note}".`;
    }
    s.payments = pays;
    s.totals = [...dirKeys.values()].sort((x, y) => cmp(String(x[0]), String(y[0])) || cmp(String(x[1]), String(y[1])))
      .map(([f, t]) => ({ from: f, fromName: nm(f), to: t, toName: nm(t),
                          amount: round2(sum(pays.filter((p) => p.from === f && p.to === t).map((p) => p.amount as number))) }));
    const held = sortedSet(links.filter((x) => x.type === "HOLDS" && x.row).map((x) => x.row as string));
    s.sources = [source("bank-feed", `Bank payments · ${plural(pays.length, "record", "records")}`, pays.map((p) => p.id as string)),
                 source("bank-registry", `Bank account register · ${plural(held.length, "entry", "entries")}`, held)];
  } else if (kind_ === "imports" || kind_ === "agent") {
    const decs = midList.filter((m) => kind(m) === "Declaration").sort((x, y) => cmp(x.date ?? "", y.date ?? "") || cmp(x.id, y.id));
    const [firm, other] = kind(a) === "Taxpayer" ? [a, b] : [b, a];
    const when = span(decs.map((d) => d.date));
    const n = plural(decs.length, "customs entry", "customs entries");
    s.text = kind_ === "imports" ? `${name(firm)} imported goods from ${name(other)}: ${n} ${when}.`
                                 : `${name(other)} lodged ${n} for ${name(firm)} ${when}.`;
    s.sources = [source("customs", `Customs entries · ${plural(decs.length, "record", "records")}`, decs.map((d) => d.id))];
  } else if (kind_ === "invoices") {
    const inv = [...midList].sort((x, y) => cmp(x.date ?? "", y.date ?? "") || cmp(x.id, y.id));
    const [firm, other] = kind(a) === "Taxpayer" ? [a, b] : [b, a];
    const total = round2(sum(inv.map((m) => m.amount || 0)));
    s.text = `${name(other)} invoiced ${name(firm)} ${times(inv.length)}: ${money(total)}.`;
    s.sources = [source("e-invoice", `Invoices · ${plural(inv.length, "record", "records")}`, inv.map((m) => m.id))];
  } else if (kind_ === "discloses" || kind_ === "payee") {
    const rets = [...midList].sort((x, y) => cmp(x.period ?? "", y.period ?? "") || cmp(x.id, y.id));
    const filerId = links.find((x) => x.type === "FILED")?.from ?? a.id;
    const [filer, other] = filerId === a.id ? [a, b] : [b, a];
    const periods = sortedSet(rets.filter((m) => m.period).map((m) => String(m.period))).map(period).join(", ");
    const of = periods ? ` for ${periods}` : "";
    s.text = kind_ === "discloses" ? `${ownerS(name(filer))} tax return${of} names ${name(other)} as a related party.`
                                   : `${ownerS(name(filer))} withholding tax return${of} lists ${name(other)} as a payee.`;
    s.sources = [source("tax-returns", `Tax returns · ${plural(rets.length, "record", "records")}`, rets.map((m) => m.id))];
  } else if (kind_ === "possible") {
    const x = links.find((y) => y.type === "MAY_BE_SAME") as L;
    const why = (x.levels ?? []).join("; ") || "record linkage";
    if (midList.length) {
      const acct = midList[0];
      s.text = `Bank account ${acct.id} may belong to ${name(kind(b) !== "Taxpayer" ? b : a)} (${why}). ${POSSIBLE}`;
    } else s.text = `${name(a)} and ${name(b)} may be the same party (${why}). ${POSSIBLE}`;
    s.sources = [source("record-linkage", "Record linkage · no record", [])];
  } else {
    s.text = `${name(a)} and ${name(b)} are linked through ${plural(midList.length, "record", "records")}.`;
    const pre = sortedSet(rowsOf.map((r) => r.split(":")[0]));
    s.sources = pre.map((p) => source(p, "Records", sortedSet(rowsOf.filter((r) => r.startsWith(p + ":")))));
  }
  s.records = sortedSet([...mids.keys(), ...rowsOf]);
  s.nodes = [a.id, ...sortedSet(mids.keys()), b.id];
  s.links = links.map((x) => ({ type: x.type, from: x.from, to: x.to }));
  return [s as Step, subject];
}

function chains(rs: Record<string, unknown>[]): [N[], L[]][] {
  const out: [N[], L[]][] = [];
  for (const r of rs) {
    const nodes = r.nodes as N[], links = r.links as L[];
    const ids = nodes.map((n) => n.id);
    if (new Set(ids).size !== ids.length) continue;
    const ls = links.map((x, i) => {
      const a = ids[i], b = ids[i + 1];
      const y: L = { ...x, to: x.from === a ? b : a };
      if (y.type === "PAID_FROM" || y.type === "PAID_TO") {
        const pay = kind(nodes[i]) === "Payment" ? a : b;
        y.pay = pay; y.acct = pay === a ? b : a;
      }
      return y;
    });
    out.push([nodes, ls]);
  }
  return out;
}

function fold(c: RouteConf, rs: Record<string, unknown>[], kase: string): (Route & { first: number })[] {
  const routes = new Map<string, { segs: Seg[][]; kinds: string[]; links: number; first: number }>();
  const order: string[] = [];
  for (let [nodes, links] of chains(rs)) {
    if (nodes[0].id !== kase) { nodes = [...nodes].reverse(); links = [...links].reverse(); }
    const segs = segments(nodes, links);
    const key: unknown[] = [], kinds: string[] = [];
    for (const [a, mid, ls, b] of segs) { const [k, extra] = shape(a, mid, ls); key.push([a.id, k, extra, b.id]); kinds.push(k); }
    const ks = JSON.stringify(key);
    if (!routes.has(ks)) { routes.set(ks, { segs: segs.map(() => []), kinds, links: links.length, first: order.length }); order.push(ks); }
    segs.forEach((sg, i) => routes.get(ks)!.segs[i].push(sg));
  }
  const out: (Route & { first: number })[] = [];
  for (const ks of order) {
    const r = routes.get(ks)!;
    const steps: Step[] = [];
    let prev: string | null = null;
    r.kinds.forEach((k, i) => { const [s, sub] = step(c, k, r.segs[i], prev); prev = sub; steps.push(s); });
    steps.forEach((s, i) => { s.n = i + 1; });
    const stops = [...steps.map((s) => s.stops[0]), steps[steps.length - 1].stops[1]];
    out.push({ steps, stops, links: r.links, first: r.first, possible: steps.some((s) => s.possible) });
  }
  out.sort((x, y) => Number(x.possible) - Number(y.possible) || x.links - y.links || x.first - y.first);
  return out;
}

function routeName(r: Route, names: Record<string, string>): string {
  const mid = r.stops.slice(1, -1);
  if (mid.length) return "Through " + mid.map((m) => names[m] ?? m).join(" and ");
  const s = r.steps[0];
  if (s.kind === "account") return `Through account ${s.nodes[1]}`;
  if (s.kind === "address") return `Through ${names[s.nodes[1]] ?? s.nodes[1]}`;
  return ({ payments: "Through bank payments", imports: "Through customs entries", agent: "Through customs entries",
            invoices: "Through invoices", discloses: "Through a tax return", payee: "Through a tax return",
            directs: "Directly: the company register", owns: "Directly: the company register",
            possible: "Through a possible match" } as Record<string, string>)[s.kind] ?? "Through other records";
}

type Hub = { id: string; kinds: string[]; name: string | null; shared: string | null; firms: number };
function hubWhy(h: Hub): string {
  if (h.kinds.includes("ClearingAgent")) return `${name(h)}, a clearing agent that lodges customs entries for many firms. Sharing a clearing agent says little on its own`;
  if (h.shared) return `${name(h)}, a known shared address (${String(h.shared).split("_").join(" ")}). Sharing it says little on its own`;
  const what = h.kinds.includes("BankAccount") ? "bank account" : "address";
  return `${name(h)}, a ${what} shared by ${h.firms} firms. Sharing it says little on its own`;
}
const isHub = (c: RouteConf, h: Hub) => h.kinds.includes("ClearingAgent") || !!h.shared || (h.firms || 0) >= c.hubAt;
const fmt = (t: string, who: string) => t.split("{others}").join(who);

function closing(c: RouteConf, r: Route, kase: string, names: Record<string, string>, others: Route[]) {
  const used = new Set(r.steps.flatMap((s) => s.records));
  const found: Record<string, unknown>[] = [];
  for (const h of c.hits) {
    if (!h.members.includes(kase) || !h.refs.some((x) => used.has(x))) continue;
    const who = h.members.filter((m) => m !== kase).map((m) => `${names[m] ?? m} (${m})`).join(" and ") || "the other firm";
    found.push({ check: h.check, name: c.checkNames[h.check] ?? h.check, why: h.why,
                 ask: c.ask[h.check] ? fmt(c.ask[h.check], who) : null,
                 lawful: (c.maySay[h.check] ?? []).map(([t, s]) => `${fmt(t, who)} ${s[0].toUpperCase()}${fmt(s.slice(1), who)}.`) });
  }
  const lines: string[] = [];
  if (!found.length) lines.push(`No check fired on this route. It shows how ${names[r.stops[r.stops.length - 1]]} is linked to ${names[kase]}; nothing more is claimed.`);
  const pre = new Set(r.steps.flatMap((s) => s.sources.map((x) => x.prefix)));
  if (pre.size && [...pre].every((p) => c.filedByFirm.includes(p))) {
    const backed = others.filter((o) => o !== r && o.outside).map((o) => o.name as string);
    lines.push("Every step rests on what the firms filed themselves. "
      + (backed.length ? `${backed[0]} backs it from outside.` : "A bank or customs record would back it from outside."));
  }
  for (const s of r.steps) if (s.possible) lines.push(`Step ${s.n} is a possible link that no record shows. It is a question to ask, not a finding.`);
  return { findings: found, lines };
}

/** The answer GET /api/case/<ref>/routes gives, from Relate on the case copy `exec`. */
export function routes(exec: Exec, c: RouteConf, a: string, b: string, kase: string): Record<string, unknown> {
  const rs = rows(exec, c.query, { a, b });
  const ends = new Map(rows(exec, c.hubs, { ids: [a, b] }).map((h) => [h.id as string, h as unknown as Hub]));
  const out: Record<string, unknown> = { from: a, to: b, case: kase, cypher: c.query, maxLinks: MAX_LINKS, routes: [], hubs: [] };
  const namesOf = (ids: string[]) => Object.fromEntries(rows(exec, c.names, { ids }).map((x) => [x.id as string, (x.name as string) || (x.id as string)]));
  for (const e of [a, b]) {
    const h = ends.get(e);
    if (h && isHub(c, h)) { Object.assign(out, { state: "hub", hub: { id: e, name: name(h), why: hubWhy(h) }, names: namesOf([a, b]) }); return out; }
  }
  if (a === b || !ends.get(a) || !ends.get(b)) { Object.assign(out, { state: "none", names: namesOf([a, b]) }); return out; }
  const all = fold(c, rs, kase);
  const inner = sortedSet([...all.flatMap((r) => r.steps.flatMap((s) => s.nodes.slice(1, -1))), ...all.flatMap((r) => r.stops.slice(1, -1))]);
  const hubs = new Map<string, Hub>();
  if (inner.length) for (const h of rows(exec, c.hubs, { ids: inner }) as unknown as Hub[]) if (isHub(c, h)) hubs.set(h.id, h);
  const shown: (Route & { first: number })[] = [], ties: (Route & { first: number })[] = [];
  const counted = new Map<string, number>();
  for (const r of all) {
    const via = [...r.steps.flatMap((s) => s.nodes.slice(1, -1)), ...r.stops.slice(1, -1)].filter((n) => hubs.has(n));
    if (via.length) counted.set(via[0], (counted.get(via[0]) ?? 0) + 1);
    else if (shown.length < c.maxRoutes) shown.push(r);
    else if (ties.length < c.maxTies && !r.possible && r.links === shown[0].links) ties.push(r);
  }
  out.checks = [...new Set(c.hits.filter((h) => h.members.includes(kase)).map((h) => h.check))].sort();
  const both = [...shown, ...ties];
  const members = c.hits.filter((h) => h.members.includes(kase)).flatMap((h) => h.members);   // named in "Why it matters"
  const found = rows(exec, c.names, { ids: sortedSet([...both.flatMap((r) => r.steps.flatMap((s) => s.nodes)), a, b, kase, ...members]) });
  const names = Object.fromEntries(found.map((x) => [x.id as string, (x.name as string) || (x.id as string)]));
  out.kinds = Object.fromEntries(found.map((x) => [x.id as string, kind({ kinds: (x.kinds as string[]) ?? [] } as N)]));
  for (const r of both) {
    r.name = routeName(r, names) + (r.possible ? " (possible link)" : "");
    r.outside = r.steps.some((s) => s.sources.some((x) => !c.filedByFirm.includes(x.prefix) && x.prefix !== "record-linkage"));
  }
  for (const r of both) {
    r.closing = closing(c, r, kase, names, both);
    r.nodes = sortedSet(r.steps.flatMap((s) => s.nodes));
    r.records = sortedSet(r.steps.flatMap((s) => s.records));
    delete (r as Partial<typeof r>).first;
  }
  out.routes = shown;
  out.ties = ties;
  out.hubs = [...counted].map(([h, n]) => ({ id: h, name: name(hubs.get(h)!), why: hubWhy(hubs.get(h)!), routes: n }));
  out.state = shown.length ? "found" : counted.size ? "hubs" : "none";
  out.names = names;
  return out;
}
