/**
 * The graph explorer and Cypher box for Relate running in the browser (WebAssembly).
 *
 * A line-by-line port of tracelink/graphapi.py: the same fixed Cypher, the same answer shapes, the same word filter.
 * tests/test_static_site.py runs this file under Node against the Python Explorer and compares the answers.
 *
 * No imports on purpose: Node runs it with --experimental-strip-types for that test. The engine is passed in as
 * `exec`, one statement at a time, returning Relate's wire envelope (parsed).
 */

export interface Envelope {
  columns: string[];
  columnTypes?: string[];
  rows: Record<string, unknown>[];
  stats?: Record<string, number>;
  error: string | null;
}
export type Exec = (cy: string, params?: Record<string, unknown> | null) => Envelope;

interface WNode { kind: "node"; id: number; labels: string[]; properties: Record<string, unknown> }
interface WRel { kind: "relationship"; id: number; type: string; start_node: number; end_node: number; properties: Record<string, unknown> }
type Props = Record<string, unknown>;
type End = [string[], Props];
export type Answer = [number, Record<string, unknown>];

// ── vocabulary (tracelink/graphapi.py) ───────────────────────────────────────

const HIDDEN_TYPES = new Set(["SHARES_AGENT"]);
const HUB_LABELS = new Set(["ClearingAgent"]);
const SKIP_LABELS = new Set(["GraphMeta", "LinkageRun"]);
const RECORD_LABELS = ["Payment", "Declaration", "Invoice", "Return", "LedgerEntry"];
const EXPAND_LIMIT = 25, EXPAND_MAX = 100, EXPAND_RAW = 2000;
const SEARCH_LIMIT = 10, SEARCH_MAX = 25, SEARCH_RAW = 200;
const QUERY_MIN = 2, QUERY_MAX = 80;
const ACCEPTS = "A firm, person, account or record id (NV-T-047), or a name as any record writes it";
const ID = /^[A-Za-z0-9_.:-]{1,120}$/;

// "Who else does this party deal with?" (4u), as in graphapi.py.
const DEALS_KINDS = ["Person", "ClearingAgent", "Address", "ForeignParty", "BankAccount"];
const DEALS_THIS: Record<string, string> = { Person: "this person", ClearingAgent: "this agent", Address: "this address",
  ForeignParty: "this party abroad", BankAccount: "this account" };
const DEALS_DIRECT: Record<string, string> = { DIRECTS: "Director of it (company register)", OWNS: "Owns shares in it (company register)",
  LOCATED_AT: "Registered at {this} (taxpayer register)", HOLDS: "Holds {this} (bank registry)" };
const DEALS_VIA: Record<string, string> = { "DECLARED_BY:Declaration": "Customs entries {this} cleared for it",
  "SUPPLIED_BY:Declaration": "Customs entries: it imported goods from {this}",
  "SUPPLIED_BY:Invoice": "Invoices from {this} billed to it",
  "DISCLOSES_RELATED:Return": "Its tax return names {this} as a related party",
  "REPORTS_PAYEE:Return": "Its withholding tax return reports paying {this}" };
const DEALS_PAID: Record<string, string> = { PAID_FROM: "Bank payments from {this} to it", PAID_TO: "Bank payments from it to {this}" };
const DEALS_ORDER = ["DIRECTS", "OWNS", "LOCATED_AT", "HOLDS", "DISCLOSES_RELATED", "REPORTS_PAYEE", "DECLARED_BY",
  "SUPPLIED_BY", "PAID_TO", "PAID_FROM"];
const DEALS_MAX = 200, DEALS_RECORDS = 12, DEALS_RAW = 5000;

const REL_CAPTION: Record<string, string> = {
  FILED: "Filed", HOLDS: "Holds this bank account", LOCATED_AT: "At this address", DIRECTS: "Director",
  OWNS: "Owner", IMPORTED_BY: "Imported by", SUPPLIED_BY: "Supplied by",
  DECLARED_BY: "Cleared by (clearing agent)", BILLED_TO: "Billed to", PAID_FROM: "Paid from",
  PAID_TO: "Paid to", DISCLOSES_RELATED: "Related party (company income tax return)",
  REPORTS_PAYEE: "Paid abroad (withholding tax return)", CHARGED_TO: "Charged to (taxpayer account)",
  SHARES_ACCOUNT: "Same bank account", SHARES_DIRECTOR: "Same director", SHARES_ADDRESS: "Same address",
  SHARES_AGENT: "Same clearing agent", LIVES_AT: "Lives at (company register)",
  MAY_BE_SAME: "May be the same entry (record linkage)", RESOLVES: "Entity of this entry (record linkage)",
};
const REL_FAMILY: Record<string, string> = {
  DIRECTS: "register", OWNS: "register", LOCATED_AT: "register", SHARES_DIRECTOR: "register",
  SHARES_ADDRESS: "register", HOLDS: "bank", PAID_FROM: "bank", PAID_TO: "bank", SHARES_ACCOUNT: "bank",
  IMPORTED_BY: "customs", DECLARED_BY: "customs", SHARES_AGENT: "customs", SUPPLIED_BY: "invoices",
  BILLED_TO: "invoices", FILED: "returns", DISCLOSES_RELATED: "returns", REPORTS_PAYEE: "returns",
  CHARGED_TO: "returns", LIVES_AT: "register", MAY_BE_SAME: "register", RESOLVES: "register",
};
const REL_DATED: Record<string, string> = { DIRECTS: "validFrom", OWNS: "validFrom" };
for (const t of ["FILED", "SUPPLIED_BY", "BILLED_TO", "PAID_FROM", "PAID_TO", "IMPORTED_BY", "DECLARED_BY",
  "DISCLOSES_RELATED", "REPORTS_PAYEE", "CHARGED_TO"]) REL_DATED[t] = "record";
export const FAMILIES = ["register", "bank", "customs", "invoices", "returns"];
const STATUS_ORDER: Record<string, number> = { observed: 0, derived: 1 };
const STATE_TYPES = new Set(["DIRECTS", "OWNS", "HOLDS", "LOCATED_AT", "SHARES_ACCOUNT", "SHARES_DIRECTOR",
  "SHARES_ADDRESS", "SHARES_AGENT"]);
const KIND_WORD: Record<string, string> = {
  Taxpayer: "Taxpayer", Person: "Person", ForeignParty: "Party abroad", ClearingAgent: "Clearing agent",
  Address: "Address", BankAccount: "Bank account", VatReturn: "VAT return",
  CitReturn: "Company income tax return", WhtReturn: "Withholding tax return", Return: "Tax return",
  LedgerEntry: "Taxpayer account entry", Declaration: "Customs declaration", Invoice: "Invoice",
  Payment: "Payment", Entity: "Entity (the entries record linkage joins)",
};
const CAPTION_PROPERTY: Record<string, string> = {
  Taxpayer: "label", Person: "label", ForeignParty: "label", ClearingAgent: "label", Address: "label",
  BankAccount: "id", Declaration: "id", Invoice: "invoiceNumber", Payment: "id", Return: "period",
  VatReturn: "period", CitReturn: "period", WhtReturn: "period", LedgerEntry: "period", Entity: "label",
};

// ── small helpers ────────────────────────────────────────────────────────────

