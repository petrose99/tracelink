# How the case agent did: `python -m agent.measure`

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
