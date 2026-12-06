/**
 * The officer decides on the agent's guesses, in the browser: the same rules and words as tracelink/review.py.
 * "Why not" lines (what in the copy argues against a guess, from review/why-not/*.cypher), the record cards the officer opens, record versions,
 * and the rejection rule: a guess an officer ruled out, on any case, is refused with the officer's reason. Rejections are
 * NOT_SAME / NOT_LINKED links carried into the case copy; review/ruled-out.cypher finds them (same files as the server).
 * On the static site the review ledger lives in this browser's local storage (data.ts), not in cases/ledger.jsonl.
 *
 * No imports on purpose (types only): Node runs it with --experimental-strip-types for the parity test.
 */
import type { Exec } from "./explorer";

export interface LedgerEntry {
  at: string; officer: string; case: string; guessId: string; kind: "link" | "same"; type: string | null;
  a: string; b: string; aName: string | null; bName: string | null; agentReason: string; by: string | null;
  records: { id: string; version: string | null }[]; decision: "accept" | "reject"; reason: string;
}
export interface GuessLike { guessId: string; kind: "link" | "same"; type: string | null; a: string; b: string;
  aName: string | null; bName: string | null; refs: string[]; reason: string; by?: string; status?: string }

export const REASON_MAX = 240;
export const OFFICER_MAX = 60;
export const DEFAULT_OFFICER = "officer on this computer";

function rows(exec: Exec, q: string, p: Record<string, unknown> | null = null): Record<string, unknown>[] {
  const r = exec(q, p);
  if (r.error) throw new Error(`review: ${r.error.split("\n")[0]}`);
  return r.rows;
}
type WhyNotConf = { files: [string, string][]; nothing: string };

/** [file name, line]: each file in review/why-not/ run on the case copy (shipped in checks.json guess.whyNot;
 *  tracelink/review.py why_not_lines runs the same files). A row is a line. */
export function whyNotLines(exec: Exec, conf: WhyNotConf, g: GuessLike): [string, string][] {
  const p = { kind: g.kind, type: g.kind === "link" ? g.type : null, a: g.a, b: g.b, an: g.aName || g.a, bn: g.bName || g.b };
  return conf.files.flatMap(([n, q]) => rows(exec, q, p).map((r) => r.line).filter((x): x is string => !!x).map((x): [string, string] => [n, x]));
}

/** Plain lines saying what in the case copy argues against guess g, or one line saying nothing does. */
export function whyNot(exec: Exec, conf: WhyNotConf, g: GuessLike): string[] {
  const out = whyNotLines(exec, conf, g).map(([, x]) => x);
  return out.length ? out : [conf.nothing];
}

/** Each guess with whyNot and whyNotFrom (the files its lines came from), and {file: query} for those files. */
export function whyNotShown<G extends GuessLike>(exec: Exec, conf: WhyNotConf, gs: G[]) {
  const used = new Set<string>();
  const out = gs.map((g) => {
    const got = whyNotLines(exec, conf, g);
    const whyNotFrom = [...new Set(got.map(([n]) => n))];
    whyNotFrom.forEach((n) => used.add(n));
    return { ...g, whyNot: got.length ? got.map(([, x]) => x) : [conf.nothing], whyNotFrom };
  });
  return { guesses: out, queries: Object.fromEntries(conf.files.filter(([n]) => used.has(n))) as Record<string, string> };
}

export interface RecordCard { kind: string; values: Record<string, string>; links?: { type: string; from: string; fromName: string | null; to: string; toName: string | null }[] }

/** What the officer opens before deciding: a node's values, or for a register row the link it stands for. */
export function cards(exec: Exec, refs: string[]): Record<string, RecordCard> {
  const ids = [...new Set(refs)];
  const out: Record<string, RecordCard> = {};
  for (const r of rows(exec, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, labels(n) AS l, properties(n) AS p", { ids })) {
    const l = (r.l as string[]) ?? ["Record"];
    const p = r.p as Record<string, unknown>;
    out[r.id as string] = { kind: l[l.length > 1 ? l.length - 1 : 0], values: Object.fromEntries(Object.keys(p).sort().filter((k) => k !== "id").map((k) => [k, String(p[k])])) };
  }
  const rest = ids.filter((i) => !out[i]);
  if (rest.length) {
    for (const r of rows(exec, "UNWIND $ids AS i MATCH (a)-[x]->(b) WHERE x.sourcePk = i RETURN x.sourcePk AS id, type(x) AS t, a.id AS a, a.label AS an, b.id AS b, b.label AS bn", { ids: rest })) {
      const c = (out[r.id as string] ??= { kind: "Register row", values: {}, links: [] });
      c.links!.push({ type: r.t as string, from: r.a as string, fromName: (r.an as string) ?? null, to: r.b as string, toName: (r.bn as string) ?? null });
    }
  }
  return Object.fromEntries(ids.filter((i) => out[i]).map((i) => [i, out[i]]));
}

function fnv(s: string): string {   // a short fingerprint (not a security hash): only compared within this browser
  let h = 0xcbf29ce484222325n;
  for (const ch of new TextEncoder().encode(s)) { h ^= BigInt(ch); h = (h * 0x100000001b3n) & 0xffffffffffffffffn; }
  return h.toString(16).padStart(16, "0");
}
const canon = (v: unknown): string => JSON.stringify(v, (_k, x) => (x && typeof x === "object" && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, (x as Record<string, unknown>)[k]])) : x));

const PULL_STAMPS = new Set(["pulledFrom", "pulledAt", "pulledSha256"]);