const has = (o: Props, k: string) => Object.prototype.hasOwnProperty.call(o, k);
const sorted = (xs: string[]) => [...xs].sort();
/** Python's < on str: code points (all of ours are below U+FFFF, so UTF-16 order is the same). */
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);

/** Relate's wire sends dates as ISO text: the first 10 characters are the day. */
function iso(v: unknown): string | null {
  return typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v) ? v.slice(0, 10) : null;
}

function monthText(period: unknown): string | null {
  const n = typeof period === "number" ? period : Number(String(period));
  if (!Number.isInteger(n)) return null;
  const y = Math.floor(n / 100), m = n - y * 100;
  return m >= 1 && m <= 12 ? `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}` : null;
}

function monthRange(period: unknown): [string | null, string | null] {
  const t = monthText(period);
  if (!t) return [null, null];
  const [y, m] = t.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return [`${t}-01`, `${t}-${String(last).padStart(2, "0")}`];
}

function kindOf(labels: string[]): string {
  return labels.find((x) => x !== "Return") ?? labels[0] ?? "Node";
}

function familyOf(rtype: string, a: string[] = [], b: string[] = []): string {
  if (rtype === "SUPPLIED_BY" && (a.includes("Declaration") || b.includes("Declaration"))) return "customs";
  return REL_FAMILY[rtype] ?? "register";
}

function captionOf(labels: string[], props: Props): string {
  const kind = kindOf(labels);
  const key = CAPTION_PROPERTY[kind];
  const v = key ? props[key] : undefined;
  if (key === "period" && v !== undefined && v !== null) return `${KIND_WORD[kind] ?? kind} ${monthText(v) ?? v}`;
  if (kind === "Payment" && props.valueDate) return `Payment ${iso(props.valueDate)}`;
  if (kind === "Declaration" && props.dateRegistered) return `Import ${iso(props.dateRegistered)}`;
  if (kind === "Entity" && Number(props.size ?? 0) > 1) return `${props.label ?? props.id} (${Number(props.size)} entries)`;
  return String(v !== undefined && v !== null && v !== "" ? v : props.id || (KIND_WORD[kind] ?? kind));
}

function recordDates(props: Props): [string | null, string | null, string | null] {
  for (const key of ["valueDate", "issueDate", "dateRegistered"]) {
    const d = iso(props[key]);
    if (d) return [d, d, key];
  }
  if (props.period !== undefined && props.period !== null) {
    const [lo, hi] = monthRange(props.period);
    if (lo) return [lo, hi, "period"];
  }
  return [null, null, null];
}

function dateFields(rtype: string, rp: Props, a: End, b: End): Record<string, unknown> {
  const f: Record<string, unknown> = { dateKind: "none", date: null, dates: null, validFrom: null, validTo: null,
    period: null, dateBasis: null };
  const vf = iso(rp.validFrom), vt = iso(rp.validTo);
  if (vf || vt) return { ...f, dateKind: "state", validFrom: vf, validTo: vt, dateBasis: "validFrom" };
  for (const [labels, props] of [a, b]) {
    if (RECORD_LABELS.some((x) => labels.includes(x))) {
      const [lo, hi, basis] = recordDates(props);
      if (basis === "period") return { ...f, dateKind: "period", dates: { first: lo, last: hi }, period: lo!.slice(0, 7), dateBasis: "period" };
      if (basis) return { ...f, dateKind: "event", date: lo, dateBasis: basis };
    }
  }
  if (STATE_TYPES.has(rtype)) f.dateKind = "state";
  return f;
}

/** SHA-1 of UTF-8 text as hex: the relationship id must be the server's (R- + first 16 hex). */
export function sha1(text: string): string {
  const bytes = new TextEncoder().encode(text);
  const len = bytes.length, words = new Uint32Array((((len + 8) >> 6) + 1) * 16);
  for (let i = 0; i < len; i++) words[i >> 2] |= bytes[i] << (24 - (i % 4) * 8);
  words[len >> 2] |= 0x80 << (24 - (len % 4) * 8);
  words[words.length - 1] = len * 8;
  let h0 = 0x67452301, h1 = 0xefcdab89, h2 = 0x98badcfe, h3 = 0x10325476, h4 = 0xc3d2e1f0;
  const w = new Uint32Array(80);
  for (let o = 0; o < words.length; o += 16) {
    for (let i = 0; i < 16; i++) w[i] = words[o + i];
    for (let i = 16; i < 80; i++) { const x = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]; w[i] = (x << 1) | (x >>> 31); }
    let a = h0, b = h1, c = h2, d = h3, e = h4;
    for (let i = 0; i < 80; i++) {
      const [f, k] = i < 20 ? [(b & c) | (~b & d), 0x5a827999] : i < 40 ? [b ^ c ^ d, 0x6ed9eba1]
        : i < 60 ? [(b & c) | (b & d) | (c & d), 0x8f1bbcdc] : [b ^ c ^ d, 0xca62c1d6];
      const t = (((a << 5) | (a >>> 27)) + f + e + k + w[i]) >>> 0;
      e = d; d = c; c = (b << 30) | (b >>> 2); b = a; a = t;
    }
    h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0; h4 = (h4 + e) >>> 0;
  }
  return [h0, h1, h2, h3, h4].map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");
}

function relId(start: unknown, rtype: string, end: unknown, rp: Props): string {
  const ev = rp.evidenceIds as unknown[] | undefined;
  const src = rp.sourcePk || (ev ?? []).map(String).join(",");
  return "R-" + sha1(`${start}|${rtype}|${end}|${src}`).slice(0, 16);
}

export function gnode(labels: string[], props: Props, degree?: number | null): Record<string, unknown> | null {
  labels = sorted(labels);
  if (!props.id || labels.some((l) => SKIP_LABELS.has(l))) return null;
  const hub = labels.some((l) => HUB_LABELS.has(l));
  const n: Record<string, unknown> = { id: props.id, labels, kind: kindOf(labels), caption: captionOf(labels, props),
    properties: { ...props }, expandable: !hub, hub, opens: true };
  if (hub && degree !== undefined && degree !== null) n.degree = degree;
  return n;
}

function grel(rtype: string, rp: Props, a: End, b: End): Record<string, unknown> {
  return { id: relId(a[1].id, rtype, b[1].id, rp), type: rtype, caption: REL_CAPTION[rtype] ?? rtype,
    family: familyOf(rtype, a[0], b[0]), status: rp.status || "observed", start: a[1].id, end: b[1].id,
    ...dateFields(rtype, rp, a, b), properties: { ...rp } };
}

/** "Latest first" on ISO text, the way the server sorts it (an empty date first). */
function negCmp(a: string, b: string): number {
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] > b[i] ? -1 : 1;
  return a.length - b.length;
}

export class BadRequest extends Error {}

function int(v: unknown, dflt: number, lo: number, hi: number, name: string): number {
  if (v === undefined || v === null || v === "") return dflt;
  const s = String(v).trim();
  if (!/^[+-]?\d+$/.test(s)) throw new BadRequest(`${name} must be a number`);
  const n = Number(s);
  if (n < lo || n > hi) throw new BadRequest(`${name} must be ${lo} to ${hi}`);
  return n;
}

