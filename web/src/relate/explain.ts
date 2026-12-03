/**
 * Several explanations of a case, each tested on a throwaway copy of the case copy, in this browser (step 4zi).
 * The same catalogue (tracelink/explanations.json, shipped in checks.json as `explain`) and the same steps as
 * tracelink/explain.py: who the case is about, the records that bear on each explanation, its guess made real on its
 * own in-memory Relate copy, and what the nine checks find there. No score, no ranking, no winner.
 * The browser has one worker, so the copies are made one after the other; each is freed before the next.
 */
import type { CheckFile, Dump, Exec } from "./explorer";
import type { GuessConf } from "./guesses";

/** guesses.ts `apply`, passed in (this module imports types only, so Node can run it for the parity test). */
export type Apply = (exec: Exec, conf: GuessConf, g: { kind: "link" | "same"; type: string | null; a: string; b: string; guessId: string }) => void;
/** guesses.ts `compare` (checks/whatif.cypher), passed in for the same reason. */
export type Compare = <H extends { check: string; members: string[] }>(exec: Exec, conf: GuessConf, before: H[], after: H[], ref: string | null) => { added: H[]; gone: H[] };

interface EvSpec { q: string[]; say: string }
interface ExplSpec {
  for: "firm" | "foreign" | "any"; lawful: boolean; title: string; when?: string[];
  guess?: { kind: "link" | "same"; type?: string; a: string; b: string; unless?: string };
  supports: string[]; contradicts: string[]; missing?: { text: string; unless?: string[] }[];
}
export interface ExplainConf {
  evidence: Record<string, EvSpec>; say: Record<string, string>; explanations: Record<string, ExplSpec>;
  order: Record<"firm" | "foreign", string[]>; most: number; foreignFirst: string[]; ratio: number;
}
interface FullHit { check: string; title: string; members: string[]; value: number; refs: string[] }
interface Item { ids: string[]; rows: Record<string, unknown>[]; amount: number | null; pay?: number; goods?: number }
export interface Line { text: string; refs: string[]; evidence: string }
export interface Tested {
  key: string; title: string; lawful: boolean; supports: Line[]; contradicts: Line[]; missing: string[];
  dropped: { text: string; why: string }[]; facts: number | null;
  guess: { guessId: string; kind: "link" | "same"; type: string | null; a: string; b: string } | null; inCopy: string[];
  checks: { added: Shown[]; gone: Shown[]; found: number }; ms: number;
}
interface Shown { check: string; title: string; members: string[] }

function rows(exec: Exec, q: string, p: Record<string, unknown> | null = null): Record<string, unknown>[] {
  const r = exec(q, p);
  if (r.error) throw new Error(`explain: ${r.error.split("\n")[0]}`);
  return r.rows;
}

/** The nine checks with their records, in checks/run.py's order (by check, biggest value first). */
function runFull(exec: Exec, files: CheckFile[]): FullHit[] {
  const m = rows(exec, "MATCH (g:GraphMeta) RETURN toString(g.windowFrom) AS f, toString(g.windowTo) AS t, g.floor AS floor")[0];
  const p = { from: String(m.f), to: String(m.t), floor: Number(m.floor), home: "XN" };
  const out: FullHit[] = [];
  for (const f of files) {
    const rs = [...rows(exec, f.cypher, p)].sort((a, b) => Number(b.value) - Number(a.value));
    const seen = new Set<string>();
    for (const r of rs) {
      const members = (r.members as string[]).map(String).sort();
      const k = members.join("+");
      if (seen.has(k)) continue;
      seen.add(k);
      const refs = [...new Set(((r.refs as unknown[]) ?? []).filter((x) => x).map(String))];
      out.push({ check: f.id, title: f.title, members, value: Math.round(Number(r.value) * 100) / 100, refs });
    }
  }
  return out;
}

