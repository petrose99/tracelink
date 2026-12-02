// Prints linkLines() for each case file given on stdin (JSON {ref: hits}), for tests/test_finish_pass.py.
import { linkLines } from "../src/linkLines.ts";
let raw = "";
for await (const c of process.stdin) raw += c;
const cases = JSON.parse(raw);
const out = {};
for (const [ref, hits] of Object.entries(cases)) out[ref] = hits.map((h) => ({ id: h.id, lines: linkLines(h.refs) }));
process.stdout.write(JSON.stringify(out));
