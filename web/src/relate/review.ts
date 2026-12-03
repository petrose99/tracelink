/**
 * The officer decides on the agent's guesses, in the browser: the same rules and words as tracelink/review.py.
 * "Why not" lines (what in the copy argues against a guess), the record cards the officer opens, record versions,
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
const one = (exec: Exec, q: string, p: Record<string, unknown>) => rows(exec, q, p)[0] ?? {};
const setOf = (exec: Exec, q: string, k: string) =>
  [...new Set(rows(exec, q, { k }).map((r) => r.x).filter((x) => x != null).map(String))].sort();
const disjoint = (x: string[], y: string[]) => !x.some((v) => y.includes(v));
const ls = (xs: string[]) => xs.join(", ");

/** Plain lines saying what in the case copy argues against guess g (tracelink/review.py why_not, same words). */
export function whyNot(exec: Exec, g: GuessLike): string[] {
  const { a, b } = g, an = g.aName ?? a, bn = g.bName ?? b;
  const lab: Record<string, Record<string, unknown>> = {};
  for (const k of [a, b]) lab[k] = one(exec, "MATCH (n {id: $k}) RETURN labels(n) AS l, n.label AS name, n.sector AS sector, n.country AS country", { k });
  const la = (lab[a].l as string[]) ?? [], lb = (lab[b].l as string[]) ?? [];
  const both = (l: string) => la.includes(l) && lb.includes(l);
  const out: string[] = [];
  if (g.kind === "same") {
    if (both("Taxpayer")) {
      const ra = Number(one(exec, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", { k: a }).n ?? 0);
      const rb = Number(one(exec, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", { k: b }).n ?? 0);
      out.push(`Each has its own tax number (${a}, ${b})` + (ra && rb ? ` and files its own returns (${ra} and ${rb} in the copy).` : "."));
      for (const [rel, what] of [["LOCATED_AT", "Registered at different addresses"], ["HOLDS", "Different bank accounts"]]) {
        const q = `MATCH (n {id: $k})-[:${rel}]->(x) RETURN coalesce(x.label, x.id) AS x`;
        const xa = setOf(exec, q, a), xb = setOf(exec, q, b);
        if (xa.length && xb.length && disjoint(xa, xb)) out.push(`${what}: ${ls(xa)} / ${ls(xb)}.`);
      }
      const sa = lab[a].sector as string | null, sb = lab[b].sector as string | null;
      if (sa && sb && sa !== sb) out.push(`Different trades on the register: ${sa} / ${sb}.`);
    } else if (both("Person")) {
      out.push(`The register keeps them as two people (${a}, ${b}).`);
      const q = "MATCH (n {id: $k})-[:DIRECTS]->(t) RETURN t.label AS x";
      const xa = setOf(exec, q, a), xb = setOf(exec, q, b);
      if (xa.length && xb.length && disjoint(xa, xb)) out.push(`They direct different firms: ${ls(xa)} / ${ls(xb)}.`);
    } else if (both("ForeignParty")) {
      const ca = lab[a].country as string | null, cb = lab[b].country as string | null;
      if (ca && cb && ca !== cb) out.push(`Different countries: ${ca} / ${cb}.`);
    }
    if (an === bn) out.push("Same name, different entries: they could be namesakes.");
  } else {
    const t = g.type;
    if (t === "DIRECTS" || t === "OWNS") {
      out.push(`No register row says ${an} ${t === "DIRECTS" ? "directs" : "owns part of"} ${bn}.`);
      if (la.includes("Person")) {
        const n = Number(one(exec, "MATCH (p:Person) WHERE p.label = $n AND p.id <> $k RETURN count(p) AS n", { n: an, k: a }).n ?? 0);
        if (n) out.push(`${n} other ${n === 1 ? "person" : "people"} in the copy ${n === 1 ? "is" : "are"} also called ${an}: a namesake is possible.`);
        const xa = setOf(exec, "MATCH ({id: $k})-[:DIRECTS]->(:Taxpayer)-[:LOCATED_AT]->(x) RETURN x.label AS x", a);
        const xb = setOf(exec, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", b);
        if (xa.length && xb.length && disjoint(xa, xb)) out.push(`${an}'s firms are at other addresses than ${bn} (${ls(xa)} / ${ls(xb)}).`);
      }
      if (la.includes("ForeignParty")) {
        out.push("Selling to a firm is also what an unrelated supplier does" + (lab[a].country ? `; ${an} is abroad (${lab[a].country}).` : "."));
      }
    } else if (t === "HOLDS") {
      const h = setOf(exec, "MATCH (x)-[:HOLDS]->({id: $k}) RETURN x.label AS x", b);
      if (h.length) out.push(`The bank's registry lists ${ls(h)} as the holder of ${b}.`);
    } else if (t === "LOCATED_AT") {
      const h = setOf(exec, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", a);
      if (h.length) out.push(`${an} is registered at ${ls(h)}.`);
    }
  }
  return out.length ? out : ["Nothing in the copy argues against it; the records only hint at it."];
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

/** {ref: version or null}: each cited record's fingerprint as this graph holds it now (null = not there). */
export function versions(exec: Exec, refs: string[], derived: string[]): Record<string, string | null> {
  const ids = [...new Set(refs)];
  const got: Record<string, Record<string, unknown>> = {};
  for (const r of rows(exec, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, properties(n) AS p", { ids })) got[r.id as string] = { p: r.p };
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