function list(v: unknown, most: number, name: string, pat: RegExp): string[] {
  if (!v) return [];
  const xs = String(v).split(",").map((x) => x.trim()).filter(Boolean);
  if (xs.length > most || !xs.every((x) => pat.test(x))) throw new BadRequest(`bad ${name}`);
  return xs;
}

// ── the explorer ─────────────────────────────────────────────────────────────

export const SOURCES_MAX = 200;

// ── one firm, many spellings (tracelink/names.py, the same steps) ──────────────────────────────────────────────
// The register, customs and the banks each keep their own copy of a name; Relate's full-text index `names` covers
// every copy. A spelling is put under a party only through a record: the register, a customs entry quoting the tax
// number, or a bank account the bank lists as its own. Register entries sharing a name are never merged.

type Row = Record<string, unknown>;
type Rows = (cy: string, p: Record<string, unknown>) => Row[];
export interface Spelling { text: string; where: string; records: string[]; count: number; why: string }
interface SpellAcc { text: string; where: string; seen: Set<string>; why: string }
export interface NameHit {
  id: string; name: string; kind: string; score: number; exact: boolean; spellings: Spelling[];
  sameName?: { other: string; otherName: string; shares: string[]; why: string }[];
}

const NAME_RAW = 60;
const NAME_STOP = new Set(["pty", "ltd", "limited", "co", "cc", "inc", "plc", "sa", "gmbh", "group", "the", "and", "of",
  "or", "not", "to"]);
const NAME_KINDS = ["Taxpayer", "Person", "ForeignParty", "ClearingAgent"];

const NAME_HITS = `
CALL db.index.fulltext.queryNodes('names', $q) YIELD node, score
WITH node, score LIMIT $raw
OPTIONAL MATCH (node)-[:IMPORTED_BY]->(imp:Taxpayer)
OPTIONAL MATCH (h)-[:HOLDS]->(node)
WITH node, score, imp, collect(h) AS hs
RETURN node.id AS id, labels(node) AS labels, node.label AS label, node.importerName AS importerName,
       node.holderName AS holderName, score, imp.id AS impId, imp.label AS impLabel,
       [x IN hs | {id: x.id, label: x.label, labels: labels(x)}] AS holders`;

const SAME_NAME = `
MATCH (p) WHERE p.id IN $ids AND (p:Person OR p:Taxpayer)
MATCH (o) WHERE o.id <> p.id AND labels(o) = labels(p) AND toLower(o.label) = toLower(p.label)
OPTIONAL MATCH (p)-[:DIRECTS|OWNS]->(t:Taxpayer)<-[:DIRECTS|OWNS]-(o)
OPTIONAL MATCH (p)-[:HOLDS]->(b:BankAccount)<-[:HOLDS]-(o)
OPTIONAL MATCH (p)-[:LOCATED_AT]->(a:Address)<-[:LOCATED_AT]-(o)
OPTIONAL MATCH (p)<-[:DIRECTS|OWNS]-(d:Person)-[:DIRECTS|OWNS]->(o)
RETURN p.id AS id, o.id AS other, o.label AS otherLabel, collect(DISTINCT t.id) AS firms,
       collect(DISTINCT b.id) AS accounts, collect(DISTINCT a.id) AS addresses, collect(DISTINCT d.id) AS directors
ORDER BY id, other`;

const SPELT = `
MATCH (t {id: $id})
OPTIONAL MATCH (d:Declaration)-[:IMPORTED_BY]->(t)
WITH t, collect(d) AS ds
OPTIONAL MATCH (t)-[:HOLDS]->(b:BankAccount)
WITH t, ds, collect(b) AS bs
RETURN t.label AS label,
       [x IN ds WHERE x.importerName IS NOT NULL | {text: x.importerName, rec: x.id}] AS customs,
       [x IN bs WHERE x.holderName IS NOT NULL | {text: x.holderName, rec: x.id}] AS bank`;

export function nameWords(text: unknown): string[] {
  return (String(text ?? "").toLowerCase().match(/[a-z0-9]+/g) ?? []).filter((w) => w.length > 1 && !NAME_STOP.has(w)).slice(0, 6);
}

const nameTerm = (w: string, last: boolean) => (w.length < 4 || last ? `${w}*` : `${w}~`);

export function nameQueries(text: string): string[] {
  const ws = nameWords(text);
  if (!ws.length) return [];
  const head = ws.slice(0, -1).map((w) => nameTerm(w, false));
  const last = ws[ws.length - 1];
  const lasts = [nameTerm(last, true), ...(last.length >= 4 ? [nameTerm(last, false)] : [])];
  const out = lasts.map((x) => [...head, x].join(" AND "));
  if (ws.length > 1) out.push(ws.map((w) => nameTerm(w, false)).join(" OR "));
  return out;
}

type Source = [string, string, string[], string, string, string, string];

function sourceOf(h: Row): Source | null {
  const labels = (h.labels as string[]) ?? [];
  if (labels.includes("Declaration")) {
    if (!h.impId || !h.importerName) return null;
    return [String(h.impId), String(h.impLabel), ["Taxpayer"], String(h.importerName), "customs entry", String(h.id),
      `customs entries quote tax number ${h.impId}`];
  }
  if (labels.includes("BankAccount")) {
    const hs = (h.holders as { id: string; label: string; labels: string[] }[]) ?? [];
    if (hs.length !== 1 || !h.holderName) return null;
    const x = hs[0];
    return [x.id, x.label, [...x.labels], String(h.holderName), "bank account", String(h.id),
      `the bank lists ${h.id} as the account of ${x.id}`];
  }
  const kind = NAME_KINDS.find((k) => labels.includes(k));
  if (!kind) return null;
  const where = kind === "Taxpayer" ? "taxpayer register" : kind === "Person" ? "company register" : "register";
  return [String(h.id), String(h.label), [kind], String(h.label), where, String(h.id), "the register's own name"];
}

const nameKindOf = (labels: string[]) => NAME_KINDS.find((k) => labels.includes(k)) ?? labels[0] ?? "";
const round = (x: number, d: number) => Math.round(x * 10 ** d) / 10 ** d;

function apart(r: Row): { other: string; otherName: string; shares: string[]; why: string } {
  const shared: [string[], string][] = [[r.firms as string[], "named on firm"], [r.directors as string[], "director"],
    [r.accounts as string[], "bank account"], [r.addresses as string[], "address"]];
  const has = shared.filter(([v]) => v && v.length).map(([v, w]) => `${w} ${sorted(v).slice(0, 3).join(", ")}`);
  const other = String(r.other);
  const person = other.startsWith("NV-P");
  const who = person ? "person" : "taxpayer";
  const ids = person ? "person ids" : "tax numbers";
  const why = has.length
    ? `Same name as ${other}, another ${who} on the register. Kept apart: different ${ids}, but they share ${has.join("; ")}: check whether they are one.`
    : `Same name as ${other}, another ${who} on the register. Kept apart: different ${ids}, and they share no firm, bank account, address or director.`;
  return { other, otherName: String(r.otherLabel), shares: has, why };
}

