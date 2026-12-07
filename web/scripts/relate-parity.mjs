// Runs the in-browser explorer (src/relate/explorer.ts) under Node on Relate's WebAssembly build, for the parity test.
//   node --experimental-strip-types scripts/relate-parity.mjs <graph.json> <checks.json> <requests.json>
// requests: [{op: "schema"|"search"|"node"|"expand"|"cypher"|"checks"|"casecopy", args: [...]}] -> prints [{status, body}] as JSON.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const pkg = path.join(here, "..", "node_modules", "@relate", "relate-wasm");
const { initSync, RelateDb } = await import(path.join(pkg, "relate.js"));
const X = await import(path.join(here, "..", "src", "relate", "explorer.ts"));
const CC = await import(path.join(here, "..", "src", "relate", "casecopy.ts"));
const GS = await import(path.join(here, "..", "src", "relate", "guesses.ts"));
const RV = await import(path.join(here, "..", "src", "relate", "review.ts"));
const EX = await import(path.join(here, "..", "src", "relate", "explain.ts"));
const WR = await import(path.join(here, "..", "src", "relate", "writing.ts"));
const RT = await import(path.join(here, "..", "src", "relate", "routes.ts"));
initSync({ module: fs.readFileSync(path.join(pkg, "relate_bg.wasm")) });

