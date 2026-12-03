// For tests/test_case_order.py (4zq): the letter with and without the brief's questions, and the links table's order.
// stdin: {"letters": [{ref, hits, items, due, brief, off}], "tables": [{rows, proof}]}
import { briefAsks, letterBody } from "../src/letter.ts";
import { TABLE_CAP, caseTableOrder } from "../src/tableOrder.ts";
let raw = "";
for await (const c of process.stdin) raw += c;
const inp = JSON.parse(raw);
const letters = (inp.letters ?? []).map((x) => {
  const asks = briefAsks(x.brief);
  const ticked = asks.filter((_, i) => !(x.off ?? []).includes(i));
  return { asks: asks.map((a) => a.question), blocked: asks.filter((a) => a.blocked).map((a) => a.question), body: letterBody(x.ref, x.hits, x.items, x.due, ticked) };
});
const tables = (inp.tables ?? []).map((t) => caseTableOrder(t.rows, new Set(t.proof)).map((e) => e.key));
process.stdout.write(JSON.stringify({ cap: TABLE_CAP, letters, tables }));
