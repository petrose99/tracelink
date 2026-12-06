/**
 * The agent's guesses on a case copy, in the browser: the same rules as tracelink/guesses.py. A guess is stored on
 * the copy as a :Guess node (no `id`, no links, so no check or search meets it). What it would change is worked out
 * here, never taken from the agent: the copy is loaded into a throwaway in-memory Relate graph, the guess is made
 * real there, the shared-director/address/account/agent links are worked out again, and the nine checks run.
 * On the static site there is no model: the scripted guesses for the demo cases (agent/offline_guesses.json) come in
 * data/checks.json and go through the same rules. tests/test_static_site.py compares the result with Python's.
 *
 * No imports on purpose (types only): Node runs it with --experimental-strip-types for that test.
 */
import type { CheckFile, Dump, Exec, Hit } from "./explorer";

export interface ScriptStep { tool: "propose_link" | "propose_same_taxpayer"; args: { a: string; b: string; type?: string; refs: string[]; reason: string } }
export interface GuessConf {
  derive: string[];                                   // the world's derived-link queries, in order
  derivedTypes: string[];
  links: Record<string, [string[], string[]]>;        // type -> labels allowed at a, at b
  same: string[];
  reasonMax: number;
  script: { by: string; cases: Record<string, ScriptStep[]> };
  whatIf: string;                                     // checks/whatif.cypher: which findings a guess adds and takes away
  whatIfWrite: string;                                // checks/findings.py SIDES: both sides as Finding nodes
  ruledOut: string;                                   // review/ruled-out.cypher: has an officer ruled this guess out?
  carry: string;                                      // review/carry.cypher: rejections into the copy, as links
  whyNot: WhyNotConf;                                 // review/why-not/*.cypher: what argues against a guess
  matches?: { query: string; ruled?: string; by: string; whatIfs?: number };   // tracelink/matches.cypher (+ matches-ruled.cypher) (4zu)
}
export interface WhyNotConf { files: [string, string][]; nothing: string }
export interface Finding { check: string; title: string; members: string[]; names: string[] }
export interface WhatIf { added: Finding[]; gone: Finding[]; caseFirm: { before: number; after: number }; ms: number }
export interface Guess {
  guessId: string; case: string; kind: "link" | "same"; type: string | null; a: string; b: string;
  aName: string | null; bName: string | null; refs: string[]; reason: string; by: string; at: string;
  status: string; says: string; whatIf: WhatIf;
}

export class Refused extends Error {}
/** The rejection rule (relate/review.ts ruledOut on the copy): the officer's refusal text when this guess was ruled out, else null. */
export type RuledOut = ((kind: string, type: string | null, a: string, b: string) => string | null) | null;

const TYPE = /^[A-Z][A-Z_]{0,40}$/;

function rows(exec: Exec, q: string, p: Record<string, unknown> | null = null): Record<string, unknown>[] {
  const r = exec(q, p);
  if (r.error) throw new Error(`guess: ${r.error.split("\n")[0]}`);
  return r.rows;
}

function kindOf(exec: Exec, key: string): { labels: string[]; name: string | null } | null {
  const r = rows(exec, "MATCH (n {id: $id}) RETURN labels(n) AS labels, n.label AS name", { id: key });
  return r.length ? { labels: r[0].labels as string[], name: (r[0].name as string) ?? null } : null;
}

