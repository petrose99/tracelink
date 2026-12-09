# One case, two parts: Prepare and Decide

A case opens in one of two parts. In **Prepare**, someone judges the possible links first: the record-linkage
matches and the agent's suggestions. In **Decide**, the officer answers the first question ("Is there a risk to
address?"), then writes the letter and closes the case. The parts are named for the work, not the person: one
person may do both, and on the demo one does.

## Which part a case opens in

A case opens in Prepare when a check on it is not yet trusted on its own, or when record matching lists a pair that
would change a finding. Otherwise it opens in Decide.

A check is trusted on its own when, in its latest blind run, it raised at least 5 planted schemes and at most 1 in
10 of everything it raised was lawful (a lookalike or an ordinary firm). A check with no blind run opens in Prepare.
Only blind runs move a check; officers' outcomes never do. On blind run 2 (`results/blind-2.json`):

| Check | Schemes raised | Lawful firms raised | Opens in | Why |
|---|---:|---:|---|---|
| R1 | 9 | 0 | Decide | |
| R2 | 8 | 0 | Decide | |
| R3 | 4 | 0 | Prepare | fewer than 5 schemes |
| R4 | 9 | 1 | Decide | |
| R5 | 3 | 0 | Prepare | fewer than 5 schemes |
| R6 | 4 | 0 | Prepare | fewer than 5 schemes |
| R7 | 6 | 0 | Decide | |
| R8 | 10 | 0 | Decide | |
| R9 | 6 | 3 | Prepare | 3 of the 9 it raised were lawful |

The two numbers live in `checks/routing-settings.json` and change only by a reviewed commit, never from the app.
`python -m tracelink.routing` writes `checks/routing.json` from them and the blind run; `--check` exits 1 when the
committed file differs from what the rule gives now. The routes go into the findings graph as `Setting` nodes, and
`checks/worklist.cypher` reads them to give each case its part. With no `routing.json` (a new office, new checks),
every case opens in Prepare. The worklist and the case page give the reason in plain words, for example "R9 often
raises firms that did nothing wrong (3 of the 9 it raised in our test)".

## Moving between the parts

- **Hand over** (Prepare → Decide) needs one line: what would show the case is wrong. Suggestions still waiting may
  be left open; they are listed, and never drawn, briefed or put in a letter. When nothing is left to judge, the page
  says "Next: hand over to Decide".
- **Send back** (Decide → Prepare) returns the whole case with a reason, and may name the judgment it questions.
- **Ask the agent** from Decide returns the case to Prepare, so its suggestions are judged before anyone acts on them.
- **Needs a new look**: after the hand-over, "Get changes" marks each accepted link whose records changed in the
  office since then. The case cannot close until it is sent back and judged again. A rejection holds office-wide and is
  not marked.
- **Close** happens only in Decide, after the first question is answered and at least one record of the case is
  opened. "No risk to address" answers the first question and closes in one move.

## Where it is kept

The part lives on the case copy's `CaseCopy` note, so it goes into the seal with the case: the part the case opened
in and why, who prepared it with their line, and who decided. Every move between the parts is one line in the review
ledger (who, when, from, to, why). A case copy made before cases had two parts has no part and closes as before.
The code is `tracelink/parts.py` (the moves) and `tracelink/routing.py` (the rule).

The no-install demo keeps no parts: it opens every case at Decide and says so on the case page. Run
`python server.py` to see both.
