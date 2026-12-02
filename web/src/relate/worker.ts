/// <reference lib="webworker" />
/**
 * Relate in the browser: a dedicated worker owns one in-memory Relate (WebAssembly), the way server.py's worker thread
 * owns one read-only connection. It loads data/graph.json, runs the nine checks from data/checks.json and compares
 * its hits with the export's, then answers the Graph page: legend, search, node, expand and the Cypher box.
 *
 * Messages in:  {id, op: "health"|"schema"|"search"|"node"|"expand"|"dealings"|"sources"|"cypher", args, base}
 * Messages out: {id, status, body}
 */
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { isWasmTrap } from "@relate/relate-wasm/trap.js";
import * as X from "./explorer";

interface Ready { exec: X.Exec; explorer: X.Explorer; box: X.CypherBox; health: Record<string, unknown> }
let ready: Promise<Ready> | null = null;

async function boot(base: string): Promise<Ready> {
  const t0 = performance.now();
  const [, dump, checks] = await Promise.all([
    init({ module_or_path: wasmUrl }),
    fetch(new URL("graph.json", base)).then((r) => { if (!r.ok) throw new Error(`graph.json: ${r.status}`); return r.json() as Promise<X.Dump>; }),
    fetch(new URL("checks.json", base)).then((r) => { if (!r.ok) throw new Error(`checks.json: ${r.status}`); return r.json() as Promise<{ dataAsAt: string | null; files: X.CheckFile[]; hits: X.Hit[] }>; }),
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
  return { exec, explorer, box: new X.CypherBox(exec, restore), health };
}

function answer(r: Ready, op: string, a: unknown[]): X.Answer {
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
    const [status, body] = answer(await ready, op, args ?? []);
    self.postMessage({ id, status, body });
  } catch (e) {
    if (e instanceof X.BadRequest) { self.postMessage({ id, status: 400, body: { error: e.message } }); return; }
    const trap = isWasmTrap(e);
    self.postMessage({ id, status: 503, body: { error: trap ? "Relate stopped in this browser; reload the page." : String((e as Error)?.message ?? e), trap } });
    if (trap) self.close();
    else if (op === "health") ready = null;   // a failed start may be tried again
  }
};