/** {ref: version or null}: each cited record's fingerprint as this graph holds it now (null = not there). The stamps a
 * copy puts on a record it pulled in are left out (tracelink/review.py versions): they say where it came from. */
export function versions(exec: Exec, refs: string[], derived: string[]): Record<string, string | null> {
  const ids = [...new Set(refs)];
  const got: Record<string, Record<string, unknown>> = {};
  for (const r of rows(exec, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, properties(n) AS p", { ids })) {
    got[r.id as string] = { p: Object.fromEntries(Object.entries(r.p as Record<string, unknown>).filter(([k]) => !PULL_STAMPS.has(k))) };
  }
  const rest = ids.filter((i) => !got[i]);
  if (rest.length) {
    for (const r of rows(exec, "UNWIND $ids AS i MATCH (a)-[x]->(b) WHERE x.sourcePk = i AND NOT type(x) IN $d RETURN x.sourcePk AS id, type(x) AS t, a.id AS a, b.id AS b, properties(x) AS p", { ids: rest, d: derived })) {
      (got[r.id as string] ??= {})[`${r.t}:${r.a}>${r.b}`] = r.p;
    }
  }
  return Object.fromEntries(ids.map((i) => [i, got[i] ? fnv(canon(got[i])) : null]));
}

/** A rejection in words, as a fact about two records. */
export function ruling(e: Pick<LedgerEntry, "kind" | "type" | "a" | "b">): string {
  if (e.kind === "same") return `${e.a} is not ${e.b}`;
  const verb = ({ DIRECTS: "does not direct", OWNS: "does not own part of", HOLDS: "does not hold", LOCATED_AT: "is not at" } as Record<string, string>)[e.type ?? ""] ?? "is not linked to";
  return `${e.a} ${verb} ${e.b}`;
}

/** A rejection as the copy holds it: a NOT_SAME / NOT_LINKED link between two records (step 4zt part 3). */
export type Rejection = Pick<LedgerEntry, "case" | "at" | "reason" | "kind" | "type" | "a" | "b">;

/** The rejections among ledger lines as the rows review/carry.cypher takes (tracelink/review.py carry_rows). */
export function carryRows(rejected: Partial<LedgerEntry>[]): Record<string, unknown>[] {
  const out: Record<string, unknown>[] = [];
  for (const e of rejected ?? []) {
    if ((e.decision ?? "reject") !== "reject" || !e.kind || !e.a || !e.b) continue;
    out.push({ kind: e.kind, type: e.kind === "link" ? e.type ?? null : null, a: e.a, b: e.b, case: e.case ?? null,
               at: e.at ?? "", reason: e.reason ?? null, officer: e.officer ?? null,
               guessId: e.guessId || `${e.case}:${e.a}:${e.b}`, seq: out.length });
  }
  return out;
}

/** Carry the officers' rejections into a case copy as links between its records (review/carry.cypher). */
export function carry(exec: Exec, query: string, rejected: Partial<LedgerEntry>[]): number {
  const r = carryRows(rejected);
  if (r.length) rows(exec, query, { rows: r });
  return r.length;
}

/** The officer's rejection of this same guess, read from the links in the copy (review/ruled-out.cypher), or null. */
export function ruledOut(exec: Exec, query: string, kind: string, type: string | null, a: string, b: string): Rejection | null {
  const got = rows(exec, query, { kind, type: kind === "link" ? type : null, a, b });
  return got.length ? (got[0] as unknown as Rejection) : null;
}

export function refusal(e: Rejection): string {
  return `an officer ruled this out on case ${e.case} (${e.at.slice(0, 10)}): ${ruling(e)}. Their reason: ${e.reason}`;
}

/** The decision's reason and officer as they would be written, or an Error in plain words (review.check_decision). */
export function checkDecision(g: GuessLike, decision: string, reason0: string, seen: string[], officer0: string | null): { reason: string; officer: string } {
  if (decision !== "accept" && decision !== "reject") throw new Error("decide accept or reject");
  const reason = String(reason0 ?? "").split(/\s+/).filter(Boolean).join(" ");
  if (!reason) throw new Error("give a one-line reason");
  if (reason.length > REASON_MAX) throw new Error(`keep the reason to one line (${REASON_MAX} characters)`);
  const officer = String(officer0 ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, OFFICER_MAX) || DEFAULT_OFFICER;
  if (g.status !== "proposed") throw new Error(`this guess was already decided (${g.status})`);
  if (decision === "accept") {
    const unseen = g.refs.filter((r) => !seen.includes(r));
    if (unseen.length) throw new Error(`open every record it rests on before accepting (${unseen.length} not opened yet)`);
  }
  return { reason, officer };
}

export function entry(ref: string, g: GuessLike, decision: "accept" | "reject", reason: string, officer: string, vers: Record<string, string | null>): LedgerEntry {
  return { at: new Date().toISOString().replace(/\.\d+Z$/, "Z"), officer, case: ref, guessId: g.guessId, kind: g.kind, type: g.type ?? null,
           a: g.a, b: g.b, aName: g.aName, bName: g.bName, agentReason: g.reason, by: g.by ?? null,
           records: g.refs.map((id) => ({ id, version: vers[id] ?? null })), decision, reason };
}

/** Set the guess's status on the copy (it stays a guess; the office graph is never written). */
export function mark(exec: Exec, guessId: string, decision: "accept" | "reject", reason: string, officer: string, at: string): void {
  rows(exec, "MATCH (x:Guess {guessId: $id}) SET x.status = $s, x.decisionReason = $r, x.decidedBy = $o, x.decidedAt = $at",
       { id: guessId, s: decision === "accept" ? "accepted" : "rejected", r: reason, o: officer, at });
}
