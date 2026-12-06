// For tests/test_case_order.py, tests/test_letter.py and tests/test_writing_rules.py: the information request built
// from a brief (4zv letter stage: six parts, the four sign-off checks), and the links table's order (4zq).
// stdin: {"letters": [{ref, firm, brief, hits, off, guesses}], "tables": [{rows, proof}]}
import { briefAsks } from "../src/letter.ts";
import { buildLetter, letterText, signOffChecks } from "../src/letterStage.ts";
import { TABLE_CAP, caseTableOrder } from "../src/tableOrder.ts";
let raw = "";
for await (const c of process.stdin) raw += c;
const inp = JSON.parse(raw);
const letters = (inp.letters ?? []).map((x) => {
  const asks = briefAsks(x.brief);
  const ticked = asks.filter((_, i) => !(x.off ?? []).includes(i));
  const d = x.brief ? buildLetter(x.ref, x.firm ?? x.ref, x.brief, x.hits ?? [], ticked) : null;
  if (d && x.edit) Object.assign(d, x.edit);
  return { asks: asks.map((a) => a.question), blocked: asks.filter((a) => a.blocked).map((a) => a.question),
           text: d ? letterText(d) : null, draft: d, checks: signOffChecks(d, x.brief ?? null, x.guesses ?? []) };
});
const tables = (inp.tables ?? []).map((t) => caseTableOrder(t.rows, new Set(t.proof)).map((e) => e.key));
process.stdout.write(JSON.stringify({ cap: TABLE_CAP, letters, tables }));