function missing(exec: Exec, refs: string[]): string[] {
  const found = new Set(rows(exec, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id", { ids: refs }).map((r) => r.id as string));
  const rest = refs.filter((i) => !found.has(i));
  if (rest.length) {
    for (const r of rows(exec, "UNWIND $ids AS i MATCH ()-[r]->() WHERE r.sourcePk = i RETURN DISTINCT r.sourcePk AS id", { ids: rest })) found.add(r.id as string);
  }
  return refs.filter((i) => !found.has(i));
}

/** Every guess on the copy, oldest first. */
export function listing(exec: Exec): Guess[] {
  const gs = rows(exec, "MATCH (g:Guess) RETURN properties(g) AS g").map((r) => {
    const g = { ...(r.g as Record<string, unknown>) };
    if (typeof g.whatIf === "string") g.whatIf = JSON.parse(g.whatIf);
    if (typeof g.matchReasons === "string") g.matchReasons = JSON.parse(g.matchReasons);
    g.type ??= null;
    return g as unknown as Guess;
  });
  return gs.sort((x, y) => Number(x.guessId.split("-").pop()) - Number(y.guessId.split("-").pop()));
}

/** The guess as it would be stored, or Refused with the reason in plain words (tracelink/guesses.py check_guess). */
export function checkGuess(exec: Exec, conf: GuessConf, kind: "link" | "same", a0: string, b0: string, type0: string | null | undefined,
                           refs0: string[], reason0: string, ruledOut: RuledOut = null) {
  const a = String(a0 ?? "").trim(), b = String(b0 ?? "").trim(), reason = String(reason0 ?? "").split(/\s+/).filter(Boolean).join(" ");
  const refs = (refs0 ?? []).map((x) => String(x).trim()).filter(Boolean);
  if (!a || !b || a === b) throw new Refused("a guess is about two different records: give both ids");
  const ruled = ruledOut?.(kind, kind === "link" ? String(type0 ?? "").trim().toUpperCase() : null, a, b);
  if (ruled) throw new Refused(ruled);
  if (!reason) throw new Refused("give a one-line reason");
  if (reason.length > conf.reasonMax) throw new Refused(`keep the reason to one line (${conf.reasonMax} characters)`);
  if (!refs.length) throw new Refused("cite the records the guess rests on (refs)");
  const ka = kindOf(exec, a), kb = kindOf(exec, b);
  if (!ka) throw new Refused(`${a} is not in this case's copy`);
  if (!kb) throw new Refused(`${b} is not in this case's copy`);
  let type: string | null = null;
  if (kind === "link") {
    type = String(type0 ?? "").trim().toUpperCase();
    const allowed = conf.links[type];
    if (!allowed) throw new Refused(`a proposed link is one of ${Object.keys(conf.links).join(", ")}`);
    if (!ka.labels.some((l) => allowed[0].includes(l)) || !kb.labels.some((l) => allowed[1].includes(l))) {
      throw new Refused(`${type} goes from a ${[...allowed[0]].sort().join(" or ")} to a ${[...allowed[1]].sort().join(" or ")}`);
    }
    if (rows(exec, `MATCH ({id: $a})-[:${type}]->({id: $b}) RETURN 1 AS x`, { a, b }).length) throw new Refused(`the register already has ${a} ${type} ${b}`);
  } else if (!ka.labels.some((l) => kb.labels.includes(l) && conf.same.includes(l))) {
    throw new Refused("two entries can be the same only if both are firms, both people or both parties abroad");
  }
  const bad = missing(exec, [...new Set(refs)]);
  if (bad.length) throw new Refused(`${bad.slice(0, 6).join(", ")} ${bad.length === 1 ? "is" : "are"} not in this case's copy`);
  for (const g of listing(exec)) {
    const sameEnds = new Set([g.a, g.b]).size === new Set([a, b, g.a, g.b]).size;
    if (g.kind === kind && g.type === type && sameEnds && (kind === "same" || g.a === a)) throw new Refused(`already proposed as ${g.guessId}`);
  }
  return { kind, type, a, b, aName: ka.name, bName: kb.name, refs, reason };
}

/** Make the guess real in a throwaway graph (never the copy), then work out the derived links again. */
export function apply(exec: Exec, conf: GuessConf, g: Pick<Guess, "kind" | "type" | "a" | "b" | "guessId">): void {
  if (g.kind === "link") {
    if (!g.type || !TYPE.test(g.type)) throw new Refused("bad link type");
    const from = String(rows(exec, "MATCH (m:GraphMeta) RETURN toString(m.windowFrom) AS f")[0].f);
    const p = { sourcePk: `guess:${g.guessId}`, status: "guess" };
    const extra = g.type === "DIRECTS" || g.type === "OWNS" ? ", r.validFrom = date($f)" + (g.type === "OWNS" ? ", r.sharePct = 50.0" : "") : "";
    rows(exec, `MATCH (a {id: $a}), (b {id: $b}) CREATE (a)-[r:${g.type}]->(b) SET r = $p${extra}`, { a: g.a, b: g.b, p, f: from });
  } else {
    const d = conf.derivedTypes;
    const out = rows(exec, "MATCH (b {id: $b})-[r]->(x) WHERE NOT type(r) IN $d RETURN type(r) AS t, properties(r) AS p, x.id AS x", { b: g.b, d });
    const inn = rows(exec, "MATCH (x)-[r]->(b {id: $b}) WHERE NOT type(r) IN $d RETURN type(r) AS t, properties(r) AS p, x.id AS x", { b: g.b, d });
    const move = (rs: Record<string, unknown>[], outward: boolean) => {
      for (const r of rs) {
        const t = String(r.t);
        if (r.x == null || r.x === g.a || !TYPE.test(t)) continue;
        const p = Object.fromEntries(Object.entries(r.p as Record<string, unknown>).filter(([, v]) => v != null));
        rows(exec, outward ? `MATCH (a {id: $a}), (x {id: $x}) CREATE (a)-[r:${t}]->(x) SET r = $p`
                           : `MATCH (a {id: $a}), (x {id: $x}) CREATE (x)-[r:${t}]->(a) SET r = $p`, { a: g.a, x: r.x, p });
      }
    };
    move(out, true);
    move(inn, false);
    rows(exec, "MATCH (b {id: $b}) DETACH DELETE b", { b: g.b });
  }
  for (const t of conf.derivedTypes) rows(exec, `MATCH ()-[r:${t}]->() DELETE r`);
  for (const q of conf.derive) rows(exec, q);
}

/** What the nine checks find on the copy with the guess made real, against the copy as it is. `scratch` makes an
 * empty in-memory Relate graph and gives its exec and a way to free it. */
export function whatIf(copyExec: Exec, part: Dump, files: CheckFile[], conf: GuessConf, g: Pick<Guess, "kind" | "type" | "a" | "b" | "guessId">,
                       ref: string, scratch: () => { exec: Exec; free: () => void }): WhatIf {
  const t0 = performance.now();
  const before = runAll(copyExec, files);
  const s = scratch();
  let diff: ReturnType<typeof compare<Hit>>;
  try {
    for (const b of part.batches) {
      const r = s.exec(b.cypher, b.rows ? { rows: b.rows } : null);
      if (r.error) throw new Error(`guess: ${r.error.split("\n")[0]}`);
    }
    rows(s.exec, "MATCH (x:Guess) DETACH DELETE x");
    apply(s.exec, conf, g);
    diff = compare(s.exec, conf, before, runAll(s.exec, files), ref);
  } finally {
    s.free();
  }
  const { added, gone } = diff;
  const ids = [...new Set([...added, ...gone].flatMap((h) => h.members))];
  const names = new Map(rows(copyExec, "UNWIND $ids AS i MATCH (t:Taxpayer {id: i}) RETURN t.id AS id, t.label AS name", { ids }).map((r) => [r.id as string, r.name as string]));
  const title = new Map(files.map((f) => [f.id, f.title]));
  const show = (h: Hit): Finding => ({ check: h.check, title: title.get(h.check) ?? "", members: h.members, names: h.members.map((m) => names.get(m) ?? m) });
  return { added: added.map(show), gone: gone.map(show), caseFirm: { before: diff.before, after: diff.after }, ms: Math.round(performance.now() - t0) };
}

/** checks/findings.py compare: both sides written as Finding nodes into the throwaway graph, then checks/whatif.cypher
 * says which findings the guess adds and takes away, and how many are on the case firm before and after. */
export function compare<H extends { check: string; members: string[] }>(exec: Exec, conf: GuessConf, before: H[], after: H[], ref: string | null): { added: H[]; gone: H[]; before: number; after: number } {
  const fs: Record<string, unknown>[] = [];
  const hit = new Map<string, H>();
  for (const [side, hs] of [["before", before], ["after", after]] as const) {
    for (const h of hs) {
      const k = [...h.members].sort().join("+");
      const id = `${side}:${h.check}:${k}`;
      if (hit.has(id)) continue;
      hit.set(id, h);
      fs.push({ id, check: h.check, key: k, members: h.members, side, seq: fs.length });
    }
  }
  if (fs.length) rows(exec, conf.whatIfWrite, { fs });
  const r = rows(exec, conf.whatIf, { ref })[0] ?? { added: [], gone: [], before: 0, after: 0 };
  return { added: (r.added as string[]).map((i) => hit.get(i)!), gone: (r.gone as string[]).map((i) => hit.get(i)!),
           before: Number(r.before), after: Number(r.after) };
}

/** The checks in the order Python's checks.run gives them (by check, then value high to low). */
function runAll(exec: Exec, files: CheckFile[]): Hit[] {
  const p = rows(exec, "MATCH (g:GraphMeta) RETURN toString(g.windowFrom) AS f, toString(g.windowTo) AS t, g.floor AS floor")[0];
  const params = { from: String(p.f), to: String(p.t), floor: Number(p.floor), home: "XN" };
  const out: Hit[] = [];
  for (const f of files) for (const r of rows(exec, f.cypher, params)) out.push({ check: f.id, members: r.members as string[], value: Number(r.value) });
  return out;
}

/** The what-if in one plain line (tracelink/guesses.py say). */
export function say(w: WhatIf): string {
  if (!w.added.length && !w.gone.length) return "With this guess the nine checks find the same as without it.";
  const parts = [...w.added.map((h) => `${h.check} would also raise ${h.names.join(" and ")}`),
                 ...w.gone.map((h) => `${h.check} would no longer raise ${h.names.join(" and ")}`)];
  return `With this guess, ${parts.join("; ")}.`;
}

/** Check, store and work out one guess on the copy. Returns the stored guess, or throws Refused. */
export function propose(copyExec: Exec, part: Dump, files: CheckFile[], conf: GuessConf, ref: string, by: string, step: ScriptStep,
                        scratch: () => { exec: Exec; free: () => void }, ruledOut: RuledOut = null): Guess {
  const kind = step.tool === "propose_link" ? "link" : "same";
  const c = checkGuess(copyExec, conf, kind, step.args.a, step.args.b, kind === "link" ? step.args.type : null, step.args.refs, step.args.reason, ruledOut);
  const n = rows(copyExec, "MATCH (g:Guess) RETURN count(g) AS n")[0].n as number;
  const at = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const g = { ...c, guessId: `G-${ref}-${Number(n) + 1}`, case: ref, by, status: "proposed", at };
  const w = whatIf(copyExec, part, files, conf, g, ref, scratch);
  const stored = { ...g, whatIf: JSON.stringify(w), says: say(w) };
  rows(copyExec, "CREATE (x:Guess) SET x = $g", { g: Object.fromEntries(Object.entries(stored).filter(([, v]) => v != null)) });
  return { ...g, whatIf: w, says: stored.says } as Guess;
}

// ---------- suggestions from record linkage (tracelink/guesses.py matches / add_match, step 4zu part 4) ----------

export interface MatchReason { field: string; level: string; weight: number }
export interface MatchRow {
  a: string; b: string; kind: string; aName: string | null; bName: string | null; aWritten: string | null; bWritten: string | null;
  weight: number; probability: number; fields: string[]; levels: string[]; fieldWeights: number[]; evidenceIds: string[];
  aboveCutoff: boolean; reasons: MatchReason[]; start: number; guessId: string | null;
  /** 4zu part 5: the two entries and the records the match rests on; what argues against it; what it would change. */
  refs: string[]; whyNot: string[]; whyNotFrom: string[]; whatIf?: WhatIf | null;
}
export interface Ruled { a: string; b: string; kind: string; aName: string | null; bName: string | null; reason: string | null; at: string | null; case: string | null }
export interface Matches { settings: string; method: string; cutoff: number; default: number; floor: number; rows: MatchRow[]; ruled: Ruled[] }
/** What the caller can work out for a listed match without this module importing anything (tracelink/guesses.py matches):
 *  the why-not lines (relate/review.ts whyNotLines) and the what-if on a throwaway graph (whatIf above). */
export interface MatchCtx { whyNot?: (g: { kind: "same"; type: null; a: string; b: string; aName: string; bName: string }) => [string, string][];
  whatIf?: (g: { kind: "same"; type: null; a: string; b: string; guessId: string }) => WhatIf }

const round2 = (x: number) => Math.round(x * 100) / 100;

/** The officer's cutoff clamped to the run's floor and 30, else the linkage run's own (tracelink/guesses.py cutoff_of). */
export function cutoffOf(run: { cutoff: number; floor: number }, asked: unknown): number {
  const c = typeof asked === "number" ? asked : typeof asked === "string" && asked.trim() !== "" ? Number(asked) : NaN;
  if (!Number.isFinite(c)) return Number(run.cutoff);
  return round2(Math.min(Math.max(c, Number(run.floor)), 30));
}

/** The record-linkage matches in the copy at or above the cutoff, with field reasons and the guess each became. */
export function matches(exec: Exec, conf: GuessConf, cutoff: unknown = null, ctx: MatchCtx = {}, whatIfs: number = conf.matches?.whatIfs ?? 5): Matches | null {
  if (!conf.matches) return null;
  const run = rows(exec, "MATCH (l:LinkageRun) RETURN l.settings AS settings, l.cutoff AS cutoff, l.floor AS floor, l.method AS method LIMIT 1")[0];
  if (!run) return null;
  const c = cutoffOf(run as { cutoff: number; floor: number }, cutoff);
  const stored = new Map(listing(exec).filter((g) => g.kind === "same").map((g) => [[g.a, g.b].sort().join("|"), g]));
  let done = 0;
  const out = rows(exec, conf.matches.query, { cutoff: c }).map((m0) => {
    const m = m0 as unknown as MatchRow;
    const reasons = (m.fields ?? []).map((f, i) => ({ field: f, level: m.levels[i], weight: round2(Number(m.fieldWeights[i])) }));
    const start = round2(Number(m.weight) - reasons.reduce((t, r) => t + r.weight, 0));
    const g = stored.get([m.a, m.b].sort().join("|"));
    const refs = [...new Set([m.a, m.b, ...(m.evidenceIds ?? [])])];
    const got = ctx.whyNot?.({ kind: "same", type: null, a: m.a, b: m.b, aName: m.aWritten || m.aName || m.a, bName: m.bWritten || m.bName || m.b }) ?? [];
    const row: MatchRow = { ...m, reasons, start, guessId: g?.guessId ?? null, refs, whyNot: got.map(([, x]) => x), whyNotFrom: [...new Set(got.map(([n]) => n))] };
    if (g) row.whatIf = g.whatIf ?? null;
    else if (ctx.whatIf && done < whatIfs) { row.whatIf = ctx.whatIf({ kind: "same", type: null, a: m.a, b: m.b, guessId: "listing" }); done++; }
    return row;
  });
  const ruled = conf.matches.ruled ? rows(exec, conf.matches.ruled).map((r) => r as unknown as Ruled) : [];
  return { settings: run.settings as string, method: run.method as string, cutoff: c, default: Number(run.cutoff), floor: Number(run.floor), rows: out, ruled };
}

/** The plain one-line reason stored with a match suggestion (the same template as tracelink/guesses.py match_reason). */
export function matchReason(m: MatchRow, cutoff: number, max: number): string {
  const line = `Record linkage: \u201c${m.aWritten || m.aName}\u201d and \u201c${m.bWritten || m.bName}\u201d, ${m.reasons.map((r) => r.level).join("; ")}. Weight ${Number(m.weight).toFixed(2)}, cutoff ${cutoff.toFixed(2)}.`;
  return line.length <= max ? line : line.slice(0, max - 1) + "\u2026";
}

/** One listed match becomes a suggestion on the copy, with its what-if (tracelink/guesses.py add_match). */
export function addMatch(copyExec: Exec, part: Dump, files: CheckFile[], conf: GuessConf, ref: string, a: string, b: string, cutoff: unknown,
                         scratch: () => { exec: Exec; free: () => void }, ruled: RuledOut = null): Guess {
  const ms = matches(copyExec, conf, cutoff, {}, 0);
  if (!ms) throw new Refused("this case copy has no record linkage");
  const said = ruled?.("same", null, a, b);
  if (said) throw new Refused(said);
  const m = ms.rows.find((r) => (r.a === a && r.b === b) || (r.a === b && r.b === a));
  if (!m) throw new Refused(`${a} and ${b} are not a match at or above the cutoff ${ms.cutoff.toFixed(2)}`);
  if (m.guessId) throw new Refused(`already a suggestion: ${m.guessId}`);
  const refs = m.refs;
  const c = checkGuess(copyExec, conf, "same", m.a, m.b, null, refs, matchReason(m, ms.cutoff, conf.reasonMax), ruled);
  const n = rows(copyExec, "MATCH (g:Guess) RETURN count(g) AS n")[0].n as number;
  const at = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const matchReasons = JSON.stringify({ reasons: m.reasons, start: m.start });
  const g = { ...c, guessId: `G-${ref}-${Number(n) + 1}`, case: ref, by: `${conf.matches!.by} (${ms.settings})`, status: "proposed", at,
              source: "linkage", reasonBy: "template", matchWeight: m.weight, matchCutoff: ms.cutoff, matchSettings: ms.settings, matchReasons };
  const w = whatIf(copyExec, part, files, conf, g, ref, scratch);
  const stored = { ...g, whatIf: JSON.stringify(w), says: say(w) };
  rows(copyExec, "CREATE (x:Guess) SET x = $g", { g: Object.fromEntries(Object.entries(stored).filter(([, v]) => v != null)) });
  return { ...g, matchReasons: JSON.parse(matchReasons), whatIf: w, says: stored.says } as unknown as Guess;
}