/** An in-memory copy of the case copy (its load script), without the agent's stored guesses. */
function copyOf(part: Dump, scratch: () => { exec: Exec; free: () => void }) {
  const s = scratch();
  try {
    for (const b of part.batches) {
      const r = s.exec(b.cypher, b.rows ? { rows: b.rows } : null);
      if (r.error) throw new Error(`explain: ${r.error.split("\n")[0]}`);
    }
    rows(s.exec, "MATCH (x:Guess) DETACH DELETE x");
  } catch (e) { s.free(); throw e; }
  return s;
}

const nameOf = (exec: Exec, i: string) => {
  const r = rows(exec, "MATCH (n {id: $i}) RETURN n.label AS name", { i });
  return r.length && r[0].name ? String(r[0].name) : i;
};

function foreignIn(exec: Exec, refs: string[]): string | null {
  const ids = [...refs, ...refs.filter((r) => r.includes(":")).map((r) => r.slice(r.lastIndexOf(":") + 1))];
  let got = rows(exec, "UNWIND $ids AS i MATCH (f:ForeignParty {id: i}) RETURN DISTINCT f.id AS id", { ids });
  if (!got.length) got = rows(exec, "UNWIND $ids AS i MATCH (:Payment {id: i})-[:PAID_FROM|PAID_TO]->(:BankAccount)"
    + "<-[:HOLDS]-(f:ForeignParty) RETURN f.id AS id, count(*) AS n ORDER BY n DESC, id", { ids });
  return got.length ? String(got[0].id) : null;
}

export interface Subject { o: string; kind: "firm" | "foreign"; why: string }

/** The other party the explanations are about (tracelink/explain.py subject). */
export function subject(exec: Exec, conf: ExplainConf, x: string, hits: FullHit[]): Subject | null {
  for (const h of hits) {
    if (!h.members.includes(x)) continue;
    const others = h.members.filter((m) => m !== x);
    const f = conf.foreignFirst.includes(h.check) || !others.length ? foreignIn(exec, h.refs) : null;
    if (f) return { o: f, kind: "foreign", why: `named by finding ${h.check}` };
    if (others.length) return { o: others[0], kind: "firm", why: `on finding ${h.check} with it` };
  }
  let r = rows(exec, "MATCH (x:Taxpayer {id: $x})-[s:SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT]-(o:Taxpayer) "
    + "WHERE s.knownShared IS NULL OR s.knownShared = false RETURN DISTINCT o.id AS id ORDER BY id", { x });
  if (r.length) return { o: String(r[0].id), kind: "firm", why: "shares a director, address or account with it" };
  r = rows(exec, "MATCH (o)-[:OWNS]->(x:Taxpayer {id: $x}) RETURN o.id AS id, labels(o) AS l ORDER BY id", { x });
  const kind = (l: unknown) => ((l as string[]).includes("Taxpayer") ? "firm" : "foreign") as "firm" | "foreign";
  if (r.length) return { o: String(r[0].id), kind: kind(r[0].l), why: "owns part of it" };
  r = rows(exec, "MATCH (x:Taxpayer {id: $x})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment)"
    + "-[:PAID_FROM|PAID_TO]->(:BankAccount)<-[:HOLDS]-(o) WHERE o.id <> $x "
    + "AND (o:Taxpayer OR o:ForeignParty) WITH o, sum(p.amount) AS m "
    + "RETURN o.id AS id, labels(o) AS l, m ORDER BY m DESC, id LIMIT 1", { x });
  if (r.length) return { o: String(r[0].id), kind: kind(r[0].l), why: "moved the most money with it" };
  r = rows(exec, "MATCH (d:Declaration)-[:IMPORTED_BY]->(:Taxpayer {id: $x}), (d)-[:SUPPLIED_BY]->(f) "
    + "RETURN f.id AS id, sum(d.customsValue) AS v ORDER BY v DESC, id LIMIT 1", { x });
  if (r.length) return { o: String(r[0].id), kind: "foreign", why: "its largest supplier abroad" };
  return null;
}

const item = (rs: Record<string, unknown>[]): Item => {
  const am = rs.map((r) => r.amount).filter((v): v is number => typeof v === "number");
  return { ids: rs.map((r) => String(r.id)), rows: rs, amount: am.length ? am.reduce((a, b) => a + b, 0) : null };
};

