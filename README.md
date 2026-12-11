# Tracelink

A worklist for tax officers: links between firms that their returns do not declare, found in a knowledge graph of the
records the office already holds, each case worked and sealed (fingerprinted, so any later change shows) in its own Relate file.

[![ci](https://github.com/petrose99/tracelink/actions/workflows/ci.yml/badge.svg)](https://github.com/petrose99/tracelink/actions/workflows/ci.yml)

Try it with nothing to install: <https://petrose99.github.io/tracelink/> runs Relate in your browser.

Tracelink runs on Norvale, a synthetic economy built for it. Real tax returns, customs entries and bank records are
confidential by law, and no open data of this kind exists, so a seeded script (`world/generate.py`) writes every firm,
person, record and amount. Anyone can rebuild it and reproduce every result here: 75 firms in the demo, 2,000 in each
test economy.

## Use case

A tax officer has more firms than time and has to choose which ones to write to this month. A reviewer later has to
check why. Tracelink gives the officer a ranked list of cases, each resting on the records that raised it, and gives
the reviewer a sealed file that shows what was read and decided.

In a blind test, nine checks (Cypher queries that look for links firms leave off their returns) caught 58 of 100
hidden tax schemes and questioned 3 of 100 lawful lookalikes (honest firms built to look like a scheme). The usual
ways of picking firms for audit, given as many picks, reached between 4 and 14 of the same schemes
([the result](#the-result)).

![The Graph page: a Cypher query run on Relate in the browser draws everything within three links of Rosa Lima, a Norvale director of two firms, with their returns, payments, bank accounts and addresses](docs/shots/graph.png)

## How it uses Relate

**Mode: single file.** Each case is worked in its own Relate file, `cases/<ref>.rl`, and the office records ship as one
more, `data/demo.rl`. A single file fits casework. A judge needs no server. A case file can be copied, handed from the
analyst to the officer, sealed by its sha256, and checked again later with one command.

The graph is a knowledge graph of Norvale's tax records as an office holds them: firms, people and parties abroad;
returns, customs entries, invoices, bank accounts and payments; the register links between them (who directs, owns,
holds an account or shares an address); and the work done on a case: the checks' findings, record-matching results
(which register entries are the same firm or person), the AI case agent's steps and the officer's decisions.
[Its model](docs/MODEL.md) has 18 record types and 23 link types. It is written as OWL classes and SHACL shapes in
`model/`, and the same model is stored in every Relate file as Relate's own ontology, so Relate refuses a record or link
that breaks it.

Relate does six jobs here:

- Opening a case copies the firm and everything within two links of it into the case's own file, with Relate's `relate pull`
  when the command-line tool is installed. The agent writes its guesses only there, and the nine checks run again on
  the copy.
- Closing a case seals the file: its sha256, a plain JSON export, the checks' version and the officer's result.
  `verify_case` reruns the checks on both the file and the export. When the office later receives an amendment to a
  record the case rested on, the case checks itself again on a throwaway copy; if it no longer holds, the officer can
  open a second review.
- Each run of the case agent is written into the case file as a graph: the steps it took and every record each step
  read. The agent writes no Cypher, and every line it drafts is checked against the records it cites.
- Relate's ontology feature stores Tracelink's model in each file, so Relate refuses a write that breaks it.
- The nine checks are plain Cypher files, `checks/R1.cypher` to `R9.cypher`. In the app, **Show the Cypher** shows the
  check behind a finding, and **Run it in the Cypher box** runs it on the Graph page.
- The no-install demo runs the same checks in Relate's WebAssembly build. Relate's own MCP server and Tracelink's
  read-only one let any MCP client investigate a case.

Relate's own job is the case file. The office records can also sit on a Neo4j server; the nine checks return the same
rows there as on `data/demo.rl`.

Install the [relate command-line tool](https://github.com/relatedb/relate#install) (macOS and Linux; Windows has a
PowerShell line at that link):

```bash
curl -sSfL https://relatedb.ai/install.sh | bash
```

Open the office records yourself and ask who directs more than one firm:

```bash
relate --read-only -d data/demo.rl "MATCH (p:Person)-[:DIRECTS]->(t:Taxpayer) WITH p, collect(t.label) AS firms WHERE size(firms) > 1 RETURN p.label AS director, firms ORDER BY director"
```

Five directors come back, among them Rosa Lima (Elm Minerals and Zephyr Pharma). One check asks the next question:
do two such firms trade with each other and leave the link off their returns?

### Work a case file from the terminal

A closed case page says **Open it:** with a `relate` command. The repo ships one sealed case,
[`examples/case-file/NV-T-047/`](examples/case-file/NV-T-047), so you can try it without running the app. Without a
query, `relate` starts its Cypher shell: end each statement with `;` and type `.quit` to leave. `--read-only` keeps
the sealed file unchanged.

```bash
relate --read-only -d examples/case-file/NV-T-047/NV-T-047.rl
```

Then ask it about the case, one statement at a time: what the case copy holds, the six payments between Elm Minerals
and Zephyr Pharma, the agent's guess and why the officer rejected it, and how the officer closed the case.

```cypher
MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS n ORDER BY n DESC;

MATCH (p:Payment)-[:PAID_FROM]->(f:BankAccount), (p)-[:PAID_TO]->(t:BankAccount)
RETURN p.valueDate AS date, f.holderName AS paid_by, t.holderName AS paid_to, p.amount AS amount ORDER BY date;

MATCH (g:Guess) RETURN g.aName, g.bName, g.reason, g.status, g.decisionReason;

MATCH (c:CaseCopy) RETURN c.outcomeLabel AS outcome, c.closeReason AS why, c.closedAt AS closed;
```

To run one query without the shell, put it after the file name, as in the director query above.

**Check again** on a closed case runs the command below. It works from a clone once `pip install -r requirements.txt`
is done:

```bash
python -m tracelink.verify_case examples/case-file/NV-T-047/NV-T-047.seal.json           # SAME RESULT AS THE OFFICER'S
python -m tracelink.verify_case examples/case-file/NV-T-047-altered/NV-T-047.seal.json   # an edited copy: lists what differs
```

More: [the case file](docs/CASE-FILE.md) · [every Relate feature used](docs/RELATE.md) · [MCP](docs/MCP.md)

## Setup and run

You need Python 3.12. No model key is needed: without one, the case brief and the agent's suggestions come from the
checks. The front-end ships built, so Node is not needed either.

```bash
pip install -r requirements.txt
python server.py
```

Open <http://127.0.0.1:8000>. To check the office records from the terminal:

```bash
python -m tracelink.selfcheck
```

It runs the nine checks on `data/demo.rl` and ends with "ready".

`docker compose up` starts a Neo4j office server and the app together. Codespaces, the app image on its own, and how
to add a live model are in [every way to run it](docs/RUN.md).

### Use your own model key (optional)

```bash
cp .env.example .env
```

Set `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL` in `.env`. Any OpenAI-compatible endpoint works: OpenAI, Google AI
Studio, DeepSeek or a local Ollama, with examples in `.env.example`. Then restart `python server.py`. **Brief me**,
**Ask the agent** and the agent's suggested links then use your model. Git ignores `.env`, so the key stays on your
machine. The no-install demo never uses a model.

### Five minutes in the app

1. In the header, set **Working as** to Ben Okoro, officer. On the worklist, open the first case, **NV-T-061**. Nimbus Trading sent almost all the money it received from
   abroad straight back out within 10 days.
2. Press **Brief me**. Point at a line of the brief, and the records it cites light up in the drawing. On a phone, a
   tap opens the line's record list.
3. Under **Why these firms are linked**, press **See the route** to read how the firms connect, step by step, with the
   payments in date order.
4. Open one of the case's records, then answer **Is there a risk to address?**
5. Press **Close the case**, pick an outcome, write a reason, press **Close the case** again, then **Close and seal**.
   The case's Relate file is now sealed.

![A case page: the case brief, each line linked to the records it cites; the first question the officer answers; and a drawing of those records](docs/shots/case.png)

### Check a sealed case

A sealed demo case ships in `examples/`. Check it again:

```bash
python -m tracelink.verify_case examples/case-file/NV-T-047/NV-T-047.seal.json
```

It prints "SAME RESULT AS THE OFFICER'S". A copy with one register row taken out of its export fails:

```bash
python -m tracelink.verify_case examples/case-file/NV-T-047-altered/NV-T-047.seal.json
```

It prints "NOT THE OFFICER'S CASE FILE AS SEALED" and the finding that went missing.

## Where the data lives

- `data/demo.rl`: the office records, one Relate file in the repo (1.6 MB). `world/generate.py` rebuilds it from seed
  7. With `docker compose up`, the same records load into a Neo4j volume on your machine.
- `cases/<ref>.rl`: each opened case's own Relate file, with its seal `cases/<ref>.seal.json` once closed, and the
  officer's rejections in `cases/review.rl`. Git ignores the folder, so it stays on your machine.
- `examples/case-file/`: one sealed demo case and the altered copy. The no-install demo keeps nothing; it works in
  the browser's memory.

## The result

A separate AI session that never saw the checks planted ten kinds of tax scheme, each with a lawful lookalike, into
five new 2,000-firm economies. The answer key's sha256 was committed before the nine checks ran unchanged. The test was
written down first in [the blind test plan](docs/BLIND-TEST.md).

| Blind run 2 (fresh plants, after fixes) | Result | Predicted |
|---|---|---|
| Schemes caught | **58 of 100** | 55–85 |
| Lawful lookalikes questioned | 3 of 100 | 5–35 |
| Ordinary firms questioned | 1 | 0–3 |

Run 1, before the fixes, caught 55 of 100 and questioned 9 lookalikes. Given as many picks on the same plants, the largest
turnover reached 12 schemes, the largest refund claims 14, sector rotation 4 and a random draw 5. Every family, every
miss and why: [the blind results](docs/BLIND-RESULTS.md). Two worked cases where the checks are wrong:
[what a flag does not tell you](docs/LIMITS.md).

## Read more

- [Prepare and Decide: an analyst prepares a case, an officer decides it](docs/PARTS.md)
- [The case brief and the agent's fixed steps](docs/BRIEF.md)
- [Ask the agent](docs/ASK.md)
- [The writing rules the agent's text is checked against](docs/WRITING.md)
- [The agent's suggestions and the officer's decisions](docs/SUGGESTIONS.md)
- [How the case agent did](docs/AGENT-MEASURE.md) and [the live model's numbers](docs/LIVE-MODEL.md)
- [Self-test at size: 40 economies, 80,000 firms](docs/SELF-TEST.md)
- [One firm, many spellings](docs/NAMES.md) and [record matching](docs/LINKAGE.md)
- [A closed case checks itself again](docs/RECHECK.md)

## Next

- Tracelink moves onto a full tax ontology, with a second made-up world and checks written for it.
- The same checks and office queries tested on Neo4j and NornicDB side by side.
- Campaigns: one check and one approved letter sent to a fixed population, with a hold-back group and a pilot.

The full list, and the campaign design: [what comes next](docs/NEXT.md).

## Statements

- Relate is named only to identify the product Tracelink runs on; its logo and mascot are not modified. Nothing here
  implies that Neo4j endorses this project.
- Third-party software: Neo4j Community Edition (GPLv3) runs as a separate, unmodified Docker image
  (`neo4j:5-community`, pinned by digest in `docker-compose.yml`); this repo ships none of its code. The writing rules
  take their idea from Wikipedia's "Signs of AI writing" guide (CC BY-SA); the rule list is in my own words and copies no text from it. The
  front-end's packages and their licences: [web/THIRD-PARTY.md](web/THIRD-PARTY.md).
- AI use: Tracelink was built with Claude Code (Anthropic) running Claude Opus models; the blind-test planters were
  separate Claude Code sessions that never saw the checks. At run time the case agent uses the model you configure;
  my measured runs used `gemma-4-31b-it` and `gemini-3.5-flash-lite`.
- Reuse: the front-end in `web/` started from my own earlier front-end for a different tax project, copied
  in on 2 Dec 2026 and reworked since. The rules judge only work from 11 Nov 2026 on.
- Licence: MIT, see [LICENSE](LICENSE).
