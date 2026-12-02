/// <reference lib="webworker" />
/**
 * Relate in the browser: a dedicated worker owns one in-memory Relate (WebAssembly), the way server.py's worker thread
 * owns one read-only connection. It loads data/graph.json, runs the nine checks from data/checks.json and compares
 * its hits with the export's, then answers the Graph page: legend, search, node, expand and the Cypher box.
 *
 * Messages in:  {id, op: "health"|"schema"|"search"|"node"|"expand"|"dealings"|"sources"|"cypher"|
 *                     "copy"|"copyOpen"|"copySeal"|"guesses"|"propose", args, base}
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

interface Copy { db: RelateDb; part: X.Dump; info: Record<string, unknown>; seal: Record<string, unknown> | null }
interface Ready {
  exec: X.Exec; explorer: X.Explorer; box: X.CypherBox; health: Record<string, unknown>;
  dump: X.Dump; hits: X.Hit[]; files: X.CheckFile[]; copyQ: CC.CopyQueries | null; copies: Map<string, Copy>;
  guessConf: GS.GuessConf | null;
}
let ready: Promise<Ready> | null = null;

async function boot(base: string): Promise<Ready> {
  const t0 = performance.now();
  const [, dump, checks] = await Promise.all([
    init({ module_or_path: wasmUrl }),
    fetch(new URL("graph.json", base)).then((r) => { if (!r.ok) throw new Error(`graph.json: ${r.status}`); return r.json() as Promise<X.Dump>; }),
    fetch(new URL("checks.json", base)).then((r) => { if (!r.ok) throw new Error(`checks.json: ${r.status}`); return r.json() as Promise<{ dataAsAt: string | null; files: X.CheckFile[]; hits: X.Hit[]; copy?: CC.CopyQueries; guess?: GS.GuessConf }>; }),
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
           copyQ: checks.copy ?? null, copies: new Map(), guessConf: checks.guess ?? null };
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
      source: "demo file", copiedAt, firms: sel.firms, why: sel.why, records: sel.ids.length, links, readMs, writeMs,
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

const copyExec = (c: Copy): X.Exec => (cy, p) => JSON.parse(c.db.execute(cy, p ? JSON.stringify(p) : null)) as X.Envelope;
const scratch = () => {
  const s = new RelateDb();
  return { exec: ((cy, p) => JSON.parse(s.execute(cy, p ? JSON.stringify(p) : null))) as X.Exec, free: () => s.free() };
};

function guessList(r: Ready, ref: string, run?: Record<string, unknown>): X.Answer {
  const c = r.copies.get(ref);
  const state = !c ? "none" : c.seal ? "sealed" : "open";
  const guesses = c ? GS.listing(copyExec(c)) : [];
  return [200, { ref, copy: state, guesses, inBrowser: true, agent: { live: false, model: null }, ...(run ? { run } : {}) }];
}

/** The scripted guesses for a demo case, through the same rules as the server's (no model in the browser). */
function propose(r: Ready, ref: string): X.Answer {
  if (!r.guessConf) return [503, { error: "this build of the site has no guesses" }];
  if (r.copies.get(ref)?.seal) return [409, { error: "this case copy is sealed: nothing more can be added" }];
  if (!r.copies.has(ref)) { const [st, body] = copyOpen(r, ref); if (st !== 200) return [st, body]; }
  const c = r.copies.get(ref)!;
  const t0 = performance.now();
  const plan = r.guessConf.script.cases[ref] ?? [];
  const made: string[] = [], refused: Record<string, unknown>[] = [];
  for (const step of plan) {
    try { made.push(GS.propose(copyExec(c), c.part, r.files, r.guessConf, ref, r.guessConf.script.by, step, scratch).guessId); }
    catch (e) {
      if (!(e instanceof GS.Refused)) throw e;
      refused.push({ kind: step.tool === "propose_link" ? "link" : "same", type: step.args.type ?? null, a: step.args.a, b: step.args.b, error: e.message });
    }
  }
  const summary = plan.length ? `${made.length} scripted suggestion${made.length === 1 ? "" : "s"} for this demo case.`
                              : "No scripted suggestions for this case. With a model key the agent looks for its own.";
  return guessList(r, ref, { ref, mode: "scripted", model: null, summary, made, refused, seconds: Math.round(performance.now() - t0) / 1000 });
}

async function answer(r: Ready, op: string, a: unknown[]): Promise<X.Answer> {
  if (op === "guesses" || op === "propose") {
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "guesses are for one firm, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    return op === "guesses" ? guessList(r, ref) : propose(r, ref);
  }
  if (op === "copy" || op === "copyOpen" || op === "copySeal") {
    const ref = String(a[0] ?? "");
    if (!FIRM.test(ref)) return [400, { error: "case copies are for one firm, NV-T-nnn" }];
    if (!r.explorer.node(ref)) return [404, { error: "no such case" }];
    if (op === "copy") return copyStatus(r, ref);
    if (op === "copyOpen") return copyOpen(r, ref);
    return copySeal(r, ref);
  }
  if (op === "health") return [200, r.health];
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