/** Every evidence item for the pair (tracelink/explain.py evidence). */
export function evidence(exec: Exec, conf: ExplainConf, x: string, o: string): Record<string, Item> {
  const ev: Record<string, Item> = {};
  for (const [key, spec] of Object.entries(conf.evidence)) {
    const got: Record<string, unknown>[] = [], seen = new Set<string>();
    for (const q of spec.q) for (const r of rows(exec, q, { x, o })) {
      if (r.id && !seen.has(String(r.id))) { seen.add(String(r.id)); got.push(r); }
    }
    ev[key] = item(got);
  }
  const pay = [...ev.pay_xo.rows, ...ev.pay_ox.rows];
  ev.cit_silent = !ev.disclosed.ids.length ? ev.cit_returns : item([]);
  ev.loan_note = item(pay.filter((r) => ["loan", "finance"].some((w) => String(r.note ?? "").toLowerCase().includes(w))));
  const both = ev.pay_xo.ids.length > 0 && ev.pay_ox.ids.length > 0;
  ev.two_way = item(both ? pay : []);
  ev.one_way = item(pay.length && !both ? pay : []);
  const paid = ev.pay_xo, goods = ev.goods_ox;
  if (paid.ids.length && goods.ids.length) {
    const pa = paid.amount ?? 0, ga = goods.amount ?? 0;
    const over = pa > conf.ratio * ga, near = !over && pa >= ga / conf.ratio;
    const br = [...paid.rows, ...goods.rows];
    ev.overpaid = { ...item(over ? br : []), pay: pa, goods: ga };
    ev.paid_matches = { ...item(near ? br : []), pay: pa, goods: ga };
  } else ev.overpaid = ev.paid_matches = item([]);
  ev.paid_no_goods = item(paid.ids.length && !goods.ids.length && !ev.invoices_ox.ids.length ? paid.rows : []);
  ev.wht_silent = item(paid.ids.length && !ev.wht.ids.length ? paid.rows : []);
  return ev;
}

/** 234616.13 -> '234,616 XTS' (agent/facts.py xts). */
export const xts = (v: number) => Math.abs(v) >= 10 ? `${Math.trunc(v).toLocaleString("en-US")} XTS`
  : `${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} XTS`;

const PLURAL: Record<string, [string, string]> = { payments: ["payment", "payments"], returns: ["return", "returns"],
  entries: ["entry", "entries"], invoices: ["invoice", "invoices"], lines: ["line", "lines"], do: ["does", "do"], name: ["names", "name"] };

function words(t: string, it: Item, names: { x: string; o: string }): string {
  const n = it.ids.length;
  const v: Record<string, string> = Object.fromEntries(Object.entries(PLURAL).map(([k, [one, many]]) => [k, n === 1 ? one : many]));
  Object.assign(v, { n: String(n), x: names.x, o: names.o, amount: it.amount != null ? xts(it.amount) : "" });
  if (it.pay != null && it.goods != null) Object.assign(v, { pay: xts(it.pay), goods: xts(it.goods), gap: xts(it.pay - it.goods) });
  return t.replace(/\{(\w+)\}/g, (_, k: string) => v[k] ?? `{${k}}`);
}

/** The explanations that apply to this pair, in the catalogue's order, at most `most`. */
export function options(conf: ExplainConf, kind: "firm" | "foreign", ev: Record<string, Item>): string[] {
  return conf.order[kind].filter((k) => {
    const e = conf.explanations[k];
    if (e.for !== kind && e.for !== "any") return false;
    return !e.when || e.when.some((w) => ev[w].ids.length);
  }).slice(0, conf.most);
}