export function findNames(rows: Rows, text: string, limit = 10): NameHit[] {
  const qs = nameQueries(text);
  if (!qs.length) return [];
  const multi = nameWords(text).length > 1;
  const found = new Map<string, NameHit & { acc: Map<string, SpellAcc> }>();
  for (let i = 0; i < qs.length; i++) {
    const exact = i < qs.length - (multi ? 1 : 0);
    if (!exact && found.size >= 5) break;
    let hits: Row[];
    try { hits = rows(NAME_HITS, { q: qs[i], raw: NAME_RAW }); } catch { return []; }
    for (const h of hits) {
      const s = sourceOf(h);
      if (!s) continue;
      const [eid, label, labels, spelt, where, rec, why] = s;
      let e = found.get(eid);
      if (!e) {
        e = { id: eid, name: label, kind: nameKindOf(labels), score: 0, exact, spellings: [], acc: new Map() };
        found.set(eid, e);
      }
      e.score = Math.max(e.score, Number(h.score ?? 0));
      e.exact = e.exact || exact;
      const key = `${spelt}\u0000${where}`;
      let sp = e.acc.get(key);
      if (!sp) { sp = { text: spelt, where, seen: new Set(), why }; e.acc.set(key, sp); }
      sp.seen.add(rec);
    }
  }
  const out = [...found.values()].sort((a, b) => Number(!a.exact) - Number(!b.exact) ||
    round(b.score, 6) - round(a.score, 6) || cmp(a.id, b.id)).slice(0, limit);
  const same = new Map<string, NameHit["sameName"]>();
  const ids = out.filter((e) => e.kind === "Taxpayer" || e.kind === "Person").map((e) => e.id);
  if (ids.length) for (const r of rows(SAME_NAME, { ids })) {
    const k = String(r.id);
    if (!same.has(k)) same.set(k, []);
    same.get(k)!.push(apart(r));
  }
  const reg = (w: string) => w !== "taxpayer register" && w !== "company register";
  return out.map((e) => {
    const sp: Spelling[] = [...e.acc.values()].map((s) => {
      const seen = [...s.seen].sort();
      return { text: s.text, where: s.where, why: s.why, records: seen.slice(0, 3), count: seen.length };
    }).sort((a, b) => Number(reg(a.where)) - Number(reg(b.where)) || b.count - a.count || cmp(a.text, b.text));
    const r: NameHit = { id: e.id, name: e.name, kind: e.kind, score: round(e.score, 4), exact: e.exact, spellings: sp };
    if (same.has(e.id)) r.sameName = same.get(e.id);
    return r;
  });
}

export function foundAs(e: NameHit, typed: string): Spelling | null {
  const ws = nameWords(typed);
  const holds = (t: string) => { const have = nameWords(t); return ws.length > 0 && ws.every((w) => have.some((h) => h.startsWith(w))); };
  if (holds(e.name)) return null;
  const other = e.spellings.filter((s) => s.text !== e.name && holds(s.text));
  if (!other.length) return null;
  let s = other[0];
  for (const x of other.slice(1)) if (x.count > s.count || (x.count === s.count && x.text > s.text)) s = x;
  return { text: s.text, where: s.where, records: s.records, count: s.count, why: s.why };
}

export function spellingsOf(rows: Rows, nid: string): Spelling[] {
  let got: Row[];
  try { got = rows(SPELT, { id: nid }); } catch { return []; }
  if (!got.length || !got[0].label) return [];
  const r = got[0];
  const by = new Map<string, SpellAcc>();
  const parts: [string, { text: string; rec: string }[], string][] = [
    ["customs entry", (r.customs as { text: string; rec: string }[]) ?? [], `customs entries quote tax number ${nid}`],
    ["bank account", (r.bank as { text: string; rec: string }[]) ?? [], `the bank lists the account as ${nid}'s`]];
  for (const [where, xs, why] of parts) for (const x of xs) {
    if (x.text.toLowerCase() === String(r.label).toLowerCase()) continue;
    const k = `${x.text}\u0000${where}`;
    if (!by.has(k)) by.set(k, { text: x.text, where, seen: new Set(), why });
    by.get(k)!.seen.add(x.rec);
  }
  return [...by.values()].map((s) => {
    const seen = [...s.seen].sort();
    return { text: s.text, where: s.where, why: s.why, records: seen.slice(0, 3), count: seen.length };
  }).sort((a, b) => cmp(a.where, b.where) || b.count - a.count || cmp(a.text, b.text));
}

export class Explorer {
  private schemaV: Record<string, unknown> | null = null;
  private exec: Exec;
  private dataAsAt: string | null;
  constructor(exec: Exec, dataAsAt: string | null = null) { this.exec = exec; this.dataAsAt = dataAsAt; }

  q(cy: string, p?: Record<string, unknown>): Record<string, unknown>[] {
    const r = this.exec(cy, p ?? null);
    if (r.error) throw new Error(r.error);
    return r.rows;
  }

  /** "Check the brief's sources": each cited id opened in the store, as agent/graph.py Graph.sources does. */
  sources(ids: unknown): Record<string, unknown> {
    const list = [...new Set((Array.isArray(ids) ? ids : []).map(String))].slice(0, SOURCES_MAX);
    if (!list.length) throw new BadRequest("send ?ids=id1,id2");
    const t0 = Date.now();
    const kinds = new Map<string, string>();
    for (const r of this.q("UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, labels(n) AS labels", { ids: list }))
      kinds.set(String(r.id), ((r.labels as string[] | null) ?? ["Record"])[0]);
    const rest = list.filter((i) => !kinds.has(i));
    if (rest.length)
      for (const r of this.q("UNWIND $ids AS i MATCH ()-[r]->() WHERE r.sourcePk = i RETURN DISTINCT r.sourcePk AS id", { ids: rest }))
        kinds.set(String(r.id), "Register row");
    return { records: list.map((i) => ({ id: i, found: kinds.has(i), kind: kinds.get(i) ?? null })), ms: Date.now() - t0,
      engine: "Relate in this browser" };
  }

  schema(): Record<string, unknown> {
    if (!this.schemaV) {
      const labels = this.q("MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS n ORDER BY label")
        .map((r) => [r.label as string, r.n as number] as const);
      const types = this.q("MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")
        .map((r) => [r.type as string, r.n as number] as const);
      const nodes = this.q("MATCH (n) RETURN count(n) AS n")[0].n as number;
      const dates = this.q(`
                MATCH (n) WHERE n:Payment OR n:Declaration OR n:Invoice
                WITH coalesce(n.valueDate, n.dateRegistered, n.issueDate) AS d
                RETURN min(d) AS lo, max(d) AS hi`)[0];
      const fam: Record<string, number> = Object.fromEntries(FAMILIES.map((f) => [f, 0]));
      for (const [t, n] of types) if (!HIDDEN_TYPES.has(t)) fam[REL_FAMILY[t] ?? "register"] += n;
      this.schemaV = {
        ready: true,
        labels: labels.filter(([l]) => !SKIP_LABELS.has(l)).map(([l, n]) => ({ label: l, count: n,
          caption: KIND_WORD[l] ?? l, captionProperty: CAPTION_PROPERTY[l] ?? null, layer: false, hub: HUB_LABELS.has(l) })),
        relationshipTypes: types.map(([t, n]) => ({ type: t, count: n, caption: REL_CAPTION[t] ?? t,
          dated: REL_DATED[t] ?? null, expand: !HIDDEN_TYPES.has(t) })),
        families: FAMILIES.map((f) => ({ family: f, links: fam[f], loaded: fam[f] > 0 })),
        timeRange: { dateFrom: iso(dates.lo), dateTo: iso(dates.hi) },
        totals: { nodes, relationships: types.reduce((s, [, n]) => s + n, 0) },
      };
    }
    return { ...this.schemaV, dataAsAt: this.dataAsAt };
  }

