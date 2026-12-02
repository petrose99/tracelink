# Tracelink

A worklist for tax officers: links that firms didn't declare, found in records the tax office already holds, on Relate.

> Work in progress. The full README (use case, setup, screenshots) comes with the submission.

## Open the store with the relate CLI

`data/demo.rl` is a single-file Relate store of Norvale, a made-up country: 68 firms with their directors, addresses,
bank accounts, customs entries, invoices, payments and tax returns. Open it read-only with the
[relate CLI](https://github.com/relatedb/relate#install) and ask who directs more than one firm:

```bash
relate --read-only -d data/demo.rl "MATCH (p:Person)-[:DIRECTS]->(t:Taxpayer) WITH p, collect(t.label) AS firms WHERE size(firms) > 1 RETURN p.label AS director, firms ORDER BY director"
```

Four directors come back, among them Rosa Lima (Elm Minerals and Zephyr Pharma). Check R4 asks the next question:
do two such firms trade with each other and leave the link off their income tax returns?

The nine checks are plain Cypher files in `checks/` (`R1.cypher` to `R9.cypher`). On each case page in the app,
**Show the Cypher** shows the check behind a finding with its parameters, and **Run it in the Cypher box** runs the
same query, narrowed to that finding, on the Graph page.

## The no-install demo: Relate in the browser

`python -m tracelink.site` builds `site/`, plain files for any static host. There Relate runs in the visitor's
browser, compiled to WebAssembly (`@relate/relate-wasm`). That build keeps data in memory and cannot open a `.rl`
file, so the builder writes the store as a load script (`data/graph.json`). The page loads it into Relate in a Web
Worker, runs the nine `checks/R*.cypher` files there and checks its hits against the worklist's. The header then
reads "Relate in your browser · 1,389 nodes · 1,619 links · 9 checks in N ms". The Graph page's search, expand and
Cypher box run on that copy. It is writable, so the box keeps the word filter, and a query that changes anything is
refused and the graph is loaded again. The case brief there is the offline one; the live agent needs `python server.py`.

```sh
(cd web && npm ci && npm run build)
python -m tracelink.site                        # -> site/
python -m http.server -d site 8090              # http://127.0.0.1:8090
```

`tests/test_static_site.py` runs the browser code under Node on the same WebAssembly engine and compares its answers
(checks, search, node, expand, every Cypher example) with the Python server's.