function assess(conf: ExplainConf, key: string, ev: Record<string, Item>, names: { x: string; o: string }) {
  const e = conf.explanations[key];
  const lines = (keys: string[]): Line[] => keys.filter((k) => ev[k].ids.length)
    .map((k) => ({ text: words(conf.say[k] ?? conf.evidence[k].say, ev[k], names), refs: [...ev[k].ids], evidence: k }));
  const missing = (e.missing ?? []).filter((m) => !(m.unless ?? []).some((u) => ev[u].ids.length))
    .map((m) => m.text.split("{x}").join(names.x).split("{o}").join(names.o));
  return { supports: lines(e.supports), contradicts: lines(e.contradicts), missing };
}

function guessOf(conf: ExplainConf, key: string, exec: Exec, x: string, o: string, ev: Record<string, Item>): Tested["guess"] {
  const spec = conf.explanations[key].guess;
  if (!spec || (spec.unless && ev[spec.unless].ids.length)) return null;
  const ends: Record<string, string> = { x, o };
  if (spec.a === "xPerson" || spec.b === "xPerson") {
    const r = rows(exec, "MATCH (p:Person)-[:DIRECTS]->(:Taxpayer {id: $x}) RETURN p.id AS id ORDER BY id LIMIT 1", { x });
    if (!r.length) return null;
    ends.xPerson = String(r[0].id);
  }
  return { guessId: `E-${key}`, kind: spec.kind, type: spec.type ?? null, a: ends[spec.a], b: ends[spec.b] };
}

const show = (h: FullHit): Shown => ({ check: h.check, title: h.title, members: h.members });

export interface ExplainResult {
  subject: (Subject & { x: string; xName: string; oName: string }) | null; explanations: Tested[];
  copies: number; ms: number; totalMs?: number; parallel: number; options?: string[]; note?: string; by: string;
}

/** Test the scripted explanations (every one that applies) of case firm `x` on throwaway copies of the case copy. */
export function explain(part: Dump, files: CheckFile[], conf: ExplainConf, guessConf: GuessConf, x: string,
                        scratch: () => { exec: Exec; free: () => void }, apply: Apply, compare: Compare): ExplainResult {
  const t0 = performance.now();
  const s0 = copyOf(part, scratch);
  let base: FullHit[], sub: Subject | null, names = { x, o: "" }, keys: string[] = [];
  try {
    base = runFull(s0.exec, files);
    sub = subject(s0.exec, conf, x, base);
    if (sub) {
      names = { x: nameOf(s0.exec, x), o: nameOf(s0.exec, sub.o) };
      keys = options(conf, sub.kind, evidence(s0.exec, conf, x, sub.o));
    }
  } finally { s0.free(); }
  if (!sub) return { subject: null, explanations: [], copies: 0, ms: 0, parallel: 0, by: "scripted",
                     note: "Nobody on the records stands out to explain this firm's dealings with." };
  const t1 = performance.now();
  const outs: Tested[] = keys.map((key) => {
    const tk = performance.now();
    const s = copyOf(part, scratch);
    try {
      const ev = evidence(s.exec, conf, x, sub.o);
      const e = conf.explanations[key];
      const a = assess(conf, key, ev, names);
      const g = guessOf(conf, key, s.exec, x, sub.o, ev);
      if (g) apply(s.exec, guessConf, g);
      const inCopy = rows(s.exec, "MATCH ()-[r]->() WHERE r.sourcePk STARTS WITH 'guess:' RETURN r.sourcePk AS k").map((r) => String(r.k)).sort();
      const after = runFull(s.exec, files);
      const diff = compare(s.exec, guessConf, base, after, null);      // checks/whatif.cypher, in this copy
      return { key, title: e.title.split("{x}").join(names.x).split("{o}").join(names.o), lawful: e.lawful, ...a, dropped: [], facts: null,
               guess: g, inCopy, checks: { added: diff.added.map(show), gone: diff.gone.map(show), found: after.length },
               ms: Math.round(performance.now() - tk) };
    } finally { s.free(); }
  });
  return { subject: { ...sub, x, xName: names.x, oName: names.o }, explanations: outs, copies: outs.length,
           ms: Math.round(performance.now() - t1), totalMs: Math.round(performance.now() - t0), parallel: 1, options: keys, by: "scripted" };
}
