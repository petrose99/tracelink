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
