/// <reference lib="webworker" />
/**
 * Relate in the browser: a dedicated worker owns one in-memory Relate (WebAssembly), the way server.py's worker thread
 * owns one read-only connection. It loads data/graph.json, runs the nine checks from data/checks.json and compares
 * its hits with the export's, then answers the Graph page: legend, search, node, expand and the Cypher box.
 *
 * Messages in:  {id, op: "health"|"schema"|"search"|"node"|"expand"|"dealings"|"sources"|"cypher"|
 *                     "copy"|"copyOpen"|"copySeal"|"copyClose"|"guesses"|"propose"|"decide"|"refresh"|"match"|
 *                     "explanations"|"explain"|"writing"|"routes"|"verifyExport", args, base}
 * The review ledger (the officer's decisions) is kept by the page in local storage; it passes the rejections in,
 * and they are carried into the case copy as NOT_SAME / NOT_LINKED links before the agent proposes.
 *
 * A case copy (casecopy.ts) is an in-memory Relate graph of its own in this worker, kept until the page is closed.
 * Messages out: {id, status, body}
 */
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { isWasmTrap } from "@relate/relate-wasm/trap.js";
import * as X from "./explorer";
import * as CC from "./casecopy";
import * as GS from "./guesses";
import * as RV from "./review";
import * as EX from "./explain";
import * as WR from "./writing";
import * as RT from "./routes";
import { checkClose, type CloseBody } from "../closing";
import { sealPart, type LetterState } from "../letterStage";

interface Copy { db: RelateDb; part: X.Dump; info: Record<string, unknown>; seal: Record<string, unknown> | null }
interface Ready {
  exec: X.Exec; explorer: X.Explorer; box: X.CypherBox; health: Record<string, unknown>;
  dump: X.Dump; hits: X.Hit[]; files: X.CheckFile[]; copyQ: CC.CopyQueries | null; copies: Map<string, Copy>;
  guessConf: GS.GuessConf | null; explainConf: EX.ExplainConf | null; explained: Map<string, Record<string, unknown>>;
  writing: WR.WritingConf | null; routeConf: RT.RouteConf | null;
}
let ready: Promise<Ready> | null = null;