  search(q: unknown, limitIn?: unknown): Record<string, unknown> {
    const qs = String(q ?? "").trim();
    if (qs.length < QUERY_MIN || qs.length > QUERY_MAX) throw new BadRequest(`type ${QUERY_MIN} to ${QUERY_MAX} characters`);
    const limit = int(limitIn, SEARCH_LIMIT, 1, SEARCH_MAX, "limit");
    const low = qs.toLowerCase();
    const rows = this.q(`
            MATCH (n) WHERE n.id IS NOT NULL AND NOT n:GraphMeta
              AND (toLower(n.id) STARTS WITH $q OR toLower(coalesce(n.label, '')) STARTS WITH $q
                   OR toLower(coalesce(n.label, '')) CONTAINS (' ' + $q)
                   OR toLower(coalesce(n.invoiceNumber, '')) STARTS WITH $q)
            RETURN n LIMIT $raw`, { q: low, raw: SEARCH_RAW });
    const found: [number, number, string, Record<string, unknown>][] = [];
    for (const r of rows) {
      const n = r.n as WNode;
      const g = gnode(n.labels, n.properties);
      if (!g) continue;
      const ident = String(n.properties.id).toLowerCase();
      const name = String(n.properties.label || n.properties.invoiceNumber || "").toLowerCase();
      const rank = ident === low ? 0 : ident.startsWith(low) ? 1 : name.startsWith(low) ? 2 : 3;
      g.matched = rank < 2 ? "id" : "name";
      found.push([rank, Number(g.kind !== "Taxpayer"), String(g.caption).toLowerCase(), g]);
    }
    // One firm, many spellings (findNames above): names as customs and the banks wrote them, through the full-text index.
    const byId = new Map(found.map((x) => [String(x[3].id), x[3]]));
    const spelt = findNames((cy, p) => this.q(cy, p), qs, limit);
    const extra = spelt.filter((e) => !byId.has(e.id)).map((e) => e.id);
    const nodes = new Map<string, WNode>();
    if (extra.length) for (const r of this.q("MATCH (n) WHERE n.id IN $ids RETURN n", { ids: extra })) {
      const n = r.n as WNode;
      nodes.set(String(n.properties.id), n);
    }
    spelt.forEach((e, i) => {
      let g = byId.get(e.id) ?? null;
      if (!g && nodes.has(e.id)) {
        const n = nodes.get(e.id)!;
        g = gnode(n.labels, n.properties);
        if (!g) return;
        g.matched = "spelling";
        found.push([e.exact ? 4 : 5, i, "", g]);
      }
      if (!g) return;
      const fa = foundAs(e, qs);
      if (fa) g.foundAs = fa;
      if (e.sameName) g.sameName = e.sameName;
    });
    found.sort((a, b) => a[0] - b[0] || a[1] - b[1] || cmp(a[2], b[2]));
    const shown = found.slice(0, limit).map((x) => x[3]);
    return { q: qs, accepts: ACCEPTS, results: shown,
      total: found.length, shown: shown.length, capped: rows.length >= SEARCH_RAW, state: shown.length ? "ok" : "empty" };
  }

  private find(nid: unknown): Record<string, unknown> | null {
    if (typeof nid !== "string" || !ID.test(nid)) throw new BadRequest("not a node id");
    const rows = this.q("MATCH (n {id: $id}) OPTIONAL MATCH (n)-[r]-() RETURN n, count(r) AS deg", { id: nid });
    const n = rows[0]?.n as WNode | null | undefined;
    if (!n || n.labels.some((l) => SKIP_LABELS.has(l))) return null;
    return gnode(n.labels, n.properties, rows[0].deg as number);
  }

