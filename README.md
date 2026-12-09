# Tracelink

A worklist for tax officers: links that firms didn't declare, found in records the tax office already holds, on Relate.

> Work in progress. The full README (use case, setup, screenshots) comes with the submission.

## The blind test: 58 of 100 schemes caught, 3 of 100 lawful lookalikes questioned

The checks and the demo's planted cases were written by the same authors, so finding those is only a self-test. The
evidence is a blind test, written down first in [docs/BLIND-TEST.md](docs/BLIND-TEST.md) (committed on its own, before
any plant existed): a separate AI session that never saw the checks, their wording, the tests or the results was
given only the world generator and ten arrangements a tax officer meets, each with a lawful lookalike, in plain
words. It plants each family twice as a scheme and twice as a lookalike in five new 2,000-firm economies. The answer
key stays outside the repository; its sha256 is committed before any check runs. Then the nine checks run
**unchanged** and the key is opened: `python -m world.blind.grade build …` then `score …`.

It ran twice:

- **Blind run 1 (before fixes):** planter `world/blind/plants_a.py`, seeds 201–205, key `results/blind-key.sha256`,
  result `results/blind.json`.
- **Blind run 2 (fresh plants, after fixes):** run 1 showed where the checks do not look. Seven checks were changed
  using only run 1's written explanations (commit 4ba1c5a), then new predictions were committed, then a **new**
  planter session that never saw run 1's plants or misses wrote `world/blind/plants_b.py` for seeds 301–305 (key
  `results/blind2-key.sha256`). Result `results/blind-2.json`; the run-1 checks (kept in `checks/run1/`) on the same
  plants: `results/blind-2-run1-checks.json`. Reported as it came out, including where it is worse.

| | Blind run 1 (before fixes) | Blind run 2 (fresh plants, after fixes) | Run-1 checks on run 2's plants |
|---|---|---|---|
| schemes caught | 55 of 100 (predicted 40–75) | **58 of 100** (predicted 55–85; 2 more with one firm questioned) | 41 of 100 (predicted 35–70) |
| lawful lookalikes questioned | 9 of 100, all F9 (predicted 6–40) | **3 of 100**, all F1 (predicted 5–35) | 3 of 100 (predicted 5–40) |
| ordinary firms questioned | 0 (predicted 0–5) | **1** (predicted 0–3) | 0 |
| the demo's own nine cases, in each economy | 45 of 45 | **44 of 45** (predicted all) | 45 of 45 |

