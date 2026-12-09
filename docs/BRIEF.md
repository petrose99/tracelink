# The case brief and the agent's fixed steps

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

## Brief me follows the same steps every time, and each run is kept in the case's graph

Brief me is not a free agent loop. It walks a short, fixed list of steps written down in
[`agent/procedures/brief.yaml`](../agent/procedures/brief.yaml), and a small runtime (`agent/runtime.py`) refuses any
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
([`run-path.cypher`](../agent/procedures/run-path.cypher)) and which moves the steps allow that no run has taken yet
([`untaken.cypher`](../agent/procedures/untaken.cypher)); `python -m agent.trace cases/NV-T-047.rl` prints both. The
seal of a case copy covers its runs too. On the case page, "How the agent worked" under the brief shows this run's
steps with their time and how many records each read (steps not needed are greyed); pick a step and the records it
read light up in the drawing.

"Ask the agent" walks its own fixed steps ([`agent/procedures/ask.yaml`](../agent/procedures/ask.yaml)). The model
writes no Cypher: it picks up to three of seven fixed read-only questions (payments between two parties, people on
both registers, customs entries from one supplier, who shares an address or account, register names one slip of the
pen away, the price other importers declare, the shortest chain of records between two parties) and fills in the
case's ids. Code runs them with a row cap. The guard checks every line and the summary against their records and
removes any line that calls something fraud, evasion or concealment. If no question fits, or no line holds up, the
page says "The records Tracelink holds do not answer this", with what is missing. An answer is labelled "AI draft: a
lead to check, not a finding", with the model and the time, and never goes into the information request. Each run is
kept in the case copy like Brief me's.
On 30 questions with known answers, Ask got 16 of 20 answerable ones right, 1 wrong and 3 not answered, and declined
all 10 the records cannot answer; [ASK.md](ASK.md) has the fix that run led to and what is not checked.
Every line Brief me or Ask delivers is checked against seven writing rules kept as nodes in the case copy, by one
Cypher `=~` query; a line that breaks one gets a mark, never a cut ([WRITING.md](WRITING.md)).

Brief me reads where the worklist and the case copy come from: the office store (Neo4j when it runs, else
`data/demo.rl`), through the same office reader, not a file of its own. A line may cite only the case's firms and the
records its fixed reads returned; any other id is refused before it is looked up. A cited record that is not in the
case copy is copied into it before the check, marked with where it came from (`pulledFrom`), when (`pulledAt`) and a
sha256 of what it said (`pulledSha256`), so the facts check, the sealed case file and a reviewer all see the same
records ([`tracelink/pull.py`](../tracelink/pull.py)); "Get changes" pulls such records in again. The trace keeps the two
apart: `readOffice` and `pulled` on each step, and `READ {from: "copy" | "office"}`. "How the agent worked" says which
records were pulled in. The copy holds the case firm two steps out, so on the demo world this rarely happens.

Measured with the live key on the demo world, one firm per check (`python -m agent.measure_procedure`,
[results/brief-procedure.json](../results/brief-procedure.json), 3 Dec): Gemma (`gemma-4-31b-it`) did not answer at all
that day, so every brief came from the backup `gemini-3.5-flash-lite`. The steps: 9 of 9 briefs from the model, 2.2
model calls per brief (one of them the refused Gemma try), median 30 s, 2 briefs needed their one fix and both fixes
held up, 41 lines kept and none removed in the end. The old free loop on 7 of the same firms (the call budget ran out
before the last 2): 5.0 calls per brief, median 27 s, one brief with no finding at all, 22 lines kept and 3 removed. Nine
firms are a small sample; the times depend mostly on the model service.
On 4 Dec, through the running app, Brief me on the same nine firms took 5 s at the median and 1.1 model calls, and an
unchanged case showed its last brief again, dated, with no model call. Agent requests from several tabs wait their turn
instead of failing. [LIVE-MODEL.md](LIVE-MODEL.md) has every button's numbers and what still does not work.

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
