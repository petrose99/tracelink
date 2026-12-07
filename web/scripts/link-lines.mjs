// Prints linkLines() for each case file given on stdin (JSON {ref: hits}), for tests/test_finish_pass.py.
import { linkLines } from "../src/linkLines.ts";
let raw = "";
for await (const c of process.stdin) raw += c;
const cases = JSON.parse(raw);
const out = {};
// Each case is its hits, or { hits, names } (fx1: parties read by the names the drawing shows).
for (const [ref, c] of Object.entries(cases)) {
  const [hits, names] = Array.isArray(c) ? [c, {}] : [c.hits, c.names ?? {}];
  out[ref] = hits.map((h) => ({ id: h.id, lines: linkLines(h.refs, names) }));
}
process.stdout.write(JSON.stringify(out));