  private available(nid: string): [Record<string, unknown>[], Record<string, number>] {
    const rows = this.q(`
            MATCH (n {id: $id})-[r]-(m)
            RETURN type(r) AS type, startNode(r) = n AS out, labels(m) AS ml, labels(n) AS nl, count(*) AS c`, { id: nid });
    const avail = new Map<string, number>(), byFamily: Record<string, number> = {};
    for (const r of rows) {
      const t = r.type as string;
      if (HIDDEN_TYPES.has(t)) continue;
      const d = r.out ? "out" : "in";
      const fam = familyOf(t, r.nl as string[], r.ml as string[]);
      const k = JSON.stringify([t, d, fam]);
      avail.set(k, (avail.get(k) ?? 0) + (r.c as number));
      byFamily[fam] = (byFamily[fam] ?? 0) + (r.c as number);
    }
    const keys = [...avail.keys()].map((k) => JSON.parse(k) as [string, string, string])
      .sort((a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1]) || cmp(a[2], b[2]));
    return [keys.map(([t, d, f]) => ({ type: t, direction: d, family: f, caption: REL_CAPTION[t] ?? t,
      count: avail.get(JSON.stringify([t, d, f])) })), byFamily];
  }

  node(nid: unknown): Record<string, unknown> | null {
    const g = this.find(nid);
    if (!g) return null;
    const [avail, byFamily] = this.available(nid as string);
    const out: Record<string, unknown> = { node: g, available: avail, byFamily,
      neighbourCount: Object.values(byFamily).reduce((s, x) => s + x, 0), dataAsAt: this.dataAsAt };
    if (g.kind === "Taxpayer" || g.kind === "ForeignParty") out.spellings = spellingsOf((cy, p) => this.q(cy, p), nid as string);
    return out;
  }

  expand(nid: unknown, type?: unknown, family?: unknown, dir: unknown = "both", limitIn?: unknown): Record<string, unknown> | null {
    const g = this.find(nid);
    if (!g) return null;
    const limit = int(limitIn, EXPAND_LIMIT, 1, EXPAND_MAX, "limit");
    if (!["out", "in", "both"].includes(dir as string)) throw new BadRequest("dir is out, in or both");
    const types = list(type, 20, "type", /^[A-Z_]{1,40}$/);
    const fams = list(family, FAMILIES.length, "family", /^[a-z]{1,20}$/);
    if (fams.length && !fams.every((f) => FAMILIES.includes(f))) throw new BadRequest(`family is one of ${FAMILIES.join(", ")}`);
    const [avail, byFamily] = this.available(nid as string);
    const base = { node: g, available: avail, byFamily, limit, dataAsAt: this.dataAsAt,
      filter: { type: types, family: fams, dir } };
    if (g.hub) {
      return { ...base, nodes: [], relationships: [], total: g.degree ?? 0, shown: 0, more: 0, capped: false,
        state: "hub", refused: "A clearing agent works for many firms, so it is not opened. Open a firm instead." };
    }
    const rows = this.q(`
            MATCH (n {id: $id})-[r]-(m)
            RETURN r, startNode(r) = n AS out, m LIMIT $raw`, { id: nid, raw: EXPAND_RAW });
    const meNode = this.q("MATCH (n {id: $id}) RETURN n", { id: nid })[0].n as WNode;
    const me: End = [g.labels as string[], meNode.properties];
    const lines: [Record<string, unknown>, End][] = [];
    for (const r of rows) {
      const rel = r.r as WRel, m = r.m as WNode;
      if (HIDDEN_TYPES.has(rel.type) || m.labels.some((l) => SKIP_LABELS.has(l))) continue;
      const out = Boolean(r.out);
      if ((dir === "out" && !out) || (dir === "in" && out) || (types.length && !types.includes(rel.type))) continue;
      const other: End = [sorted(m.labels), m.properties];
      const [a, b] = out ? [me, other] : [other, me];
      const line = grel(rel.type, rel.properties, a, b);
      if (fams.length && !fams.includes(line.family as string)) continue;
      lines.push([line, other]);
    }
    const dkey = (l: Record<string, unknown>) =>
      String(l.date || (l.dates as { last?: string } | null)?.last || l.validFrom || "");
    lines.sort((x, y) => (STATUS_ORDER[x[0].status as string] ?? 9) - (STATUS_ORDER[y[0].status as string] ?? 9)
      || cmp(x[0].type as string, y[0].type as string) || negCmp(dkey(x[0]), dkey(y[0]))
      || cmp(x[0].id as string, y[0].id as string));   // a tie (same type and date) in link id order, on any engine
    const shown = lines.slice(0, limit);
    const nodes = new Map<unknown, Record<string, unknown> | null>();
    for (const [, [labels, props]] of shown) if (!nodes.has(props.id)) nodes.set(props.id, gnode(labels, props));
    return { ...base, nodes: [...nodes.values()].filter(Boolean), relationships: shown.map((x) => x[0]),
      total: lines.length, shown: shown.length, more: lines.length - shown.length,
      capped: rows.length >= EXPAND_RAW, undatedKept: true, state: shown.length ? "ok" : "empty" };
  }
  /** "Who else does this party deal with?" (graphapi.py Explorer.dealings): every taxpayer a director, clearing agent,
   * address, party abroad or bank account connects to, and the records that connect them. */
  dealings(nid: unknown): Record<string, unknown> | null {
    const g = this.find(nid);
    if (!g) return null;
    const kind = g.kind as string;
    if (!DEALS_KINDS.includes(kind)) throw new BadRequest("dealings are for a person, clearing agent, address, party abroad or bank account");
    const thisW = DEALS_THIS[kind];
    const fill = (t: string) => t.replace("{this}", thisW);
    type Way = { how: string; caption: string; records: string[]; amount: number | null; amounts: Map<string, number> };
    const firms = new Map<string, { id: string; name: string; ways: Map<string, Way> }>();
    const add = (tin: string, name: string, key: string, caption: string, rec: unknown, amount?: number) => {
      let f = firms.get(tin);
      if (!f) firms.set(tin, f = { id: tin, name, ways: new Map() });
      let w = f.ways.get(key);
      if (!w) f.ways.set(key, w = { how: key, caption, records: [], amount: null, amounts: new Map() });
      if (rec != null && !w.records.includes(String(rec))) {
        w.records.push(String(rec));
        if (amount !== undefined) w.amounts.set(String(rec), amount);
      }
    };
    let raw = 0;
    let rows = this.q(`
            MATCH (x {id: $id})-[r]-(t:Taxpayer)
            RETURN type(r) AS type, r.sourcePk AS rec, t.id AS tin, t.label AS name LIMIT $raw`, { id: nid, raw: DEALS_RAW });
    raw = Math.max(raw, rows.length);
    for (const r of rows) {
      const t = r.type as string;
      if (HIDDEN_TYPES.has(t)) continue;
      add(r.tin as string, r.name as string, t, fill(DEALS_DIRECT[t] ?? REL_CAPTION[t] ?? t), r.rec);
    }
    rows = this.q(`
            MATCH (x {id: $id})-[r1]-(rec)-[r2]-(t:Taxpayer)
            WHERE rec:Declaration OR rec:Invoice OR rec:Return
            RETURN type(r1) AS type, labels(rec) AS kinds, rec.id AS rec, t.id AS tin, t.label AS name LIMIT $raw`, { id: nid, raw: DEALS_RAW });
    raw = Math.max(raw, rows.length);
    for (const r of rows) {
      const ks = r.kinds as string[];
      const k = ks.includes("Declaration") ? "Declaration" : ks.includes("Invoice") ? "Invoice" : "Return";
      const key = `${r.type as string}:${k}`;
      add(r.tin as string, r.name as string, key, fill(DEALS_VIA[key] ?? `${KIND_WORD[k] ?? k} records`), r.rec);
    }
    const accts = kind === "BankAccount" ? [nid as string]
      : this.q("MATCH (x {id: $id})-[:HOLDS]->(a:BankAccount) RETURN a.id AS id", { id: nid }).map((r) => r.id as string);
    if (accts.length) {
      rows = this.q(`
                MATCH (a:BankAccount)<-[r1]-(p:Payment)-[r2]->(b:BankAccount)<-[:HOLDS]-(t:Taxpayer)
                WHERE a.id IN $accts AND NOT b.id IN $accts
                RETURN type(r1) AS side, p.id AS rec, p.amount AS amount, t.id AS tin, t.label AS name LIMIT $raw`, { accts, raw: DEALS_RAW });
      raw = Math.max(raw, rows.length);
      for (const r of rows) {
        const key = r.side as string;
        add(r.tin as string, r.name as string, key, fill(DEALS_PAID[key]), r.rec, Number(r.amount ?? 0));
      }
    }
    const order = (how: string) => { const i = DEALS_ORDER.indexOf(how.split(":")[0]); return i < 0 ? 99 : i; };
    const out = [...firms.values()].map((f) => {
      const ways = [...f.ways.values()].sort((a, b) => order(a.how) - order(b.how) || cmp(a.how, b.how)).map((w) => {
        const records = sorted(w.records);
        const amount = w.amounts.size ? Math.round(records.reduce((s, r) => s + (w.amounts.get(r) ?? 0), 0) * 100) / 100 : null;
        return { how: w.how, caption: w.caption, records: records.slice(0, DEALS_RECORDS), amount, count: records.length,
          more: Math.max(0, records.length - DEALS_RECORDS) };
      });
      return { id: f.id, name: f.name, ways, records: ways.reduce((s, w) => s + w.count, 0) };
    });
    const direct = (f: { ways: { how: string }[] }) => (f.ways.some((w) => w.how in DEALS_DIRECT) ? 0 : 1);
    out.sort((a, b) => direct(a) - direct(b) || b.records - a.records || cmp(a.id, b.id));
    const shown = out.slice(0, DEALS_MAX);
    return { node: g, this: thisW, firms: shown, total: out.length, shown: shown.length, capped: raw >= DEALS_RAW,
      state: shown.length ? "ok" : "empty", dataAsAt: this.dataAsAt };
  }
}

// ── the Cypher box ───────────────────────────────────────────────────────────