async function boot(base: string): Promise<Ready> {
  const t0 = performance.now();
  const [, dump, checks] = await Promise.all([
    init({ module_or_path: wasmUrl }),
    fetch(new URL("graph.json", base)).then((r) => { if (!r.ok) throw new Error(`graph.json: ${r.status}`); return r.json() as Promise<X.Dump>; }),
    fetch(new URL("checks.json", base)).then((r) => { if (!r.ok) throw new Error(`checks.json: ${r.status}`); return r.json() as Promise<{ dataAsAt: string | null; files: X.CheckFile[]; hits: X.Hit[]; copy?: CC.CopyQueries; guess?: GS.GuessConf; explain?: EX.ExplainConf; writing?: WR.WritingConf; routes?: RT.RouteConf }>; }),
  ]);
  let db = new RelateDb();
  const exec: X.Exec = (cy, p) => JSON.parse(db.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope;
  const t1 = performance.now();
  X.load(exec, dump);
  const loadMs = Math.round(performance.now() - t1);
  const t2 = performance.now();
  const hits = X.runChecks(exec, checks.files);
  const checksMs = Math.round(performance.now() - t2);
  // Guard 2: this copy is writable, so a query that changed it gets the graph loaded again, as it was.
  const restore = () => { db.free(); db = new RelateDb(); X.load(exec, dump); };
  const explorer = new X.Explorer(exec, checks.dataAsAt);
  const totals = explorer.schema().totals as { nodes: number; relationships: number };
  const health = {
    mode: "demo", world: "norvale",
    graph: { loadedAt: checks.dataAsAt, commit: null, families: null, engine: "Relate (WebAssembly, in this browser)" },
    relate: { nodes: totals.nodes, relationships: totals.relationships, checks: checks.files.length, checksMs },
    browser: { loadMs, readyMs: Math.round(performance.now() - t0), hits: hits.length, same: X.sameHits(hits, checks.hits) },
    agent: { live: false, model: null, fallbacks: [], tools: [] },
  };
  return { exec, explorer, box: new X.CypherBox(exec, restore), health, dump, hits: checks.hits, files: checks.files,
           copyQ: checks.copy ?? null, copies: new Map(), guessConf: checks.guess ?? null,
           explainConf: checks.explain ?? null, explained: new Map(), writing: checks.writing ?? null,
           routeConf: checks.routes ?? null };
}

const FIRM = /^NV-T-\d{1,6}$/;

function copyStatus(r: Ready, ref: string): X.Answer {
  const c = r.copies.get(ref);
  if (!c) return [200, { ref, state: "none", file: null, inBrowser: true }];
  return [200, { ref, state: c.seal ? "sealed" : "open", file: null, inBrowser: true, ...c.info, ...(c.seal ? { seal: c.seal } : {}) }];
}

function copyOpen(r: Ready, ref: string): X.Answer {
  if (!r.copyQ) return [503, { error: "this build of the site has no case copy" }];
  if (r.copies.has(ref)) return copyStatus(r, ref);
  const t0 = performance.now();
  const sel = CC.select(r.exec, r.copyQ, ref, r.hits);
  const copiedAt = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const part = CC.cut(r.dump, sel, ref, copiedAt);
  const readMs = Math.round(performance.now() - t0);
  const t1 = performance.now();
  const db = new RelateDb();
  const exec: X.Exec = (cy, p) => JSON.parse(db.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope;
  X.load(exec, part);
  const writeMs = Math.round(performance.now() - t1);
  const mine = X.runChecks(exec, r.files).filter((h) => h.members.includes(ref));
  const theirs = r.hits.filter((h) => h.members.includes(ref));
  const links = Number(exec("MATCH ()-[x]->() RETURN count(x) AS n", null).rows[0].n);
  r.copies.set(ref, {
    db, part, seal: null,
    info: {
      source: "demo file", copiedAt, firms: sel.firms, why: sel.why, matchedIn: sel.matchedIn, records: sel.ids.length, links, readMs, writeMs,
      check: { findings: mine.length, same: X.sameHits(mine, theirs), checks: [...new Set(mine.map((h) => h.check))].sort((a, b) => Number(a.slice(1)) - Number(b.slice(1))) },
    },
  });
  return copyStatus(r, ref);
}

async function copySeal(r: Ready, ref: string): Promise<X.Answer> {
  const c = r.copies.get(ref);
  if (!c) return [409, { error: "this case has no copy to seal yet" }];
  if (!c.seal) {
    const text = JSON.stringify({ ...c.part, guesses: GS.listing(copyExec(c)) });
    c.seal = { case: ref, file: null, sha256: null, export: "in this browser", exportSha256: await CC.sha256(text),
               nodes: c.part.nodes, relationships: c.part.relationships,
               sealedAt: new Date().toISOString().replace(/\.\d+Z$/, "Z") };
  }
  return copyStatus(r, ref);
}

/** Close the case (4zv): the same rules as server.py close_case; the outcome goes on the copy's note and into the seal.
 * The page keeps the close line in local storage, as it keeps the ledger. */
async function copyClose(r: Ready, ref: string, body: CloseBody): Promise<X.Answer> {
  const c = r.copies.get(ref);
  if (!c) return [409, { error: "this case has no copy yet" }];
  if (c.seal) return [409, { error: "this case is already closed and sealed" }];
  const open = GS.listing(copyExec(c)).filter((g) => g.status === "proposed");
  let e;
  try { e = checkClose(ref, body, open); } catch (err) { return [400, { error: (err as Error).message, open: open.map((g) => g.guessId) }]; }
  copyExec(c)("MERGE (n:CaseCopy {case: $ref}) SET n.outcome = $o, n.outcomeLabel = $l, n.closeReason = $r, n.closedBy = $by, n.closedAt = $at, n.letterSent = $sent",
              { ref, o: e.outcome, l: e.outcomeLabel, r: e.reason, by: e.officer, at: e.at, sent: e.letterSent });
  const letter = sealPart(body.letter as LetterState | null | undefined);
  if (letter) copyExec(c)("MERGE (n:CaseCopy {case: $ref}) SET n.letterState = $s, n.letterText = $t, n.letterSha = $h", { ref, s: letter.state, t: letter.text ?? null, h: letter.sha ?? null });
  const text = JSON.stringify({ ...c.part, guesses: GS.listing(copyExec(c)), outcome: e, letter });
  c.seal = { case: ref, file: null, sha256: null, export: "in this browser", exportSha256: await CC.sha256(text),
             nodes: c.part.nodes, relationships: c.part.relationships, outcome: e, ...(letter ? { letter } : {}), sealedAt: e.at };
  c.seal.sealSha256 = await CC.sha256(JSON.stringify(c.seal));
  const [st, out] = copyStatus(r, ref);
  return [st, { ...out, closed: e }];
}

const copyExec = (c: Copy): X.Exec => (cy, p) => JSON.parse(c.db.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope;
const scratch = () => {
  const s = new RelateDb();
  return { exec: ((cy, p) => JSON.parse(s.execute(cy, p ? JSON.stringify(p) : null))) as X.Exec, free: () => s.free() };
};

function guessList(r: Ready, ref: string, run?: Record<string, unknown>, cutoff: unknown = null): X.Answer {
  const c = r.copies.get(ref);
  const state = !c ? "none" : c.seal ? "sealed" : "open";
  const wn = r.guessConf?.whyNot ?? { files: [], nothing: "" };
  const shown = c ? RV.whyNotShown(copyExec(c), wn, GS.listing(copyExec(c))) : { guesses: [], queries: {} };
  const guesses = shown.guesses;
  const matches = c && r.guessConf ? GS.matches(copyExec(c), r.guessConf, cutoff, matchCtx(r, c, ref)) : null;
  const ids = [...guesses.flatMap((g) => g.refs), ...(matches?.rows ?? []).flatMap((m) => m.refs)];
  const records = c ? RV.cards(copyExec(c), ids) : {};
  const used = new Set((matches?.rows ?? []).flatMap((m) => m.whyNotFrom));
  const queries = { ...Object.fromEntries(wn.files.filter(([n]) => used.has(n))), ...shown.queries };
  return [200, { ref, copy: state, guesses, records, whyNotQueries: queries, matches, inBrowser: true, agent: { live: false, model: null }, ...(run ? { run } : {}) }];
}

/** 4zu part 5: a listed match's why-not lines and what it would change, worked out on throwaway graphs (no write). */
function matchCtx(r: Ready, c: Copy, ref: string): GS.MatchCtx {
  const conf = r.guessConf!;
  return { whyNot: (g) => RV.whyNotLines(copyExec(c), conf.whyNot, { ...g, guessId: "listing", refs: [], reason: "" }),
           whatIf: (g) => GS.whatIf(copyExec(c), c.part, r.files, conf, g, ref, scratch) };
}

/** One record-linkage match becomes a suggestion on the copy (the same rules as server.py weigh_match; no model). */
function weighMatch(r: Ready, ref: string, body: Record<string, unknown>, rejected: RV.LedgerEntry[]): X.Answer {
  const c = r.copies.get(ref);
  if (!r.guessConf) return [503, { error: "this build of the site has no guesses" }];
  if (!c) return [409, { error: "this case has no copy yet" }];
  if (c.seal) return [409, { error: "this case copy is sealed: nothing more can be added" }];
  if (typeof body.a !== "string" || typeof body.b !== "string") return [400, { error: "send a and b, the two entries' ids" }];
  RV.carry(copyExec(c), r.guessConf.carry, rejected);     // an officer's rejection cuts the match before it is listed
  let g: GS.Guess;
  try { g = GS.addMatch(copyExec(c), c.part, r.files, r.guessConf, ref, body.a, body.b, body.cutoff ?? null, scratch, ruledOut(copyExec(c), r.guessConf)); }
  catch (e) { if (e instanceof GS.Refused) return [409, { error: e.message }]; throw e; }
  const [, list] = guessList(r, ref, undefined, body.cutoff ?? null);
  return [200, { ...list, added: g.guessId }];
}

const ruledOut = (exec: X.Exec, conf: GS.GuessConf): GS.RuledOut => (kind, type, a, b) => {
  const e = RV.ruledOut(exec, conf.ruledOut, kind, type, a, b);
  return e ? RV.refusal(e) : null;
};

/** The officer's decision on one guess: the same rules as server.py decide (records read again from the office graph). */
function decide(r: Ready, ref: string, body: Record<string, unknown>): X.Answer {
  const c = r.copies.get(ref);
  if (!c) return [409, { error: "this case has no copy yet" }];
  if (c.seal) return [409, { error: "this case copy is sealed: nothing more can be decided" }];
  const g = GS.listing(copyExec(c)).find((x) => x.guessId === body.guessId);
  if (!g) return [404, { error: `no guess ${String(body.guessId)} on this case` }];
  let ok: { reason: string; officer: string };
  try { ok = RV.checkDecision(g, String(body.decision ?? ""), String(body.reason ?? ""), (body.seen as string[]) ?? [], (body.officer as string) ?? null); }
  catch (e) { return [400, { error: (e as Error).message }]; }
  const derived = r.guessConf?.derivedTypes ?? [];
  const mine = RV.versions(copyExec(c), g.refs, derived), office = RV.versions(r.exec, g.refs, derived);
  const changed = g.refs.filter((x) => mine[x] !== office[x]).map((id) => ({ id, state: office[id] == null ? "gone" : "changed" }));
  if (changed.length) return [409, { error: "records changed since the copy", changed, note: "The decision waits. Get changes, look at the records again, then decide." }];
  const e = RV.entry(ref, g, body.decision as "accept" | "reject", ok.reason, ok.officer, office);
  RV.mark(copyExec(c), g.guessId, e.decision, e.reason, e.officer, e.at);
  if (r.guessConf) RV.carry(copyExec(c), r.guessConf.carry, [e]);    // a rejection is also a link in this copy
  const [, list] = guessList(r, ref);
  return [200, { ...list, decided: e, ruling: e.decision === "reject" ? RV.ruling(e) : null }];
}

/** "Get changes": the copy cut again from the office graph, its guesses kept. */
function refresh(r: Ready, ref: string): X.Answer {
  const c = r.copies.get(ref);
  if (!c) return [409, { error: "this case has no copy yet" }];
  if (c.seal) return [409, { error: "this case copy is sealed" }];
  const kept = copyExec(c)("MATCH (g:Guess) RETURN properties(g) AS g", null).rows.map((x) => x.g);
  r.copies.delete(ref);
  c.db.free();
  const [st, body] = copyOpen(r, ref);
  if (st !== 200) return [st, body];
  const n = r.copies.get(ref)!;
  for (const g of kept) copyExec(n)("CREATE (x:Guess) SET x = $g", { g });
  return copyStatus(r, ref);
}

/** The scripted guesses for a demo case, through the same rules as the server's (no model in the browser). */
function propose(r: Ready, ref: string, rejected: RV.LedgerEntry[] = []): X.Answer {
  if (!r.guessConf) return [503, { error: "this build of the site has no guesses" }];
  if (r.copies.get(ref)?.seal) return [409, { error: "this case copy is sealed: nothing more can be added" }];
  if (!r.copies.has(ref)) { const [st, body] = copyOpen(r, ref); if (st !== 200) return [st, body]; }
  const c = r.copies.get(ref)!;
  const t0 = performance.now();
  RV.carry(copyExec(c), r.guessConf.carry, rejected);     // the officers' rejections become links in the copy
  const plan = r.guessConf.script.cases[ref] ?? [];
  const made: string[] = [], refused: Record<string, unknown>[] = [];
  for (const step of plan) {
    try { made.push(GS.propose(copyExec(c), c.part, r.files, r.guessConf, ref, r.guessConf.script.by, step, scratch, ruledOut(copyExec(c), r.guessConf)).guessId); }
    catch (e) {
      if (!(e instanceof GS.Refused)) throw e;
      refused.push({ kind: step.tool === "propose_link" ? "link" : "same", type: step.args.type ?? null, a: step.args.a, b: step.args.b, error: e.message });
    }
  }
  const summary = plan.length ? `${made.length} scripted suggestion${made.length === 1 ? "" : "s"} for this demo case.`
                              : "No scripted suggestions for this case. With a model key the agent looks for its own.";
  return guessList(r, ref, { ref, mode: "scripted", model: null, summary, made, refused, seconds: Math.round(performance.now() - t0) / 1000 });
}

/** The scripted explanations of a case, each tested on its own throwaway in-memory copy of the case copy. */
function explain(r: Ready, ref: string, run: boolean): X.Answer {
  if (!run) return [200, r.explained.get(ref) ?? { ref, state: "none", agent: { live: false, model: null }, inBrowser: true }];
  if (!r.explainConf || !r.guessConf) return [503, { error: "this build of the site has no explanations" }];
  if (!r.copies.has(ref)) { const [st, body] = copyOpen(r, ref); if (st !== 200) return [st, body]; }
  const c = r.copies.get(ref)!;
  const res = EX.explain(c.part, r.files, r.explainConf, r.guessConf, ref, scratch, GS.apply, GS.compare);
  const out = { ref, state: "done", inBrowser: true, ...res };
  r.explained.set(ref, out);
  return [200, out];
}

async function answer(r: Ready, op: string, a: unknown[]): Promise<X.Answer> {
  if (op === "explanations" || op === "explain") {
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "explanations are for one firm, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    return explain(r, ref, op === "explain");
  }
  if (op === "guesses" || op === "propose" || op === "decide" || op === "refresh" || op === "match") {
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "guesses are for one firm, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    if (op === "decide") return decide(r, ref, (a[1] ?? {}) as Record<string, unknown>);
    if (op === "refresh") return refresh(r, ref);
    if (op === "match") return weighMatch(r, ref, (a[1] ?? {}) as Record<string, unknown>, (a[2] ?? []) as RV.LedgerEntry[]);
    if (op === "guesses") {
      const c = r.copies.get(ref);
      if (c && !c.seal && r.guessConf) RV.carry(copyExec(c), r.guessConf.carry, (a[2] ?? []) as RV.LedgerEntry[]);
      return guessList(r, ref, undefined, a[1] ?? null);
    }
    return propose(r, ref, (a[1] ?? []) as RV.LedgerEntry[]);
  }
  if (op === "copy" || op === "copyOpen" || op === "copySeal" || op === "copyClose") {
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "case copies are for one firm, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    if (op === "copy") return copyStatus(r, ref);
    if (op === "copyOpen") return copyOpen(r, ref);
    if (op === "copyClose") return copyClose(r, ref, (a[1] ?? {}) as CloseBody);
    return copySeal(r, ref);
  }
  if (op === "verifyExport") {   // sh1 part 9: a shipped sealed export, loaded into a throwaway Relate graph of its own
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "case references here are firms, NV-T-nnn" }];
    let part: X.Dump;
    try { part = JSON.parse(String(a[1] ?? "")) as X.Dump; } catch { return [200, { error: "the plain export is not JSON" }]; }
    const vdb = new RelateDb();
    try {
      const vexec: X.Exec = (cy, p) => JSON.parse(vdb.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope;
      try { X.load(vexec, part); } catch (e) { return [200, { error: `it does not load into Relate (${(e as Error).message})` }]; }
      return [200, { hits: X.runChecks(vexec, r.files).filter((h) => h.members.includes(ref)) }];
    } finally { vdb.free(); }
  }
  if (op === "routes") {      // 4zy: how a record is linked to the case firm, asked of Relate on the case copy
    const ref = String(a[0] ?? ""), from = String(a[1] ?? ""), to = String(a[2] || ref);
    if (!FIRM.test(ref)) return [400, { error: "case references here are firms, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    if (!/^[A-Za-z0-9:._-]{1,120}$/.test(from) || !/^[A-Za-z0-9:._-]{1,120}$/.test(to)) return [400, { error: "from (and to, if given) must be record ids" }];
    if (!r.routeConf) return [503, { error: "this build of the site has no routes" }];
    if (!r.copies.has(ref)) { const [st, body] = copyOpen(r, ref); if (st !== 200) return [st, body]; }
    const t0 = performance.now();
    const out = RT.routes(copyExec(r.copies.get(ref)!), r.routeConf, from, to, ref);
    return [200, { ...out, ms: Math.round(performance.now() - t0), store: "case copy" }];
  }
  if (op === "writing") {     // 4zs: the brief's wording, checked on a throwaway Relate graph of its own
    if (!r.writing) return [503, { error: "this site was built without the writing rules" }];
    const wdb = new RelateDb();
    try {
      return WR.check((cy, p) => JSON.parse(wdb.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope, r.writing,
                      (a[0] ?? []) as WR.WritingText[]);
    } finally { wdb.free(); }
  }
  if (op === "health") {
    let total = 0, sealed = 0;
    for (const c of r.copies.values()) { total++; if (c.seal) sealed++; }
    return [200, { ...r.health, caseFiles: { total, sealed } }];
  }
  if (op === "cypher") return r.box.answer(a[0]);
  let body: Record<string, unknown> | null;
  if (op === "schema") body = r.explorer.schema();
  else if (op === "search") body = r.explorer.search(a[0], a[1]);
  else if (op === "node") body = r.explorer.node(a[0]);
  else if (op === "dealings") body = r.explorer.dealings(a[0]);
  else if (op === "sources") body = r.explorer.sources(a[0]);
  else if (op === "expand") body = r.explorer.expand(a[0], a[1], a[2], a[3] ?? "both", a[4]);
  else return [404, { error: "no such route" }];
  return body ? [200, body] : [404, { error: "no such node" }];
}

self.onmessage = async (ev: MessageEvent<{ id: number; op: string; args: unknown[]; base: string }>) => {
  const { id, op, args, base } = ev.data;
  try {
    ready ??= boot(base);
    const [status, body] = await answer(await ready, op, args ?? []);
    self.postMessage({ id, status, body });
  } catch (e) {
    if (e instanceof X.BadRequest) { self.postMessage({ id, status: 400, body: { error: e.message } }); return; }
    const trap = isWasmTrap(e);
    self.postMessage({ id, status: 503, body: { error: trap ? "Relate stopped in this browser; reload the page." : String((e as Error)?.message ?? e), trap } });
    if (trap) self.close();
    else if (op === "health") ready = null;   // a failed start may be tried again
  }
};
