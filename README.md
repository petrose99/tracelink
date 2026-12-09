# Tracelink

[![ci](https://github.com/petrose99/tracelink/actions/workflows/ci.yml/badge.svg)](https://github.com/petrose99/tracelink/actions/workflows/ci.yml)

## Use case

A worklist for tax officers: links that firms did not declare, found in records the tax office already holds, and
worked case by case in Relate. It is for the officer who has to decide which firm to write to this month, and for the
reviewer who later has to check that decision.

The agent follows a fixed procedure, and the sealed case file shows exactly what it read at each step, so anyone can
check it again.

All data here is synthetic, and that is the only honest choice: tax returns, customs entries and bank records are
confidential by law, and no open data of this kind exists. Tracelink runs on Norvale, a made-up economy written by a
seeded script that anyone can rebuild (`world/generate.py`): 75 firms in the demo, 2,000 in each test economy.

![The worklist: cases ranked by the money behind them, each with the checks that raised it](docs/shots/worklist.png)

## Judge in 60 seconds

1. Open the live demo, <https://petrose99.github.io/tracelink/>, which runs Relate in your browser with nothing to
   install. Or run it yourself in under a minute with Python 3.12:
   `pip install -r requirements.txt && python server.py`, then open <http://127.0.0.1:8000>.
2. On the worklist, open the first case, **NV-T-061** (Nimbus Trading, which sent almost all the money it received
   from abroad straight back out within 10 days).
3. Press **Brief me**. Point at a line of the brief: on a wide screen the records it cites light up in the drawing;
   on a phone, a tap opens the line's record list.
4. Under "Why these firms are linked", press **See the route** to read how the firms connect, step by step, with the
   records and the money in date order.
5. Open one of the case's records and answer **Is there a risk to address?** Press **Close the case**, pick an
   outcome, write a reason, press **Close the case** again, then **Close and seal**: the case's Relate file is
   sealed. A sealed demo case ships in `examples/`; check it again from a terminal with
   `python -m tracelink.verify_case examples/case-file/NV-T-047/NV-T-047.seal.json`, which prints "same result as
   the officer's". The altered copy, `examples/case-file/NV-T-047-altered/NV-T-047.seal.json`, fails.

![A case page: the brief with every line resting on records, the first question, and the drawing of the records behind the brief](docs/shots/case.png)

## The result: 58 of 100 schemes caught, 3 of 100 lawful lookalikes questioned

A separate AI session that never saw the checks planted ten kinds of arrangement, each with a lawful lookalike, into
five new 2,000-firm economies. The answer key's sha256 was committed before the nine checks ran unchanged. The test was
written down first in [docs/BLIND-TEST.md](docs/BLIND-TEST.md).

| Blind run 2 (fresh plants, after fixes) | Result | Predicted |
|---|---|---|
| schemes caught | **58 of 100** | 55–85 |
| lawful lookalikes questioned | 3 of 100 | 5–35 |
| ordinary firms questioned | 1 | 0–3 |

Run 1, before the fixes, caught 55 of 100 and questioned 9 lookalikes. The usual ways of picking firms for audit,
given as many picks on the same plants, reach fewer schemes: largest turnover 12, largest refund claims 14, sector
rotation 4, random draw 5. Every family, every miss and why: [docs/BLIND-RESULTS.md](docs/BLIND-RESULTS.md). What
the numbers cannot show, with two worked cases where the checks are wrong: [docs/LIMITS.md](docs/LIMITS.md).

## How it uses Relate

**Mode: single file.** The office store ships as one Relate file, `data/demo.rl`, and every case gets its own file,
`cases/<ref>.rl`. A single file suits casework: a judge needs no server, a case can be copied, handed over and sealed
by its sha256, and checked again with one command. An optional Neo4j server can stand in for the office
store; the nine checks give the same rows on both.

**What the graph models.** Norvale's tax records as the office holds them: firms, people and parties abroad; returns,
customs entries, invoices, bank accounts and payments; the register links between them (who directs, owns, holds or
shares an address); and the work done on them: the checks' findings, record-linkage matches, the agent's steps and the
officer's decisions. 18 record types and 23 link types, listed in [docs/MODEL.md](docs/MODEL.md).

- **The office store and the checks.** The nine checks are plain Cypher files (`checks/R1.cypher` to `R9.cypher`).
  They run over Bolt on the office graph server (Neo4j Community in Docker), or on the demo file
  `data/demo.rl` when no server runs, and give the same rows on both. The demo file is a Relate file for
  convenience; Relate's job here is the case file, not the office store.
- **A Relate file per case.** Opening a case copies the firm and what links to it into `cases/<ref>.rl`, with Relate's
  own `relate pull` when the CLI is installed. The agent writes its guesses only there, and the checks run again on
  the copy.
- **A sealed case file.** Closing a case seals the copy: the file's sha256, a plain JSON export, the checks' version
  and the officer's result. `verify_case` reruns the checks on both. When the office later receives an amendment to a
  record the case rested on, the case checks itself again on a throwaway copy.
- **The agent's steps kept as a graph.** Each Brief me run is written into the case file: the steps it took and every
  record each step read. The model writes no Cypher; every line is checked against the records it cites.
- **The model enforced by Relate.** Tracelink's model of 18 record types and 23 link types is stored in each file
  with Relate's ontology feature, so Relate refuses writes that break it.
- **Relate in the browser and over MCP.** The no-install demo runs the same checks in Relate's WebAssembly build.
  Relate's own MCP server and Tracelink's read-only one let any MCP client investigate a case.

More: [the office store and the case file](docs/CASE-FILE.md) ·
[every Relate feature used, the CLI and the no-install demo](docs/RELATE.md) · [MCP](docs/MCP.md) ·
[the model](docs/MODEL.md)

## Setup and run

You need Python 3.12. The front-end ships built in `web/dist`, so Node is not needed. From a fresh clone to the first
screen took 16 seconds on a 2-core server (clone, `pip install` without a cache, start).

```bash
pip install -r requirements.txt
python server.py                 # http://127.0.0.1:8000, the demo file as the office store
python -m tracelink.selfcheck    # the nine checks on data/demo.rl; ends with "ready"
```

With Docker, `docker compose up` starts the office graph server and the app together. Codespaces, the app image on its
own, and the first-start demo state are in [docs/RUN.md](docs/RUN.md).

**Model key (optional).** Everything runs offline without one: the brief and the agent's suggestions then come from
the checks. To use a live model, copy `.env.example` to `.env` and set `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL`.
We ran it on Google AI Studio's OpenAI-compatible endpoint
(`LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`) with `LLM_MODEL=gemma-4-31b-it`; when Gemma
is busy, Tracelink falls back to `gemini-3.5-flash-lite`. Any OpenAI-compatible endpoint works. `.env` is
git-ignored; never commit a key.

## Where the data lives

- `data/demo.rl`: the office store, one Relate file in the repo (1.6 MB), rebuilt by `world/generate.py`. With
  `docker compose up`, the same records load into a Neo4j volume on your machine.
- `cases/<ref>.rl`: each opened case's own Relate copy, with its seal `cases/<ref>.seal.json` once closed, and the
  officer's rejections in `cases/review.rl`. The folder is git-ignored and stays on your machine.
- `examples/case-file/`: one sealed demo case and an altered copy, for `verify_case`. The no-install demo keeps
  nothing; it works in the browser's memory.

## Read more

- [How a case is worked: Prepare and Decide](docs/PARTS.md), and where a check's hits open: an analyst prepares,
  an officer decides, and the header switch plays either
- [The case brief and the agent's fixed steps](docs/BRIEF.md); [Ask the agent](docs/ASK.md);
  [the writing rules](docs/WRITING.md)
- [The agent's suggestions and the officer's decisions](docs/SUGGESTIONS.md), including several explanations side
  by side
- [How the case agent did](docs/AGENT-MEASURE.md) and [the live model's numbers](docs/LIVE-MODEL.md)
- [Self-check and self-test at size: 40 economies, 80,000 firms](docs/SELF-TEST.md)
- [One firm, many spellings](docs/NAMES.md) and [record linkage](docs/LINKAGE.md)
- [A closed case checks itself again](docs/RECHECK.md)

## Next

Built after judging, in this order of need:

- Tracelink moves onto a full tax ontology, with a second version of the made-up world and checks written for it.
- The same checks and office queries tested on Neo4j and NornicDB side by side.
- A bigger drawing; adding a route to the case file; "How this scheme works" pages for each check.
- Explore and draft checks for analysts: try a new check on the demo before it goes live.
- Ready-made questions on a right-click; case work as a team, with a status, an assignee and comments.
- Records that keep coming in, so a case updates as amendments arrive.

**Campaigns** (designed, not built). A campaign takes one check and one approved letter asking firms to review their
own returns. It sends the letter to a fixed population with exclusions, holds back 1 in 5 at random, and starts with
a pilot of 20. It stops when more than 1 in 10 replies show a lawful link. Each campaign is one sealed file. A check
qualifies only if its hits already open in Decide and no lawful firm was questioned in its latest blind run. The
design goes to a revenue office's legal team before any letter is sent.

## Statements

- **Relate** is named only to identify the product it runs on; its logo and mascot are not modified. Nothing here
  implies that Neo4j endorses this project.
- **Third-party software.** Neo4j Community Edition (GPLv3) runs as a separate, unmodified Docker image
  (`neo4j:5-community`, pinned by digest in `docker-compose.yml`); this repo ships none of its code. The writing rules
  take their idea from Wikipedia's "Signs of AI writing" guide (CC BY-SA); the rule list is our own wording. The front-end's packages and their licences: [web/THIRD-PARTY.md](web/THIRD-PARTY.md).
- **AI use.** Tracelink was built with Claude Code (Anthropic) running Claude Opus models; the blind-test planters
  were separate Claude Code sessions that never saw the checks. At run time the case agent uses the model you
  configure; our measured runs used `gemma-4-31b-it` and `gemini-3.5-flash-lite`.
- **Reuse.** The front-end in `web/` started from the author's own earlier front-end for a different tax project,
  copied in on 2 Dec 2026 and reworked since. The rules judge only work from 11 Nov 2026 on.
- **Licence.** MIT, see [LICENSE](LICENSE).