export const TIMEOUT_S = 10;
const MAX_ROWS = 500, MAX_CHARS = 4000, MAX_NODES = 3000, MAX_RELS = 6000;
const ADMIN = "is a command for the database's administrators";
const WRITE_WORDS: Record<string, string> = {
  CREATE: "CREATE would change it", MERGE: "MERGE would change it", SET: "SET would change it",
  DELETE: "DELETE would change it", DETACH: "DETACH DELETE would change it", REMOVE: "REMOVE would change it",
  DROP: "DROP would change it", FOREACH: "FOREACH is for changing data", INSERT: "INSERT would change it",
  LOAD: "LOAD CSV would bring files into it", USE: "USE switches to another database; this box reads this one",
  SHOW: `SHOW ${ADMIN}`, GRANT: `GRANT ${ADMIN}`, DENY: `DENY ${ADMIN}`, REVOKE: `REVOKE ${ADMIN}`,
  ALTER: `ALTER ${ADMIN}`, START: `START ${ADMIN}`, STOP: `STOP ${ADMIN}`, TERMINATE: `TERMINATE ${ADMIN}`,
  TRANSACTIONS: "IN TRANSACTIONS is for changing data in batches", BEGIN: "BEGIN opens a transaction",
  COMMIT: "COMMIT ends a transaction", ROLLBACK: "ROLLBACK ends a transaction",
};
const ALLOWED_PROCS = ["db.labels", "db.relationshiptypes"];
export const WRITE_REFUSED = "This box only reads data; Relate refused this query because it would change the store.";
const NO_RETURN = "Add RETURN to say what to show, for example RETURN p.";
const GENERIC = "Relate could not read this query. Check the brackets, arrows and names against the examples.";

export class Refused extends Error {
  words: string; layer: string; detail?: string;
  constructor(words: string, layer: string, detail?: string) {
    super(words);
    this.words = words; this.layer = layer; this.detail = detail;
  }
  body(): Record<string, unknown> {
    return { error: this.words, refused: this.layer, ...(this.detail ? { detail: this.detail } : {}) };
  }
}

type Tok = [string, string];

function tokens(cy: string): Tok[] {
  const out: Tok[] = [];
  let i = 0;
  const n = cy.length;
  while (i < n) {
    const c = cy[i];
    if (/\s/.test(c)) i += 1;
    else if (c === "'" || c === '"') {
      let j = i + 1;
      while (j < n && cy[j] !== c) j += cy[j] === "\\" ? 2 : 1;
      if (j >= n) throw new Refused("A quote is not closed.", "filter");
      out.push(["str", "''"]);
      i = j + 1;
    } else if (c === "`") {
      const k = cy.indexOf("`", i + 1);
      if (k < 0) throw new Refused("A backtick name is not closed.", "filter");
      out.push(["name", cy.slice(i + 1, k)]);
      i = k + 1;
    } else if (cy.startsWith("//", i)) {
      const k = cy.indexOf("\n", i);
      i = k < 0 ? n : k + 1;
    } else if (cy.startsWith("/*", i)) {
      const k = cy.indexOf("*/", i + 2);
      if (k < 0) throw new Refused("A /* comment is not closed.", "filter");
      i = k + 2;
    } else {
      const m = /^[A-Za-z_][A-Za-z0-9_]*/.exec(cy.slice(i, i + 200));
      if (m) { out.push(["word", m[0]]); i += m[0].length; } else { out.push(["sym", c]); i += 1; }
    }
  }
  return out;
}

const isTok = (t: Tok | undefined, k: string, s: string) => !!t && t[0] === k && t[1] === s;

/** Guard 1: the query with a trailing ';' taken off, or Refused with the plain reason. */
export function refusal(input: unknown): string {
  if (typeof input !== "string" || !input.trim()) throw new Refused("Type a Cypher query first.", "filter");
  let cy: string = input;
  if (cy.length > MAX_CHARS) throw new Refused(`The query is longer than ${MAX_CHARS} characters.`, "filter");
  const toks = tokens(cy);
  while (toks.length && isTok(toks[toks.length - 1], "sym", ";")) {
    toks.pop();
    cy = cy.trimEnd().replace(/;+$/, "");
  }
  if (!toks.length) throw new Refused("Type a Cypher query first.", "filter");
  if (toks.some((t) => isTok(t, "sym", ";"))) throw new Refused("Run one query at a time: take out the ';' between them.", "filter");
  for (let i = 0; i < toks.length; i++) {
    const [kind, text] = toks[i];
    if (kind !== "word") continue;
    if (i && (isTok(toks[i - 1], "sym", ".") || isTok(toks[i - 1], "sym", ":"))) continue;
    const up = text.toUpperCase();
    if (has(WRITE_WORDS, up)) throw new Refused(`This box only reads data; ${WRITE_WORDS[up]}.`, "filter");
    if (up === "EXPLAIN" || up === "PROFILE") throw new Refused(`Leave out ${up}: the box shows results, not plans.`, "filter");
    if (up === "CALL") {
      const nxt = toks[i + 1];
      if (isTok(nxt, "sym", "{") || isTok(nxt, "sym", "(")) continue;
      const name: string[] = [];
      let j = i + 1;
      while (j < toks.length && toks[j][0] === "word") {
        name.push(toks[j][1]);
        if (j + 1 < toks.length && isTok(toks[j + 1], "sym", ".")) { j += 2; continue; }
        break;
      }
      if (!ALLOWED_PROCS.includes(name.join(".").toLowerCase())) {
        throw new Refused("This box only reads data: CALL runs db.labels() and db.relationshipTypes() only"
          + (name.length ? `, not ${name.join(".")}.` : "."), "filter");
      }
    }
  }
  const word = (w: string) => toks.some(([k, t]) => k === "word" && t.toUpperCase() === w);
  if (!word("RETURN") && !word("CALL")) throw new Refused(NO_RETURN, "syntax");
  return cy;
}

const isNode = (v: unknown): v is WNode => !!v && typeof v === "object" && (v as WNode).kind === "node";
const isRel = (v: unknown): v is WRel => !!v && typeof v === "object" && (v as WRel).kind === "relationship";
const isGraph = (v: unknown): boolean =>
  isNode(v) || isRel(v) || (Array.isArray(v) && v.length > 0 && v.every(isGraph));

function walk(v: unknown, nodes: Map<number, WNode>, rels: Map<number, WRel>): void {
  if (isNode(v)) { if (!nodes.has(v.id)) nodes.set(v.id, v); }
  else if (isRel(v)) { if (!rels.has(v.id)) rels.set(v.id, v); }
  else if (Array.isArray(v)) for (const x of v) walk(x, nodes, rels);
  else if (v && typeof v === "object") for (const x of Object.values(v)) walk(x, nodes, rels);
}

const firstLine = (e: string) => (e.trim() ? e.trim().split("\n")[0].slice(0, 300) : "Error");
const changed = (s?: Record<string, number>) =>
  !!s && ["nodes_created", "nodes_deleted", "relationships_created", "relationships_deleted", "properties_set",
    "labels_added", "labels_removed", "indexes_added", "indexes_removed", "constraints_added", "constraints_removed"]
    .some((k) => (s[k] ?? 0) > 0);

