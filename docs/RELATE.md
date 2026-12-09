# How Tracelink uses Relate

## Relate features used

- Single-file stores: `data/demo.rl` stands in for the office store in the demo (a Relate file for convenience; in an office it is a graph server). Opened read-only for the app, the agent and the MCP server: Relate refuses writes.
- A Relate file per case (`cases/<ref>.rl`), copied from the office store, one writer thread each, sealed by fingerprint. This is Relate's main job here: each case gets its own file, pulled from the office's records.
- Routes on the case file: "How is this linked to Elm Minerals?" asks Relate for the `SHORTEST 60` chains of up to 4 record links (`tracelink/routes.cypher`), and Tracelink reads them as at most 3 routes of numbered steps, each with its records and who wrote them. A route through a clearing agent or a shared address is counted, not drawn. Each line under "Why these firms are linked" and each Brief me line that names another party has "See the route", a link of the form `#/case/NV-T-047?route=NV-T-048`; "Follow the money" keeps only the payments that run one way, and each payment row lights its line on the drawing.
- Relate's ontology feature (`db.ontology.set` and `apply`): the model is stored in `data/demo.rl` and each case file, and Relate refuses writes that break it.
- A closed case anyone can check again: `python -m tracelink.verify_case` reruns the same checks on the sealed file.
- Sealed cases that re-check themselves: one Cypher over the office store (`review/amended.cypher`) finds the amendments touching any sealed case; each touched case reruns its checks on an in-memory copy with the change applied.
- Throwaway in-memory Relate graphs (`:memory:`, and `new RelateDb()` in the browser) to test what an agent's guess would change.
- Cypher for the nine checks (`checks/R*.cypher`), including `CALL {}` subqueries and `shortestPath`.
- The checks' findings as `Finding` nodes linked to their firms and records; `checks/worklist.cypher` groups them into cases and sets the queue order. `checks/recheck.cypher` compares a sealed case file's result with the checks run again.
- An officer's rejection as a link between the two records (`NOT_SAME`, `NOT_LINKED`) in one review file, `cases/review.rl`, carried into each case copy; `review/ruled-out.cypher` is the rule that stops the agent proposing it again.
- What argues against a guess as one Cypher file per reason in `review/why-not/`, run on the case copy by the server and the browser; "Show the Cypher" under the lines shows the files they came from.
- The amounts a brief line's cited records show (payments, customs values, invoices, unpaid tax, their totals) from one query, `agent/facts.cypher`; a stated amount must match one of them. "Show the Cypher" under the claims count shows it.
- A full-text index with fuzzy and prefix terms (`db.index.fulltext.queryNodes`) for names as each source writes them.
- Relate's MCP server (`relate serve --mcp`) next to Tracelink's own.
- Relate's WebAssembly build: the no-install demo runs the same checks, search and Cypher box in the browser.

## Open the store with the relate CLI

`data/demo.rl` is a single-file Relate store of Norvale, a made-up country: 75 firms with their directors, addresses,
bank accounts, customs entries, invoices, payments and tax returns. Open it read-only with the
[relate CLI](https://github.com/relatedb/relate#install) and ask who directs more than one firm:

```bash
relate --read-only -d data/demo.rl "MATCH (p:Person)-[:DIRECTS]->(t:Taxpayer) WITH p, collect(t.label) AS firms WHERE size(firms) > 1 RETURN p.label AS director, firms ORDER BY director"
```

Five directors come back, among them Rosa Lima (Elm Minerals and Zephyr Pharma). Check R4 asks the next question:
do two such firms trade with each other and leave the link off their income tax returns?

The nine checks are plain Cypher files in `checks/` (`R1.cypher` to `R9.cypher`). On each case page in the app,
**Show the Cypher** shows the check behind a finding with its parameters, and **Run it in the Cypher box** runs the
same query, narrowed to that finding, on the Graph page.

## The no-install demo: Relate in the browser

`python -m tracelink.site` builds `site/`, plain files for any static host. There Relate runs in the visitor's
browser, compiled to WebAssembly (`@relate/relate-wasm`). That build keeps data in memory and cannot open a `.rl`
file, so the builder writes the store as a load script (`data/graph.json`). The page loads it into Relate in a Web
Worker, runs the nine `checks/R*.cypher` files there and checks its hits against the worklist's. The header then
reads "Office records: 1,745 · 1,993 links · 9 checks in N ms (demo file) · Relate in your browser: N case files". The Graph page's search, expand and
Cypher box run on that copy. It is writable, so the box keeps the word filter, and a query that changes anything is
refused and the graph is loaded again. The case brief there is the offline one; the live agent needs `python server.py`.

The builder also runs the demo setup on a throwaway folder and ships its result read-only: NV-T-047 + NV-T-048
closed and back ("No longer holds") and NV-T-067 closed ("Still holds"), each with its sealed plain export and seal in
`data/demo/`. There "Check this case again" checks that export in the browser: its fingerprint against the seal's, then
the nine checks on it against the officer's result. The Relate file itself is checked by `python -m tracelink.verify_case`.
The open case with a change waiting needs the server, and so do a case's two parts, Prepare and Decide: the demo
opens every case at the decision and says so on the case page.

```sh
(cd web && npm ci && npm run build)
python -m tracelink.site                        # -> site/
python -m http.server -d site 8090              # http://127.0.0.1:8090
```

`tests/test_static_site.py` runs the browser code under Node on the same WebAssembly engine and compares its answers
(checks, search, node, expand, every Cypher example) with the Python server's.

## The model

Every store Tracelink writes follows one model: 18 record types (firms, people, parties abroad, agents,
addresses, bank accounts, customs entries, invoices, payments, three kinds of return, ledger entries, the
linkage layer and amendments) and 23 link types. A script builds the seed-7 world, reads back every type, field,
value type and code value the code wrote, and writes `model/tracelink.ttl` (OWL), `model/tracelink.shapes.ttl`
(SHACL) and [MODEL.md](MODEL.md), which lists them in plain words. The files are never edited by hand,
and a test fails when the code writes or names a type they lack.

The same model goes into `data/demo.rl` and every case file as Relate's own ontology document, so Relate itself
refuses a write that breaks a type, and the seal records the model version
([what Relate enforces](MODEL.md#what-relate-enforces)).

```bash
python -m tracelink.model --validate examples/case-file/NV-T-047/NV-T-047.rl   # check a case file against it
python -m tracelink.ontology --get examples/case-file/NV-T-047/NV-T-047.rl     # the model version Relate keeps in it
```