Record linkage (which register entries may be one person, firm or party abroad) had its own blind run: **44 of 124**
planted same-entry groups joined, 6 of 65 look-alikes wrongly joined, 0 of 35 bank spellings of a party abroad
joined. Below the prediction; why, in [docs/LINKAGE.md](docs/LINKAGE.md#the-blind-test).

Per family in run 2 (prediction in brackets), run 1 beside it, how many the largest-turnover audit pick reaches on
run 2's plants (next section), and why each miss happened, in an officer's words:

| Family | Run 1 caught | Run 2 caught | Run 2 lookalikes questioned | Largest-turnover pick reaches (run 2) | Why run 2 missed what it missed |
|---|---|---|---|---|---|
| F1 Foreign owner, undeclared | 4 of 10 | **8 of 10** (6–10) | 3 of 10 (0–2) | 0 of 10 | 8 of 10 caught. The 2 missed are owned through a local holding firm: R2 looks for a foreign owner of the firm itself, not an owner one step up. The 3 lawful lookalikes questioned are declared foreign owners that also sell services: R9 now adds every payment to a supplier, so fees on top of goods look like paying more than the customs value. The officer sees the declared related party on the return and can close it in one look. |
| F2 Common control, undeclared | 7 of 10 | **9 of 10** (6–10) | 0 of 10 (0–2) | 0 of 10 | 9 of 10 caught. The one missed is a director registered twice under exactly the same name. R4 joins names one slip of the pen apart, but not identical names, because identical names are most often two different people. |
| F3 Fees to a related party abroad | 10 of 10 | **9 of 10** (5–10) | 0 of 10 (0–2) | 1 of 10 | 9 of 10 caught. In the one missed, three firms pay royalties to the same party abroad, but only one of them paid it more than the 100,000 XTS floor in the year; R1 needs two. |
| F4 Shared premises or bank account | 10 of 10 | **3 of 10** (5–10) | 0 of 10 (1–7) | 0 of 10 | 3 of 10 caught. Four were firms at one address written different ways (a unit number, a letter after the street number, Rd for Road): the register keeps those as different addresses, and no check joins spellings of an address. Three were firms on one bank account whose takings go into that account: there are no payments from one firm's own account to the other's, which is what R5 counts as trade between them. |
| F5 Money going round | 3 of 10 | **4 of 10** (4–9) | 0 of 10 (0–4) | 4 of 10 | 4 of 10 caught. In the six missed, the money comes back into a second account of the first firm, not the account it left; or each hop is split into payments below the 100,000 XTS floor; or a ring's legs fall below the floor as the money shrinks on the way. R6 follows one account round and needs every leg over the floor. |
| F6 Through a firm and out again | 7 of 10 | **6 of 10** (4–9) | 0 of 10 (1–6) | 6 of 10 | 6 of 10 caught. In the four missed, the one local firm keeps a few percent of each amount (about 16,000 to 29,000 XTS in all). R7 only follows money when each firm passes on 98% or more. |
| F7 Successor firm | 2 of 10 | **10 of 10** (4–9) | 0 of 10 (0–3) | 0 of 10 | All ten caught: R8 now also sees a new firm registered up to six months before the old firm's last return, at half the floor. |
| F8 Customs value below what was paid | 2 of 10 | **5 of 10** (5–9) | 0 of 10 (0–5) | 0 of 10 | 5 of 10 caught. In the five missed, the part paid over the customs value went to a different foreign party, or added up to less than the 100,000 XTS floor in the year. R9 compares payments to the same supplier only. |
| F9 Importers moving together | 10 of 10 | **4 of 10** (3–8) | 0 of 10 (1–6) | 0 of 10 | 4 of 10 caught, 2 more with one firm questioned. In the four missed, three or four importers share the price, so R3's new list-price rule (a third importer paying the same price) reads it as the supplier's list price. The fix that stopped R3 questioning lawful customers of one supplier also hides groups of three or more. |
| F10 Split invoices | 0 of 10 | **0 of 10** (0–3) | 0 of 10 (0–1) | 1 of 10 | No check is written for split invoices or payments; none was caught, as predicted. |

- **Lookalikes:** 3 of 100 questioned, all F1 (declared foreign owners selling goods and services, raised by R9; see F1). In blind run 1 it was 9, all F9: the list-price rule removed those.
- **The demo's cases:** 44 of 45. In economy 301 the demo pair raised by R3 was not raised: a lookalike firm from the blind plants also bought those goods from that supplier at that price, so the list-price rule read it as a list price. One small third buyer at the same price can hide a pair.
- **Ordinary firms:** 1 ordinary flag: in economy 303, R4 joined two firms whose directors are different people with names one letter apart. The officer sees two tax numbers and two addresses and closes it.

Outside the prediction, worse: shared premises or bank account caught 3 (predicted 5–10); declared foreign owners
questioned 3 of 10 (predicted 0–2); the demo's cases 44 of 45 (predicted all). Better: successor firms 10 (4–9);
lookalikes questioned 3 of 100 in all (5–35), with none in F4, F6 or F9 (predicted at least 1 each).

<details><summary>Why blind run 1 missed what it missed (before the fixes)</summary>

- **Foreign owner, undeclared** (4 of 10): R2 only looks at a foreign owner that ships goods in through customs. An owner that takes its money as fees, with no goods, is not looked at; R1 needs two local firms paying the same foreign party.
- **Common control, undeclared** (7 of 10): The checks join people by their register record. When the same director is registered twice under slightly different spellings, the two records are two people to the checks, so the common control is not seen.
- **Fees to a related party abroad** (10 of 10): All ten caught: R1 sees several firms paying one foreign party that none declares related.
- **Shared premises or bank account** (10 of 10): All ten caught: R5 sees firms at one address or on one account trading with each other.
- **Money going round** (3 of 10): R6 only follows rings of exactly three local firms. Rings of four or five, or a ring with one leg through a foreign party, are not followed.
- **Through a firm and out again** (7 of 10): R7 looks at one firm's money in and out. When the money passes through two new local firms in turn, each looks like it keeps a normal share.
- **Successor firm** (2 of 10): R8 only looks at a new firm registered after the old firm's last return was filed. Most successors here were registered before that last return went in; a few left less unpaid tax than the 100,000 XTS floor.
- **Customs value below what was paid** (2 of 10): R9 matches a payment to an import by the invoice number quoted on it. A balance paid separately without the invoice number, or paid to a different foreign party, is not matched.
- **Importers moving together** (10 of 10): All ten caught, and 9 of 10 lawful lookalikes flagged too: unrelated customers of one supplier using one agent at its list price look the same to R3. This is the gap already written up in docs/LIMITS.md; the officer has to ask.
- **Split invoices** (0 of 10): No check is written for split invoices or payments; none was caught, as predicted.

</details>

### The usual audit pick on the same plants

The four usual ways of picking firms for audit (below, "Would the usual audit pick have found them?") were run on
the same blind economies, each picking as many firms as the checks question there (237 firms in run 1,
208 in run 2), counted against the same 100 schemes and 100 lawful lookalikes: `python -m world.blind.usualpick`,
results in `results/blind-usualpick.json` and `results/blind-2-usualpick.json`. A scheme counts as reached when the
pick holds any one of its firms, which is looser than the checks' own "caught" (two of its firms in one result), so
the checks are shown both ways. Schemes reached · lawful lookalikes picked, of 100 each:

| Way of picking | Blind run 1 | Blind run 2 |
|---|---|---|
| Tracelink's nine checks | 55 caught (57 with any firm questioned) · 9 | **58 caught** (60 with any firm questioned) · 3 |
| Largest turnover | 41 · 42 | 12 · 13 |
| Largest refund or input-credit claims | 18 · 18 | 14 · 10 |
| Sector rotation | 5 · 7 | 4 · 1 |
| Random draw | 10 · 6 | 5 · 3 |

In run 1, largest turnover reached 41 schemes for a reason in the test, not in the tax office: the
planter's firms carried the arrangement's money on top of ordinary trade, so their median money received was
2.7 times an ordinary firm's, and 106 of the 237 firms it picked were plant firms. Run 2's planter was told
not to let plant firms stand out by extra trade: the ratio fell to 2.0, plant firms among turnover's picks to
30 of 208, and the schemes it reaches to 12. It still reaches some of what the checks miss
(money going round 4 of 10, through a firm and out again 6 of 10); those are the shapes a next set of checks should look at.
Auditing one firm on its own books does not show the link it left off its return.

Read it this way: where a check looks, it finds the arrangement even when built by someone else; where an arrangement
takes a shape no check looks at (an address written different ways, a foreign owner one step up through a local
holding firm, a ring that returns to a second account, three importers at one price, split invoices), it is missed.
A flag is a question, not a finding, and no flag is not a clean bill. The checks are not tuned on run 2's plants;
any change will be reported as a third blind run with new plants and new seeds. A known weakness of the test itself,
noted by both planters: plant firms are added after the ordinary economy (so they carry the highest tax numbers),
and some record kinds (e-invoices in run 1; holding-firm ownership and some payment notes in run 2) occur only in
plants. No check reads either, but a learned model could.

## Run it

No model key is needed: without one, the case agent works offline from the checks. The front-end ships built
(`web/dist`), so none of these needs Node.

Started as an office runs it, the office graph server (Neo4j Community, in Docker) holds every record, the worklist
and the Graph page read it, and each case is worked in its own Relate file:

- **Docker:** `docker compose up`, then open http://localhost:8000. The first start downloads Neo4j (about 940 MB)
  and loads the Norvale economy into it; later starts skip the load. `docker compose stop` stops both and keeps the
  data.
- **Python 3.12 and Docker:** `pip install -r requirements.txt && python -m tracelink.up`, then open
  http://127.0.0.1:8000. It runs `docker compose up -d office`, waits for Neo4j to answer, loads the economy if it is
  not there yet, and starts `server.py`. `python -m tracelink.up --stop` stops Neo4j and keeps its data.
- **GitHub Codespaces:** Code → Codespaces → Create codespace. The dev container (`.devcontainer/`) installs the
  Python packages, adds Docker inside the codespace and runs `python -m tracelink.up`; port 8000 opens in the browser.

Without Docker, `python server.py` starts the app alone. It prints "No office server" and the demo file
`data/demo.rl` plays the office store; the header says `Office store: demo file`, and every page still works.
The app image on its own does the same: `docker build -t tracelink . && docker run --rm -p 127.0.0.1:8000:8000
tracelink`. When `tracelink.up` cannot start Neo4j, it says why and starts the app on the demo file.

On its first start with an empty `cases/` folder, the server writes a demo starting state through the case page's
own functions (`tracelink/demo_state.py`, about 5 seconds). NV-T-048 is closed and comes back after an amendment,
NV-T-067 is closed and still holds, and NV-T-044 is open with one change waiting. Each is marked "demo setup".
`--fresh-demo` writes it again; `--no-demo-state` skips it.

The server answers only requests addressed to this machine. The Codespace start script also allows that Codespace's
own forwarded name (`--allow-host`), and the Docker image listens on all addresses inside the container only.

## Check it works: `python -m tracelink.selfcheck`

One command opens `data/demo.rl` read-only, tries a write (Relate refuses it), runs the nine checks and confirms
that each of the demo's own planted cases (a self-test, see above) is caught, each lawful lookalike is left alone, nothing else fires, and every record a
finding cites is in the store. It prints the timings and ends with `ready` (exit code 0), or `NOT ready` and why.

```text
Tracelink self-check · data/demo.rl
  opened read-only            26.6 ms   1,745 nodes · 1,993 links
  writes refused               0.3 ms   yes (OperationalError)
  answer key (seed 7)         25.8 ms   store matches: 75 firms, 1,585 records, 1,739 recorded links
  R1 ok                        2.9 ms   caught NV-T-037 + NV-T-038             Shared foreign payee, never declared related
  ...
  R9 ok                        2.1 ms   caught NV-T-067                        Paid far more than the customs value for the same goods
  cited records exist          7.6 ms   58 of 58
  planted cases caught 9/9 · lawful lookalikes left alone 9/9 · other flags 0
ready · nine checks in 32 ms · self-check 87 ms
```

The store holds no hint of what was planted. The self-check rebuilds the world for its seed in memory and takes the
expected cases from there, after checking that the store's record counts match that world. Any store made by
`world/generate.py` works: `python -m tracelink.selfcheck /tmp/big.rl --seed 11` on a 2,000-firm world
(71,475 nodes, 152,791 links) gives 9/9 caught, 9/9 lookalikes left alone, no other flags, nine checks in about
0.5 s.

## Self-test at size: 40 economies, 80,000 firms

A self-test (same authors wrote the plants and the checks), not evidence; the blind test above is the evidence. The demo has 75 firms. `world/sweep.py` writes many bigger economies with the same seeded script (2,000 firms each:
seasonal trade, misspelt names, directors who share a name, declared groups and foreign owners, firms at shared
addresses, firms gone quiet), hides the same nine patterns and nine lawful lookalikes in each, loads each into
Relate and runs the nine checks. This run uses the checks as changed after blind run 1, on this project's own
2-core server (`python -m world.sweep --seeds 1-40 --firms 2000 --workers 2`); its output is
`results/sweep-after-fixes.json`. The same sweep with the run-1
checks went on a private Kaggle CPU kernel (`python -m world.kaggle_sweep push`, then `wait`): `results/sweep.json`,
360 of 360, no lookalikes and no ordinary firms flagged.

| | 40 economies, seeds 1–40 |
|---|---|
| firms scanned | 80,000 (2,000 each; ~70,800 nodes and ~150,800 links each) |
| self-planted patterns raised as cases (self-test) | 360 of 360 |
| self-planted lawful lookalikes flagged | none |
| ordinary firms flagged | 2 (seeds 6 and 17, R4: two different people whose names are one letter apart) |
| firms on the worklist per economy | about 16 of 2,000, every case with its records (2,346 cited in all) |
| Relate, median per economy | load 22 s, derive links 10 s, nine checks 1.0 s |

Timings are from a 2-core server running two economies at once. Try a small run here:
`python -m world.sweep --seeds 1-3 --firms 2000 --out /tmp/sweep.json` (about 25 s an economy on one core).

What this shows, and what it doesn't: the checks run at size and find what they were written for, and of 80,000 ordinary and
lawful firms they question 2. The background economy is made up and built lawful, so this is not a measured
accuracy on real data. One gap is known: two ordinary customers of one supplier who use one customs agent at its list
price are flagged by R3, unless a third importer pays the same price (worked through in [docs/LIMITS.md](docs/LIMITS.md)).

## Would the usual audit pick have found them?

Run on the self-test economies above, so it compares ways of picking on patterns the checks were written for; written down before the run. The same four picks on the blind plants are in "The usual audit pick on the same plants" above. In each economy of the sweep, four ways a tax office often picks firms for audit
without looking at linked records choose as many firms as the worklist holds (16 of 2,000). Each uses only one
firm's own records. The returns in these worlds carry no amounts, so turnover and claims are read from the
firm's own bank lines and customs entries.

| Pick | How the 16 are chosen |
|---|---|
| Largest turnover | the 16 firms with the most money received into their own bank accounts in the year |
| Largest refund or input-credit claims | the 16 firms with the most purchases that earn input credit: money paid out of their own accounts plus the customs value of their imports |
| Sector rotation | this year's sector, drawn by lot from the sectors with at least 16 firms; 16 of its firms drawn at random |
| Random draw | 16 firms drawn at random from the whole register |

The draws use their own seed (`usual-pick:<economy seed>`), never the world's. A hidden pattern counts as reached
when the pick includes at least one of its firms. That is generous: auditing one firm on its own records does not
show a link it left off its return. The result is counted next to the checks' result on the same self-test.

Result (the same sweep, `results/sweep-after-fixes.json` → `summary.usualPick`; 644 firms picked by each way, about 16 in each of 40
economies; the Kaggle run with the run-1 checks gave the same counts):

| Way of picking | Hidden patterns reached |
|---|---|
| Tracelink's nine checks (self-test) | all |
| Largest turnover | 0 of 360 |
| Largest refund or input-credit claims | 0 of 360 |
| Sector rotation | 5 of 360 (all of the pattern's firms in 1) |
| Random draw | 8 of 360 (all of the pattern's firms in 2) |

In these economies none of the firms behind the hidden patterns is among the largest by money received or by
purchases, so picks by size pass them by; a draw reaches about what chance gives (16 of 2,000 firms). These are made-up economies; see
[docs/LIMITS.md](docs/LIMITS.md), "What a flag does not tell you", for what the numbers can and cannot show, and two
worked examples where the checks are wrong.

## The case brief starts an information request

"Brief me" on a case page (or `python -m agent.brief NV-T-047`) writes the brief in three parts:

1. **What our records show**: the checks that fired and the links found, each line citing its records.
2. **What the firm may say**: lawful explanations the firm could give (a nominee director, a declared group, ordinary
   trade at market prices), labelled as possibilities, each citing the records that would bear it out or rule it out.
3. **What to ask the firm**: the questions and the documents to request, ready to copy into an information request.

With a model key, the agent writes all three; without one, they come from the checks. Either way every line must cite records, and every cited id is looked up in Relate before the line is shown: a line
that cites no record, or any record that is not in the store, is removed with the reason (`agent/brief.py`, `verify`).
"Check the brief's sources" on the page opens every cited record again (`GET /api/sources`, or Relate in the browser
on the static site) and runs one labelled made-up claim, citing `PAY-99999`, through the same check, so the officer
sees it removed: nothing reaches the request without a record.

### Brief me follows the same steps every time, and each run is kept in the case's graph

Brief me is not a free agent loop. It walks a short, fixed list of steps written down in
[`agent/procedures/brief.yaml`](agent/procedures/brief.yaml), and a small runtime (`agent/runtime.py`) refuses any
other move:

1. **Read the case's records** with fixed read-only Cypher (no model): the register entry, the checks that fired and
   their records, the linked parties, the money in and out.
2. **Write the draft**: one model call, no tools, that sees only those records and must cite them.
3. **Check every line against its records** (`verify` and `agent/facts.py`, as above).
4. Every line held up → **hand the brief to the officer**. Some failed → **fix those lines once** (one more model call
   on the failed lines only, with the reason each failed) and check them again; still failing → the brief written from
   the checks. Nothing held up, or the model errored, timed out or answered empty → **the brief written from the
   checks**, labelled as such.

Each step gets only the values the file names for it, no step runs twice, so a brief costs one or two model calls.
Every run is written into the case's own Relate copy (`cases/<ref>.rl`, never the office store) as a small graph:
`(:AgentRun)-[:FIRST]->(:StepRun)-[:THEN]->(:StepRun)…`, each `(:StepRun)-[:OF_STEP]->(:Step)` of the
`(:Procedure)`, and `(:StepRun)-[:READ]->(record)` for every record the step read or cited. No prompts, model text or
keys are stored. Two plain Cypher files ask the trace questions: which run took which path
([`run-path.cypher`](agent/procedures/run-path.cypher)) and which moves the steps allow that no run has taken yet
([`untaken.cypher`](agent/procedures/untaken.cypher)); `python -m agent.trace cases/NV-T-047.rl` prints both. The
seal of a case copy covers its runs too. On the case page, "How the agent worked" under the brief shows this run's
steps with their time and how many records each read (steps not needed are greyed); pick a step and the records it
read light up in the drawing.

"Ask the agent" walks its own fixed steps ([`agent/procedures/ask.yaml`](agent/procedures/ask.yaml)). The model
writes no Cypher: it picks up to three of seven fixed read-only questions (payments between two parties, people on
both registers, customs entries from one supplier, who shares an address or account, register names one slip of the
pen away, the price other importers declare, the shortest chain of records between two parties) and fills in the
case's ids. Code runs them with a row cap. The guard checks every line and the summary against their records and
removes any line that calls something fraud, evasion or concealment. If no question fits, or no line holds up, the
page says "The records Tracelink holds do not answer this", with what is missing. An answer is labelled "AI draft: a
lead to check, not a finding", with the model and the time, and never goes into the information request. Each run is
kept in the case copy like Brief me's.
On 30 questions with known answers, Ask got 16 of 20 answerable ones right, 1 wrong and 3 not answered, and declined
all 10 the records cannot answer; [docs/ASK.md](docs/ASK.md) has the fix that run led to and what is not checked.
Every line Brief me or Ask delivers is checked against seven writing rules kept as nodes in the case copy, by one
Cypher `=~` query; a line that breaks one gets a mark, never a cut ([docs/WRITING.md](docs/WRITING.md)).

Brief me reads where the worklist and the case copy come from: the office store (Neo4j when it runs, else
`data/demo.rl`), through the same office reader, not a file of its own. A line may cite only the case's firms and the
records its fixed reads returned; any other id is refused before it is looked up. A cited record that is not in the
case copy is copied into it before the check, marked with where it came from (`pulledFrom`), when (`pulledAt`) and a
sha256 of what it said (`pulledSha256`), so the facts check, the sealed case file and a reviewer all see the same
records ([`tracelink/pull.py`](tracelink/pull.py)); "Get changes" pulls such records in again. The trace keeps the two
apart: `readOffice` and `pulled` on each step, and `READ {from: "copy" | "office"}`. "How the agent worked" says which
records were pulled in. The copy holds the case firm two steps out, so on the demo world this rarely happens.

Measured with the live key on the demo world, one firm per check (`python -m agent.measure_procedure`,
[results/brief-procedure.json](results/brief-procedure.json), 3 Dec): Gemma (`gemma-4-31b-it`) did not answer at all
that day, so every brief came from the backup `gemini-3.5-flash-lite`. The steps: 9 of 9 briefs from the model, 2.2
model calls per brief (one of them the refused Gemma try), median 30 s, 2 briefs needed their one fix and both fixes
held up, 41 lines kept and none removed in the end. The old free loop on 7 of the same firms (the call budget ran out
before the last 2): 5.0 calls per brief, median 27 s, one brief with no finding at all, 22 lines kept and 3 removed. Nine
firms are a small sample; the times depend mostly on the model service.
On 4 Dec, through the running app, Brief me on the same nine firms took 5 s at the median and 1.1 model calls, and an
unchanged case showed its last brief again, dated, with no model call. Agent requests from several tabs wait their turn
instead of failing. [docs/LIVE-MODEL.md](docs/LIVE-MODEL.md) has every button's numbers and what still does not work.

Point at a line of the brief (hover, tap, or Tab and Enter) and the records it cites light up in the case drawing beside
the brief; everything else fades. A line about the payments between two firms lights those two firms and the payment
lines between them, not the shared director or the address. Press the line again, or Esc, to clear. On a phone the
drawing is small, so the tap opens the line's record list instead (kind, payer → payee, amount, date). The page matches
each cited id to the drawing's lines and dots (`web/src/claimPoint.ts`; mirrored and tested in
`tests/test_claim_point.py` for every flagged firm). It works the same with the live agent and the offline brief.

A real record is not enough either. Every line's facts are checked against the records it cites (`agent/facts.py`):
the amounts and dates written in the line, and the facts the agent states in structured form (amount, date, payer →
payee, who directs or owns which firm, how many records). A line saying "paid 900,000 XTS" that cites a real payment of
59,643 XTS is removed with the reason in plain words: "says 900,000 XTS; the records show 59,643 XTS". Amounts match
within 1% (the agent rounds), against one record or the cited records' totals; dates must be on a cited record; a payment
must really go from that payer to that payee; a directorship must be a cited register row. The brief shows "N claims
checked against the records" and lists any line removed. The offline brief passes by construction; the tests stub the
model with right, wrong-amount, wrong-party, wrong-date, wrong-director and wrong-count claims (`tests/test_facts.py`).

## How the case agent did: `python -m agent.measure`

The checks are measured on 40 economies; the agent that drafts the brief is measured here, with a live model. The
measure briefs, one brief each, the first firm of each of the 9 planted cases, the first firm of each of the 9 lawful
lookalikes (the same pattern, but declared or within lawful bounds) and 4 ordinary firms drawn by seed from those no
check flags, all in the demo world (seed 7). Which firm is which comes from rebuilding the world in memory, as the
self-check does; the agent never sees it. It counts the claims the agent wrote, how many the record and fact check kept,
and why the rest were removed; and, from the brief's own yes/no "does the firm have something to explain?", how many
planted cases got a question and how many lookalikes or ordinary firms were wrongly given one.

Result (2 Dec 2026, run 4 of 5; the configured model, Gemma 4 31B, answered 503 every time, so all 22 briefs came
from the fallback, gemini-3.5-flash-lite):

| | |
|---|---|
| Briefs answered | 22 of 22 |
| Claims written | 73 |
| Kept: every record exists and every fact matches | 67 |
| Removed: cited a record that is not there | 0 |
| Removed: a fact the records do not show | 6 (four "13 returns" or "6 payments" citing 2; two amounts no cited record gives) |
| Planted cases the agent says have something to explain | 8 of 9 |
| Lookalikes the agent says have something to explain | 0 of 9 |
| Ordinary firms the agent says have something to explain | 0 of 4 |

The miss is the same in runs 3, 4 and 5: on the shared-address case (R5, Tamarind Agri and Saffron Packaging) the agent
lists the shared address and the payments both ways, cites them, and then calls it ordinary trade. The finding is in the
brief; its yes/no is wrong. The officer reads the records either way, which is why the brief is a draft.

A small sample: one world, one seed, 22 firms. The result is in `results/agent-measure.json` (counts, model names,
date, every line kept or removed with its records and reason; no prompts, no key). Run it with your own key in `.env`;
it makes 22 briefs of a few model calls each, which a free key's daily quota can cut short.

The first four runs were also a test of the checker, and found five places where it removed a line that was right.
Each is fixed, with a test (`tests/test_facts.py`): the agent named a payer and payee by their bank accounts
(`ACC-0061 paid ACC-0062`); wrote "the period ending 2025-12-31" for a return filed on 2026-01-15; cited a customs
entry by its source row (`customs:CUS-00035`); quoted the amount a withholding return reports for a payee; and added up
two tax account entries. The numbers above are run 4's lines checked again, without the model, by the checker after
all five fixes (`python -m agent.measure --rescore results/agent-measure.json`); run 5, after the fixes, stopped at the
key's daily quota after 7 briefs. Every removed line is kept in the results file with its text, records, facts and
reason, so anyone can judge whether the agent or the checker was wrong.
The earlier runs' counts are kept there too (`earlierRuns`), because the model does not answer the same way twice:
planted cases given a question 9, 9, 8, 8 of 9 in runs 1–4; lookalikes or ordinary firms wrongly given one 0, 0, 1, 0.

## One firm, many spellings

Customs, the banks and the company register each keep their own copy of a trader's name. In the demo, Pine
Trading's bank keeps it as "PIE TRADING"; customs typed Harbor Packaging as "AHRBOR PACKAGING" on two entries. Type
either into the search on the Graph page and the right taxpayer comes first, with the record that says why.

One Relate full-text index covers every copy (built in `world/generate.py`, queried in `tracelink/names.py`):

```cypher
CREATE FULLTEXT INDEX names FOR (n:Taxpayer|Person|ForeignParty|ClearingAgent|Declaration|BankAccount)
       ON EACH [n.label, n.importerName, n.holderName]
CALL db.index.fulltext.queryNodes('names', 'ahrbor~ AND packaging*') YIELD node, score
```

A spelling counts for a taxpayer only when a record ties it there: the register itself, a customs entry (it quotes the
importer's tax number), or a bank account the bank lists as the taxpayer's (bank records carry no tax
number; an account two parties hold ties its spelling to neither). Two register entries with the same name are never
merged: they come back side by side with the reason ("Same name as NV-P-363, another person on the register. Kept
apart: different person ids, and they share no firm, bank account, address or director."). The agent and the MCP
server have the same search as the tool `find_name`.

On a 600-firm world (`tests/test_names.py`): every misspelt register name is found by its right name, every customs
and bank spelling finds its taxpayer in the first three (the test samples one in five; `TRACELINK_FULL=1` runs
all, and full runs on seeds 7 and 23 missed none), and every pair of namesake directors stays two people.

## The bigger system: the office finds cases, Relate is where each one is worked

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

### Each case gets its own Relate file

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
The copy also carries record linkage ([docs/LINKAGE.md](docs/LINKAGE.md): how a pair is scored, and its blind
result): the entity over each register entry, and each possible same-entry match. A
match that reaches an entry outside the copy brings that entry and its firm in, marked as pulled. What the copy
leaves out: [docs/LIMITS.md](docs/LIMITS.md#what-the-numbers-cannot-show).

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

### Anyone can check a closed case again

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

### A closed case checks itself again when a record it rested on changes

A sealed case keeps every record it rested on. When the office store receives an amendment to one of them (an
amended return, a reversed invoice, a corrected director record, a moved bank account), the case runs its checks
again on a throwaway copy with the change applied. The worklist then says "Still holds", or "No longer holds" with
what changed, on which date and which finding it removed; the sealed file never changes.

```bash
python -m tracelink.recheck --apply-all --demo   # close NV-T-047 or NV-T-048 on its case page first
```

How it works, and what it does not do yet: [docs/RECHECK.md](docs/RECHECK.md).

### The agent suggests links on the case copy; the checks say what they would change

The case copy is the only place the agent may write, and only guesses, through two narrow tools:
`propose_link` (a person or party DIRECTS or OWNS a firm, a firm HOLDS an account or is LOCATED_AT an address).
That two register entries are one comes only from record linkage, never from the agent. Each guess must cite
records that are in the copy and give a one-line reason; it is stored as a `:Guess` node with no `id` and no links,
so no check, search, record card or brief ever meets it. The agent's own Cypher on the copy stays read-only: any
write clause or procedure call is refused before it runs. After each guess the server, not the agent, loads the
copy into a throwaway in-memory Relate graph, makes the guess real there, works out the shared-director/address/
account/agent links again and reruns the nine checks: "Bluewater Supply Co may own part of Kite Motors → R2 Foreign
owner ships goods in would also be raised for Kite Motors". A guess can also make a finding go ("Elm Minerals and
Zephyr Pharma may be one firm → R4 no longer raised"); the case page says to check the records first. What the agent
says a check does counts for nothing. With no model key (and on the no-install demo, where the same rules run in the
browser) a scripted set of suggestions for the demo cases goes through the same tools (`agent/offline_guesses.json`).

```bash
python -m agent.propose NV-T-043      # the case copy, then the agent's suggestions and what each would change
```

### The officer decides, and the agent must listen

Each suggestion on the case page shows what in the copy argues against it ("each has its own tax number and files its
own returns", "registered at different addresses", "two other people are also called …") and the records it rests on.
Accept stays off until the officer has opened every one of those records; accept or reject needs a one-line reason.
Each decision is one line appended to the review ledger, `cases/ledger.jsonl` (who, when, the case, the guess, the
records with a fingerprint of each, the decision, the reason). A rejection is kept as a fact about two records
("NV-T-047 is not NV-T-048"), never a mark against a person, and it holds on every later case: the propose tool
refuses the same guess in code, by the two records' keys, and hands the agent the officer's reason. No prompt line
asks the agent to remember. Before a decision is written the cited records are read again from the office store; if
one changed since the copy was made, the decision waits and the page offers "Get changes". On the no-install demo
the ledger is kept in the browser's local storage.

Try it: open NV-T-047, ask the agent, open the three records under "Elm Minerals and Zephyr Pharma may be one firm",
reject it with a reason, then open NV-T-048 and ask the agent there: Tracelink refuses the guess with your reason.

### Several explanations, side by side

The same records can have a lawful reason or an unlawful one. On a case page, "What the records say about each
explanation" names three to five (for two firms: one owner behind both, not declared; related and declared; ordinary
trade; one business under two names; a takeover leaving tax unpaid; a loan and its repayment. For a party abroad:
owned from abroad, undeclared; money moved abroad beyond the goods; ordinary purchases at the supplier's price; fees
with tax withheld). With a model key the agent picks which to test, always at least one lawful one; without one the
scripted list is used. The server then makes one throwaway in-memory Relate copy of the case copy per explanation, in
parallel (one connection per worker thread), adds that explanation's guess to it (an undeclared director or owner, or
two firms merged), reads the records that bear on it (plain read queries in `tracelink/explanations.json`), runs the
facts checker on every line and the nine checks on the copy, and deletes the copy: "4 throwaway copies, built and
checked in 0.1 s, then deleted". The page lists, per explanation, the records for it, the records against it and what
no record shows, in a fixed order. No winner, no ranking, no score: in a trial with 50 analysts, tools that named the
most likely explanation did not improve their judgement. The no-install demo runs the same catalogue on in-memory
copies in the browser.

Does a one-sided table mean anything? `python -m world.blind.explanations` ran the scripted explanations on 418 firms
(the first firm of every blind plant in both runs, and the demo's planted cases and lookalikes), 1,892 throwaway
copies. "Holds up" = at least one record line for it and none against; it is counted here only, never shown on a case
page (`results/explanations-measure.json`):

| Firms | An unlawful explanation holds up | A lawful one holds up | Only the unlawful side holds up |
|---|---:|---:|---:|
| Blind run 1: schemes | 95 of 100 | 58 of 100 | 37 of 100 |
| Blind run 1: lawful lookalikes | 77 of 100 | 77 of 100 | 20 of 100 |
| Blind run 2: schemes | 89 of 100 | 51 of 100 | 42 of 100 |
| Blind run 2: lawful lookalikes | 77 of 100 | 75 of 100 | 19 of 100 |
| Demo: planted cases | 8 of 9 | 4 of 9 | 4 of 9 |
| Demo: lookalikes | 5 of 9 | 6 of 9 | 2 of 9 |

The records alone rarely settle it: for about three in four lawful lookalikes an unlawful explanation holds up, and a
lawful one does too. Only the unlawful side holds up about twice as often for a scheme (37 and 42 of 100) as for a
lawful firm (20 and 19 of 100), which is still one lawful firm in five. So the table is a guide to what to
ask the firm, not a finding. Records Tracelink does not hold (loan agreements, contracts, invoices between local firms)
show as missing, so lawful explanations that rest on them can look weaker than they are.

Try it: open NV-T-047 and press "Test the explanations".

## The model

Every store Tracelink writes follows one model: 18 record types (firms, people, parties abroad, agents,
addresses, bank accounts, customs entries, invoices, payments, three kinds of return, ledger entries, the
linkage layer and amendments) and 23 link types. A script builds the seed-7 world, reads back every type, field,
value type and code value the code wrote, and writes `model/tracelink.ttl` (OWL), `model/tracelink.shapes.ttl`
(SHACL) and [docs/MODEL.md](docs/MODEL.md), which lists them in plain words. The files are never edited by hand,
and a test fails when the code writes or names a type they lack.

The same model goes into `data/demo.rl` and every case file as Relate's own ontology document, so Relate itself
refuses a write that breaks a type, and the seal records the model version
([what Relate enforces](docs/MODEL.md#what-relate-enforces)).

```bash
python -m tracelink.model --validate examples/case-file/NV-T-047/NV-T-047.rl   # check a case file against it
python -m tracelink.ontology --get examples/case-file/NV-T-047/NV-T-047.rl     # the model version Relate keeps in it
```

## Relate features used

- Single-file stores (`data/demo.rl`), opened read-only for the app, the agent and the MCP server: Relate refuses writes.
- A Relate file per case (`cases/<ref>.rl`), copied from the office store, one writer thread each, sealed by fingerprint.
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
reads "Relate in your browser · 1,745 nodes · 1,993 links · 9 checks in N ms". The Graph page's search, expand and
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

## Investigate Norvale from any MCP client

Two MCP servers, both read-only. Tracelink's reads the office store, as the app does; Relate's reads a Relate file. `.mcp.json` in this folder lists both, so Claude Code picks them
up when started here (run it with this repo's Python environment active).

| Server | Start | What a client gets |
|---|---|---|
| `relate` (Relate's own) | `relate serve --mcp stdio --database data/demo.rl --read-only` | `read_cypher`, `get_schema` on the graph. Needs the relate CLI. |
| `tracelink` (this repo) | `python tracelink/mcp.py --store data/demo.rl` | The case work, Python only (`pip install -r requirements.txt`). |

Tracelink's tools read the office store: Neo4j over Bolt in read transactions when it runs and holds the demo
world, else `data/demo.rl` opened read-only (`--office off` keeps it on the file). Either way the store refuses every
write; `initialize` and `schema` say which store answers.

| Tool | Answers |
|---|---|
| `worklist` | This month's cases, ranked by the money behind them, with firm names and slot or queue |
| `case` | One case: each check that fired, why, what to ask, what to rule out, its record ids and its Cypher |
| `taxpayer`, `money`, `record` | A firm's register details, its payments by counterparty, any record with its neighbours |
| `find_name` | A firm, person or foreign party by name as the register, customs or a bank wrote it, with the records that tie each spelling to it |
| `checks` | The nine checks, or one check's Cypher file and the parameters it runs with |
| `connection_path` | The shortest chain of records between two firms (Relate `shortestPath`, register rows and payments only) |
| `cypher`, `schema` | Your own read-only Cypher; labels, link types, the window and the money floor |
| `verify_refs` | Which of the ids an answer cites are records in the graph, with a card for each |

The prompt `investigate_case` asks for a brief on one case with every claim cited and checked.

Claude Code, from this folder: `claude mcp add tracelink -- python tracelink/mcp.py --store data/demo.rl`.
Claude Desktop (`claude_desktop_config.json`), Cursor and others take the same command with absolute paths:

```json
{
  "mcpServers": {
    "tracelink": {
      "command": "/path/to/tracelink/.venv/bin/python",
      "args": ["/path/to/tracelink/tracelink/mcp.py", "--store", "/path/to/tracelink/data/demo.rl"]
    },
    "relate": {
      "command": "relate",
      "args": ["serve", "--mcp", "stdio", "--database", "/path/to/tracelink/data/demo.rl", "--read-only"]
    }
  }
}
```

Asked "Brief me on case NV-T-047+NV-T-048 with record ids for each claim, verified with verify_refs, and show how the
two firms connect", a client called `worklist`, `case`, `record`, `connection_path` and `verify_refs`. It answered that
Rosa Lima (NV-P-047) directs both Elm Minerals and Zephyr Pharma (`company-register:NV-T-047:NV-P-047`,
`company-register:NV-T-048:NV-P-047`), that the two paid each other 278,721.75 XTS in six payments marked "Goods
supplied" (PAY-00077 to PAY-00082), and that neither declares the other. It gave a nominee director and a declared
group as lawful explanations to rule out. Every id it cited was a record.