export class CypherBox {
  /** `restore` puts the graph back as it was loaded; it runs when a query changed anything (guard 2). */
  private exec: Exec;
  private restore: () => void;
  constructor(exec: Exec, restore: () => void) { this.exec = exec; this.restore = restore; }

  answer(cyIn: unknown): Answer {
    const t0 = performance.now();
    let cy: string;
    try {
      cy = refusal(cyIn);
    } catch (e) {
      if (e instanceof Refused) return [400, e.body()];
      throw e;
    }
    return this.run(cy, t0);
  }

  /** Guards 2 and 3 and the answer, for a query the word filter passed. */
  run(cy: string, t0 = performance.now()): Answer {
    const r = this.exec(cy, null);
    if (changed(r.stats)) {
      this.restore();
      return [400, { error: WRITE_REFUSED, refused: "database",
        detail: "The query changed the in-browser copy; it was put back as loaded." }];
    }
    if (r.error) {
      const msg = firstLine(r.error);
      if (msg.includes("ReadOnly") || msg.includes("read-only")) return [400, { error: WRITE_REFUSED, refused: "database", detail: msg }];
      return [400, { error: GENERIC, refused: "syntax", detail: msg }];
    }
    const columns = r.columns ?? [];
    const more = r.rows.length > MAX_ROWS;
    const ptypes = (r.columnTypes ?? []).map((t) => t === "PATH");
    const got = r.rows.slice(0, MAX_ROWS).map((row) => columns.map((c) => row[c]));
    const body = this.convert(columns, got, ptypes);
    Object.assign(body, { shown: got.length, more, cap: MAX_ROWS, ms: Math.round(performance.now() - t0) });
    const notes: string[] = [];
    if (more) notes.push(`Showing the first ${MAX_ROWS} rows.`);
    if (body.capped) notes.push(`Drawing the first ${MAX_NODES} dots and ${MAX_RELS} lines.`);
    if ((body.dropped as { relationships: number }).relationships) notes.push("Links through a clearing agent (Same clearing agent) are never drawn and were left out.");
    body.notes = notes;
    return [200, body];
  }

  private convert(columns: string[], rows: unknown[][], paths: boolean[]): Record<string, unknown> {
    const nodes = new Map<number, WNode>(), rels = new Map<number, WRel>();
    for (const row of rows) walk(row, nodes, rels);
    const missing = new Set<number>();
    for (const r of rels.values()) {
      if (HIDDEN_TYPES.has(r.type)) continue;
      for (const e of [r.start_node, r.end_node]) if (!nodes.has(e)) missing.add(e);
    }
    if (missing.size) {
      const got = this.exec("MATCH (n) WHERE id(n) IN $ids RETURN n", { ids: [...missing].sort((a, b) => a - b) });
      for (const row of got.rows) { const n = row.n as WNode; nodes.set(n.id, n); }
    }
    const pub = new Map<number, unknown>(), raw = new Map<number, End>(), uniq = new Map<unknown, Record<string, unknown>>();
    const dropped = { nodes: 0, relationships: 0 };
    let capped = false;
    for (const [eid, n] of nodes) {
      const labels = sorted(n.labels), props = n.properties;
      const g = gnode(labels, props);
      if (!g) { dropped.nodes += 1; continue; }
      if (!uniq.has(g.id)) {
        if (uniq.size >= MAX_NODES) { capped = true; continue; }
        uniq.set(g.id, g);
      }
      pub.set(eid, g.id);
      raw.set(eid, [labels, props]);
    }
    const outRels: Record<string, unknown>[] = [], seen = new Set<unknown>();
    for (const r of rels.values()) {
      const a = r.start_node, b = r.end_node;
      if (HIDDEN_TYPES.has(r.type) || !pub.has(a) || !pub.has(b)) { dropped.relationships += 1; continue; }
      if (outRels.length >= MAX_RELS) { capped = true; continue; }
      const line = grel(r.type, r.properties, raw.get(a)!, raw.get(b)!);
      if (!seen.has(line.id)) { seen.add(line.id); outRels.push(line); }
    }
    const table = rows.some((row) => row.some((v) => v !== null && v !== undefined && !isGraph(v))) || (rows.length > 0 && !uniq.size);
    const cells = table ? rows.map((row) => row.map((v, i) => this.cell(v, nodes, paths[i]))) : [];
    return { nodes: [...uniq.values()], relationships: outRels, columns, rows: cells, table, graph: uniq.size > 0,
      dropped, capped };
  }

  private cell(v: unknown, nodes: Map<number, WNode>, path?: boolean): unknown {
    if (isNode(v)) { const n = nodes.get(v.id) ?? v; return captionOf(sorted(n.labels), n.properties); }
    if (isRel(v)) return REL_CAPTION[v.type] ?? v.type;
    if (path && Array.isArray(v)) {
      const k = v.filter(isRel).length;
      return `path of ${k} link${k !== 1 ? "s" : ""}`;
    }
    if (Array.isArray(v)) return v.map((x) => this.cell(x, nodes));
    return v ?? null;
  }
}

// ── loading the dump, and the nine checks ────────────────────────────────────

export interface Dump { version: number; nodes: number; relationships: number; batches: { cypher: string; rows: unknown[] | null }[] }
export interface CheckFile { id: string; title: string; cypher: string }
export interface Hit { check: string; members: string[]; value: number }

/** Every batch in order into an empty store. Throws on the first error. */
export function load(exec: Exec, dump: Dump): void {
  for (const b of dump.batches) {
    const r = exec(b.cypher, b.rows ? { rows: b.rows } : null);
    if (r.error) throw new Error(`loading the graph: ${firstLine(r.error)}`);
  }
}

/** The check params, read from the store's GraphMeta the way checks/run.py reads them. */
export function checkParams(exec: Exec): Record<string, unknown> {
  const r = exec("MATCH (g:GraphMeta) RETURN g.windowFrom AS f, g.windowTo AS t, g.floor AS floor", null);
  if (r.error || !r.rows.length) throw new Error("the graph has no GraphMeta");
  const m = r.rows[0];
  return { from: String(m.f), to: String(m.t), floor: Number(m.floor), home: "XN" };
}

/** The nine checks, run as written: one hit per member set, biggest value first (checks/run.py `run`). */
export function runChecks(exec: Exec, files: CheckFile[]): Hit[] {
  const p = checkParams(exec);
  const out: Hit[] = [];
  for (const f of files) {
    const r = exec(f.cypher, p);
    if (r.error) throw new Error(`${f.id}: ${firstLine(r.error)}`);
    const rows = [...r.rows].sort((a, b) => Number(b.value) - Number(a.value));
    const seen = new Set<string>();
    for (const row of rows) {
      const members = sorted((row.members as string[]).map(String));
      const key = members.join("+");
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ check: f.id, members, value: Math.round(Number(row.value) * 100) / 100 });
    }
  }
  return out;
}

/** The same hits as the export's? Order within a check may differ; members and values must not. */
export function sameHits(a: Hit[], b: Hit[]): boolean {
  const key = (h: Hit) => `${h.check}|${h.members.join("+")}|${h.value.toFixed(2)}`;
  const ka = a.map(key).sort(), kb = b.map(key).sort();
  return ka.length === kb.length && ka.every((x, i) => x === kb[i]);
}
