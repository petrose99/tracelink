/**
 * The case's own working copy, in the browser: the same selection as tracelink/casecopy.py (its queries come in
 * data/checks.json), run on the in-memory office store, then that part of the load script goes into a new in-memory
 * Relate graph of its own. The server writes a file per case; here there is no file, so the copy lives in the
 * worker until the page is closed. tests/test_static_site.py compares the selection with Python's.
 *
 * No imports on purpose (types only): Node runs it with --experimental-strip-types for that test.
 */
import type { Dump, Exec, Hit } from "./explorer";

export interface CopyQueries {
  register: string; paid: string; step1: string; step2Records: string; step2Parties: string; farEnd: string;
  derived: string[]; records: string[];
  /** Record linkage (4zu): entities over entries, their entries, entries a match reaches, a far entry's firm. */
  entities?: string; entries?: string; matched?: string; farFirm?: string;
}
export interface Selection {
  ids: string[]; firms: string[]; why: { peers: string[]; register: string[]; payments: string[] };
  /** Entries outside the two steps that an entity or a match reached, with their firms (copied in, marked as pulled). */
  matchedIn: string[];
}

function rows(exec: Exec, q: string, p: Record<string, unknown>): Record<string, unknown>[] {
  const r = exec(q, p);
  if (r.error) throw new Error(`case copy: ${r.error.split("\n")[0]}`);
  return r.rows;
}
const ids = (rs: Record<string, unknown>[], k = "id") => rs.map((r) => r[k]).filter((x): x is string => typeof x === "string");
const sortedSet = (xs: Iterable<string>) => [...new Set(xs)].sort();

/** Which records the case copy holds: the case firm, its peers on a finding, its register ties and payees, with
 * their own records (step one) and what those records name (step two). */
export function select(exec: Exec, q: CopyQueries, ref: string, hits: Hit[]): Selection {
  const peers = new Set(hits.filter((h) => h.members.includes(ref)).flatMap((h) => h.members));
  const register = sortedSet(ids(rows(exec, q.register, { ref })));
  const payments = sortedSet(ids(rows(exec, q.paid, { ref })));
  const firms = sortedSet([ref, ...peers, ...register, ...payments]);
  const out = new Set<string>(firms);
  const rec = new Set(q.records);
  const step1 = rows(exec, q.step1, { firms, derived: q.derived });
  const isRecord = (r: Record<string, unknown>) => (r.labels as string[]).some((l) => rec.has(l));
  ids(step1).forEach((x) => out.add(x));
  const step2 = rows(exec, q.step2Records, { ids: ids(step1.filter(isRecord)) });
  ids(step2).forEach((x) => out.add(x));
  ids(rows(exec, q.step2Parties, { ids: ids(step1.filter((r) => !isRecord(r))) })).forEach((x) => out.add(x));
  const pays = ids(step2.filter((r) => (r.labels as string[]).includes("Payment")));
  for (const r of rows(exec, q.farEnd, { ids: pays })) for (const k of ["a", "h"]) if (typeof r[k] === "string") out.add(r[k] as string);
  // Record linkage, as casecopy.matches(): one round out from the selection.
  let matchedIn: string[] = [];
  if (q.entities && q.entries && q.matched && q.farFirm) {
    const sel = sortedSet(out);
    const ents = new Set(ids(rows(exec, q.entities, { ids: sel })));
    const reach = new Set([...ids(rows(exec, q.entries, { ids: [...ents].sort() })), ...ids(rows(exec, q.matched, { ids: sel }))]);
    const far = new Set([...reach].filter((x) => !out.has(x)));
    for (const x of ids(rows(exec, q.farFirm, { ids: [...far].sort() }))) if (!out.has(x)) far.add(x);
    ids(rows(exec, q.entities, { ids: [...far].sort() })).forEach((x) => ents.add(x));
    matchedIn = sortedSet(far);
    for (const x of [...ents, ...far]) out.add(x);
  }
  peers.delete(ref);
  return { ids: sortedSet(out), firms, why: { peers: sortedSet(peers), register, payments }, matchedIn };
}

const quote = (s: string) => "'" + s.replace(/\\/g, "\\\\").replace(/'/g, "\\'") + "'";

/** The office store's load script cut down to the selected records (and GraphMeta, which has no id), plus a
 * CaseCopy note: links come only when both ends are in the copy. */
export function cut(dump: Dump, sel: Selection, ref: string, copiedAt: string): Dump {
  const keep = new Set(sel.ids);
  const far = new Set(sel.matchedIn ?? []);
  let nodes = 0, rels = 0;
  const batches: Dump["batches"] = [];
  for (const b of dump.batches) {
    if (!b.rows) { batches.push(b); continue; }
    const isLink = /\bMATCH \(a:/.test(b.cypher);
    let rs = (b.rows as { s?: string; e?: string; p: { id?: string } }[]).filter((r) =>
      isLink ? keep.has(r.s!) && keep.has(r.e!) : r.p.id === undefined || keep.has(r.p.id));
    let cypher = b.cypher;
    // Entries a match reached from outside the two steps are marked as pulled, as the server marks them (the server
    // also keeps a sha256 of what each said; here the demo file itself is that record).
    if (!isLink && rs.some((r) => r.p.id !== undefined && far.has(r.p.id))) {
      const pulled = rs.filter((r) => far.has(r.p.id!)), rest = rs.filter((r) => !far.has(r.p.id!));
      batches.push({ cypher: cypher.replace(/\}\)\s*$/, ", pulledFrom: 'demo file', pulledAt: " + quote(copiedAt) + "})"), rows: pulled });
      nodes += pulled.length;
      rs = rest;
      if (!rs.length) continue;
    }
    if (!rs.length) continue;
    if (isLink) rels += rs.length; else nodes += rs.length;
    batches.push({ cypher, rows: rs });
  }
  batches.push({
    cypher: `CREATE (:CaseCopy {case: ${quote(ref)}, source: 'demo file', copiedAt: ${quote(copiedAt)}, firms: [${sel.firms.map(quote).join(", ")}]})`,
    rows: null,
  });
  return { version: 1, nodes: nodes + 1, relationships: rels, batches };
}

/** sha256 of a text as hex (the sealed export's fingerprint). */
export async function sha256(text: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
