# The office store and the case file

```
 Office store (graph server)          Relate (a file per case)           Officer
 every record, whole economy   ──▶    the case copy: the firm and  ──▶   opens the records,
 the nine checks build the            what links to it; checks re-run,   decides on an
 worklist                             sealed when the case closes        information request
```

A revenue office keeps all its records in one central graph. Here that is Neo4j Community, run from its own image;
the nine checks run on it over Bolt and build the worklist. The casework happens in Relate: each case is copied
into a Relate file of its own (below), and the case pages, the agent and the Cypher box read Relate files.

```bash
python -m tracelink.up               # the three steps below in one go (or `docker compose up` for both containers)
docker compose up -d office          # Neo4j Community on 127.0.0.1:17687 (512 MB heap, 1 GB cap)
python -m tracelink.load_office      # the Norvale economy, same generator and Cypher as data/demo.rl (about 15 s)
python server.py                     # "Office store: Neo4j" in the status line at the top
```

The check files are the same for both engines: plain Cypher, no procedures. `tests/test_office.py` runs each of
the nine on Neo4j and on `data/demo.rl` and gets the same rows (seed 7). Without Neo4j nothing changes: the demo
file plays the office store (`Office store: demo file`), and `python server.py`, the no-install demo and the MCP
server all run as before. `TRACELINK_OFFICE=off` turns the office store off; `TRACELINK_OFFICE=bolt://…` points at
another Bolt server. The app only reads from it, in read transactions; `tracelink.load_office` is the only writer.

Third-party software: Neo4j Community Edition (GPLv3) runs as a separate, unmodified Docker image
(`neo4j:5-community`, pinned by digest in `docker-compose.yml`); this repo ships none of its code. Neo4j is named
only to say which product we ran; nothing here implies endorsement.
The writing rules take their idea from Wikipedia's "Signs of AI writing" guide (CC BY-SA); the rule list is our
own wording and copies no text from it.

## Each case gets its own Relate file

