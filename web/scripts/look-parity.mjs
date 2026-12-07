// The letter's steps in the browser (web/src/letterStage.ts letterAct), for tests/test_letter.py to compare with
// tracelink/letter.py act. stdin: {"ref", "guesses", "steps": [body, ...]}; stdout: [{state, line} | {error}].
import { readFileSync } from "node:fs";
import { letterAct, sealPart } from "../src/letterStage.ts";

const inp = JSON.parse(readFileSync(0, "utf8"));
let cur = { state: "draft" };
const out = [];
for (const body of inp.steps) {
  try {
    const [st, e] = await letterAct(inp.ref, cur, body, inp.guesses ?? []);
    cur = st;
    out.push({ state: st, line: e.line, seal: sealPart(st)?.line ?? null });
  } catch (err) {
    out.push({ error: err.message });
  }
}
process.stdout.write(JSON.stringify(out));
