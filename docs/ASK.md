# How Ask the agent did: `python -m agent.measure_ask`

Ask answers an officer's question about one case. The model writes no database query. It picks up to three of seven
fixed read-only questions, code runs them on the records, and the model words an answer from what they returned. A
line whose amount, date, payer, director, owner or count does not match the records it cites is removed, and the
officer sees why. When the records do not answer the question, Ask says "The records Tracelink holds do not answer
this" and names what is missing.

We asked it 30 questions on the demo world (seed 7) on 3 December 2026. The questions and their answers come from the
world script, which knows what it wrote. Twenty can be answered from the fixed questions, such as how much two firms
paid each other, who directs both, which customs entries came from one supplier, who shares an address or account,
and the median value per unit other importers declare. Ten cannot. They ask about a loan, a contract, intent, emails,
staff, an auditor, land, imports in 2019, and peer prices for goods fewer than five firms import.

| | Asked | Right | Wrong | Not answered |
|---|---|---|---|---|
| Answerable from the records | 20 | 16 | 1 | 3 |
| Not answerable from the records | 10 | 10 (said so) | 0 (answered anyway) | |

The model was `gemini-3.5-flash-lite`; Gemma 4 31B, the configured first choice, took four of the first calls (Q21, Q25, Q27, Q28) when it was not busy. The run took
50 model calls. Each question was asked once. The plan was to ask each one twice within 60 calls, but one pass used 50.

**Scoring.** An answerable question is right when the lines Ask keeps carry the known answer: the totals, the person,
the customs entries, the other parties or the median. It is wrong when Ask answers without it, and not answered when
Ask says the records do not answer it. We count wrong as worse than not answered. A wrong answer costs the officer
time and trust. "The records do not answer this" costs one more question.

## What went wrong, and what changed

- **Peer prices could not pass the check (Q18, Q19, Q20).** The median other importers declare is worked out over
  the whole office and is not in any one record. The check removed every line that stated it. In Q18 Ask kept only
  the firm's own value per unit, so the answer left out what was asked and was scored wrong. In Q19 nothing was left.
  In Q20 the model's reply was not in the form asked. The fix: the peer price is kept in the case copy as a setting
  with an id (`setting:peer-price:<hs>`). A line that cites the setting may state its median, and a line that cites
  customs entries may state their value per unit. Asked again after the fix, all three were right.
- **Q12 is still not answered.** Ask removed every line, saying the cited records carry no amount. Before the fix the
  reason named the checks' money floor, which was confusing. The removed lines now keep their record ids, so the next
  run can show which records were cited.
- **One of the ten declines was not a choice.** In Q25 (emails between two firms) Gemma's reply was not in the form
  asked, so Ask said the records do not answer it. That is the right outcome, but the model did not decide it.

With the fix, 19 of the 20 answerable questions were right across the two runs. This combines a first run with a
re-ask of only the four it missed, so it is not one clean run. The next full run should ask all 30 again.

## What is not checked

- Whether each cited record is the right one for its line. The check confirms the records exist, were returned by
  this run's fixed questions, and carry the amounts, dates, payers and directors the line states.
- Claims that something is absent ("they made no other payments"). Nothing in a record can confirm an absence.
- Questions about register names one slip of the pen apart, and the shortest chain between two parties. This world
  has no near-names, and a chain can have several right answers, so the measure leaves both out.

## Reads beyond the case

When Ask needs a record outside the case, such as another spelling of a director's name, the usual price for the
goods, or a path between two firms, it does not query the office store freely. It picks one of the fixed read-only
questions, which start from the case's own firms and return at most 50 rows. Tracelink's code finds name candidates
and works out peer prices over the whole office store. The agent can only report them, or propose "these may be one
person", and the officer decides. Every office record the agent cites is copied into the case file with the time it
was read, so the sealed case shows what the agent saw. Peer prices are refused when fewer than five importers bring
in the same goods. Name matching uses a one-letter rule, not a trained matcher, and has not been measured on real
registers. The demo world covers one year, so there is no history to read.

Ask's answers are AI drafts: "a lead to check, not a finding". They cannot be copied into a request to a firm, and
every run is kept in the case copy. All data is synthetic.

## Run it

```
python -m agent.measure_ask --list          # the 30 questions and the answer key; no model calls
python -m agent.measure_ask                 # needs LLM_API_KEY in .env; at most 60 model calls
```

The results, with every kept and removed line and its reason, are in
[`results/ask-measure.json`](../results/ask-measure.json) (`afterFix` holds the re-ask). No prompt, model text beyond
the lines, or key is stored. In all, the first run, the re-ask and an earlier re-ask whose file was overwritten by
mistake used 66 model calls.
