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
    if (op === "casecopy") {
      const ref = args[0];
      const sel = CC.select(exec, checks.copy, ref, checks.hits);
      const part = CC.cut(dump, sel, ref, "2026-01-01T00:00:00Z");
      const cdb = new RelateDb();
      const cx = (cy, p) => JSON.parse(cdb.execute(cy, p ? JSON.stringify(p) : null));
      X.load(cx, part);
      const hits = X.runChecks(cx, checks.files).filter((h) => h.members.includes(ref));
      const n = cx("MATCH (n) RETURN count(n) AS n", null).rows[0].n, m = cx("MATCH ()-[r]->() RETURN count(r) AS n", null).rows[0].n;
      cdb.free();
      out.push({ status: 200, body: { ...sel, hits, nodes: n, relationships: m } });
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