const [graphFile, checksFile, reqFile] = process.argv.slice(2);
const dump = JSON.parse(fs.readFileSync(graphFile, "utf8"));
const checks = JSON.parse(fs.readFileSync(checksFile, "utf8"));
let db;
const exec = (cy, p) => JSON.parse(db.execute(cy, p ? JSON.stringify(p) : null));
const fresh = () => { db?.free(); db = new RelateDb(); X.load(exec, dump); };
fresh();
const ex = new X.Explorer(exec, checks.dataAsAt ?? null);
const box = new X.CypherBox(exec, fresh);
const out = [];
for (const { op, args } of JSON.parse(fs.readFileSync(reqFile, "utf8"))) {
  try {
    if (op === "cypher") { const [status, body] = box.answer(args[0]); delete body.ms; out.push({ status, body }); continue; }
    if (op === "run") { const [status, body] = box.run(args[0]); delete body.ms; const n = exec("MATCH (n) RETURN count(n) AS n", null).rows[0].n; out.push({ status, body: { ...body, nodesAfter: n } }); continue; }
    if (op === "writing") {
      const wdb = new RelateDb();
      try {
        const [status, body] = WR.check((cy, p) => JSON.parse(wdb.execute(cy, p ? JSON.stringify(p) : null)), checks.writing, args[0]);
        out.push({ status, body });
      } finally { wdb.free(); }
      continue;
    }
    if (op === "routes") {     // 4zy: [ref, from, to?] on the case copy, as the worker answers it
      const [ref, from, to] = args;
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      const cdb = new RelateDb();
      const cx = (cy, p) => JSON.parse(cdb.execute(cy, p ? JSON.stringify(p) : null));
      X.load(cx, part);
      try { out.push({ status: 200, body: RT.routes(cx, checks.routes, from, to || ref, ref) }); } finally { cdb.free(); }
      continue;
    }
    if (op === "casecopy") {
      const ref = args[0];
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      const cdb = new RelateDb();
      const cx = (cy, p) => JSON.parse(cdb.execute(cy, p ? JSON.stringify(p) : null));
      X.load(cx, part);
      const hits = X.runChecks(cx, checks.files).filter((h) => h.members.includes(ref));
      const pulled = cx("MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN n.id AS id ORDER BY id", null).rows.map((r) => r.id);
      const n = cx("MATCH (n) RETURN count(n) AS n", null).rows[0].n, m = cx("MATCH ()-[r]->() RETURN count(r) AS n", null).rows[0].n;
      cdb.free();
      out.push({ status: 200, body: { ...sel, hits, pulled, nodes: n, relationships: m } });
      continue;
    }
    if (op === "guesses") {
      const ref = args[0];
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      const cdb = new RelateDb();
      const cx = (cy, p) => JSON.parse(cdb.execute(cy, p ? JSON.stringify(p) : null));
      X.load(cx, part);
      const scratch = () => { const s = new RelateDb(); return { exec: (cy, p) => JSON.parse(s.execute(cy, p ? JSON.stringify(p) : null)), free: () => s.free() }; };
      const made = [], refused = [];
      RV.carry(cx, checks.guess.carry, args[2] ?? []);     // rejections as links in the copy (worker.ts propose)
      const ruledOut = (k, t, a, b) => { const e = RV.ruledOut(cx, checks.guess.ruledOut, k, t, a, b); return e ? RV.refusal(e) : null; };
      for (const step of [...(checks.guess.script.cases[ref] ?? []), ...(args[1] ?? [])]) {
        try { made.push(GS.propose(cx, part, checks.files, checks.guess, ref, checks.guess.script.by, step, scratch, ruledOut)); }
        catch (e) { if (e instanceof GS.Refused) refused.push(e.message); else throw e; }
      }
      const listed = GS.listing(cx).map((g) => ({ ...g, whyNot: RV.whyNot(cx, checks.guess.whyNot, g), records: Object.keys(RV.cards(cx, g.refs)) }));
      const hitsAfter = X.runChecks(cx, checks.files).filter((h) => h.members.includes(ref));
      cdb.free();
      out.push({ status: 200, body: { made: listed, refused, hitsAfter } });
      continue;
    }
    if (op === "matches") {     // 4zu part 4: [ref, cutoff, [[a, b], ...] to weigh]
      const ref = args[0];
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      const cdb = new RelateDb();
      const cx = (cy, p) => JSON.parse(cdb.execute(cy, p ? JSON.stringify(p) : null));
      X.load(cx, part);
      const scratch = () => { const s = new RelateDb(); return { exec: (cy, p) => JSON.parse(s.execute(cy, p ? JSON.stringify(p) : null)), free: () => s.free() }; };
      const ctx = { whyNot: (g) => RV.whyNotLines(cx, checks.guess.whyNot, { ...g, guessId: "listing", refs: [], reason: "" }),
                    whatIf: (g) => GS.whatIf(cx, part, checks.files, checks.guess, g, ref, scratch) };
      const ruledOut = (kind, type, a, b) => { const e = RV.ruledOut(cx, checks.guess.ruledOut, kind, type, a, b); return e ? RV.refusal(e) : null; };
      if (args[3]) RV.carry(cx, checks.guess.carry, args[3]);
      const before = GS.matches(cx, checks.guess, args[1] ?? null, ctx);
      const made = [], refused = [];
      for (const [a, b] of args[2] ?? []) {
        try { made.push(GS.addMatch(cx, part, checks.files, checks.guess, ref, a, b, args[1] ?? null, scratch, ruledOut)); }
        catch (e) { if (e instanceof GS.Refused) refused.push(e.message); else throw e; }
      }
      const after = GS.matches(cx, checks.guess, args[1] ?? null, ctx);
      cdb.free();
      out.push({ status: 200, body: { before, after, made, refused } });
      continue;
    }
    if (op === "explain") {
      const ref = args[0];
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      let live = 0;
      const scratch = () => { const s = new RelateDb(); live++; return { exec: (cy, p) => JSON.parse(s.execute(cy, p ? JSON.stringify(p) : null)), free: () => { s.free(); live--; } }; };
      const res = EX.explain(part, checks.files, checks.explain, checks.guess, ref, scratch, GS.apply, GS.compare);
      out.push({ status: 200, body: { ...res, live } });
      continue;
    }
    if (op === "checks") { const hits = X.runChecks(exec, checks.files); out.push({ status: 200, body: { hits, same: X.sameHits(hits, checks.hits) } }); continue; }
    const body = op === "schema" ? ex.schema() : ex[op](...args);
    out.push(body ? { status: 200, body } : { status: 404, body: { error: "no such node" } });
  } catch (e) {
    out.push(e instanceof X.BadRequest ? { status: 400, body: { error: e.message } } : { status: 500, body: { error: String(e) } });
  }
}
process.stdout.write(JSON.stringify(out));