When a case page opens, the server copies the case out of the office store (Neo4j over Bolt when it runs, else
`data/demo.rl`; both only read) into `cases/<ref>.rl`: the firm, the firms on a finding with it or sharing a
director, address, account or payments with it, their own records (accounts, returns, customs entries, invoices,
ledger lines, register entries), and what those records name (payments with the account at the other end, clearing
agents, suppliers). Records are matched on their lasting keys (tax numbers, record ids), never on internal ids. Each
copy has a server worker thread of its own (Relate allows one writer per file); the agent's guesses go here,
never into the office store. The nine checks then run on the copy and must give the case the same findings as the
office store: `tests/test_casecopy.py` checks this for every firm in two worlds, and from Neo4j and the demo file
alike. Next step drafts the information request from the case brief in six fixed parts, naming records by date,
amount and other party, never by office id. Sign-off waits on four checks; one refuses a record the firm cannot see,
such as another firm's payment. The signed text gets a fingerprint, and "Mark as sent" sets the answer date 28 days
on. The officer closes the case in Next step: an outcome (information request sent, which needs the letter marked
sent; explained by records; passed on for review; or passed on for an audit), a one-line reason, and a note on any
suggestion left open. That one
action writes the outcome to the review ledger and the copy, then seals the copy: the file's sha256 plus a plain JSON
export beside it that rebuilds it. A closed case takes no new suggestions, decisions or agent runs.
The copy also carries record linkage ([LINKAGE.md](LINKAGE.md): how a pair is scored, and its blind
result): the entity over each register entry, and each possible same-entry match. A
match that reaches an entry outside the copy brings that entry and its firm in, marked as pulled. What the copy
leaves out: [LIMITS.md](LIMITS.md#what-the-numbers-cannot-show).

```bash
python -m tracelink.casecopy NV-T-047 --seal      # cases/NV-T-047.rl (+ .json, .seal.json)
relate --read-only -d cases/NV-T-047.rl "MATCH (c:CaseCopy) RETURN c.case, c.source, c.firms"
```

Demo world: 19 to 269 records per case copy (entities included), about 0.3 s to copy and write. 800-firm world: median 240 records,
under 0.5 s. On the no-install demo the case copy is an in-memory Relate graph in the browser, picked by the same
queries. This is the use Neo4j described for Relate at its launch (11 Nov 2026): pull one slice of a larger graph
into a file of its own, work it, and dispose of it as needed.

**Relate copies the case itself.** With Neo4j as the office store and the relate CLI on `PATH`, Relate's own
`relate pull` does the copying. Our code still chooses the records; Relate reads them through Neo4j's Query API:

```bash
docker compose up -d office && python -m tracelink.load_office
python -m tracelink.casecopy NV-T-047 --pull      # chooses the records, then runs the line below
relate pull --from office.env --query tracelink/casecopy-pull.cypher --param 'ids=["NV-T-047", …]' --database cases/NV-T-047.rl
```

The `ids` list is the case's chosen record ids (44 for NV-T-047). `office.env` holds `NEO4J_URI` (http://127.0.0.1:17474), user, password and database; the command writes it with
mode 600 and deletes it after. Our code then adds the three things pull does not carry: the pulled stamps, the
`CaseCopy` note and the full-text index `names`. The server does the same when a case opens, and the case copy card
says "copied with relate pull from Neo4j". `tests/test_casecopy_pull.py` checks the result for every firm on the
worklist plus one with no finding: the same records, links and value types as our Bolt copy, and the same check
rows as on `data/demo.rl`. Without the CLI, or for any other Bolt server (NornicDB), our Bolt code makes the copy;
`TRACELINK_RELATE_PULL=off` forces it.

## Anyone can check a closed case again

Anyone reviewing the decision can open the exact records the officer saw and run the checks again, without access
to the office's systems. When a case closes, the seal (`cases/<ref>.seal.json`) records the sha256 of the case's
Relate file and of its plain JSON export, the checks' version (sha256 of the nine files and the git commit of
`checks/`), the Relate version, the officer's result (what the nine checks found for the case on the copy), the
review ledger's decisions on the case, how the officer closed it (outcome and reason) and the date, with a
fingerprint over all of it. One command checks it:

```bash
python -m tracelink.verify_case examples/case-file/NV-T-047/NV-T-047.seal.json           # same result as the officer's
python -m tracelink.verify_case examples/case-file/NV-T-047-altered/NV-T-047.seal.json   # a demonstration: fails
```

It checks the seal's own fingerprint (and, with `--expect <fingerprint>`, the one the office gave the taxpayer's
side), both file fingerprints and the checks' version (taken from git when `checks/` has changed since), then
opens a copy of the Relate file with Relate and rebuilds the graph from the export in memory, runs the same nine
checks on each, and prints "same result as the officer's" or exactly what differs. `examples/case-file/NV-T-047/`
is a sealed demo case (the agent's "one firm under two names" guess, rejected by the officer; closed as
"Information request sent"); the `-altered` copy
has one register row taken out of its export, so its fingerprint fails and the common-director finding is gone.
The command also lists, record by record, what the Relate file and the export hold differently. Limits: anyone
can rebuild a case file and its seal from scratch, so the seal only proves something against the fingerprint the
office handed over separately (the closing letter): pass it with `--expect`. And a fingerprint shows the file is
the one sealed; it does not show the records were right when they were copied.

## A closed case checks itself again when a record it rested on changes

A sealed case keeps every record it rested on. When the office store receives an amendment to one of them (an
amended return, a reversed invoice, a corrected director record, a moved bank account), the case runs its checks
again on a throwaway copy with the change applied. The worklist then says "Still holds", or "No longer holds" with
what changed, on which date and which finding it removed; the sealed file never changes.

```bash
python -m tracelink.recheck --apply-all --demo   # close NV-T-047 or NV-T-048 on its case page first
```

How it works, and what it does not do yet: [RECHECK.md](RECHECK.md).
