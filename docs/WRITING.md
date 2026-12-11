# Writing rules

Tracelink's agent writes lines that a tax officer reads and may copy into a letter. Seven short writing rules
apply to those lines. The rules live in [`agent/writing_rules.json`](../agent/writing_rules.json), in our own words.

## In the prompt

Brief me, Ask, the explanations and the proposals all add the same block to their prompts (`PROMPT` in
[`agent/style.py`](../agent/style.py)): say what the records show and cite them; give amounts, dates and record ids;
no claims that something is important; no hedging or unnamed sources; plain verbs; no closing summary; a check hit
is a reason to look, not proof.

## In Relate

After a Brief me or Ask run, the server writes into the case copy:

- each rule as a `(:WritingRule {key, version, title, pattern, reason})` node;
- each line the run delivered as an `(:AgentText {section, index, body})` node, linked from the run's deliver step
  by `WROTE`.

One query, [`agent/procedures/writing-check.cypher`](../agent/procedures/writing-check.cypher), then links each
line to every rule it breaks:

```cypher
MATCH (t:AgentText {run: $run}), (r:WritingRule {version: $version})
WHERE t.body =~ r.pattern
MERGE (t)-[:BREAKS]->(r)
```

The case page puts a "Wording" mark and the rule's reason under each line that breaks a rule. A mark never removes or
rewrites the line. The rules, the lines and the `BREAKS` links stay in the case copy, so a sealed case file holds the
rule version it was checked with, and "Get changes" rebuilds the links from the same rules.

To see which rules the agent breaks most on a case, run
[`agent/procedures/writing-most.cypher`](../agent/procedures/writing-most.cypher) on its copy, for example
`relate query --database cases/NV-T-047.rl < agent/procedures/writing-most.cypher`. The static site runs the same rules and query on Relate in the browser, on a throwaway
graph.

## In the information request

The information request leaves the office, so the same check applies to the brief's questions that can go into it.
In the draft request on the case page, each question shows its marks. A question that breaks the "judges the firm"
rule (words such as fraud, evasion, concealed, suspected) cannot be ticked, and the letter does not carry it: the
letter asks for facts and documents and accuses no one. Other marks are shown, and the officer decides whether to
send the question. The "Information request text" under the brief leaves out the same questions
([`web/src/letter.ts`](../web/src/letter.ts), `request_text` in [`agent/request.py`](../agent/request.py)).

The letter's fixed text, with the claim of every check that fires in the demo world, breaks no rule; a test runs it
through the same Cypher query (`tests/test_writing_rules.py`).

## What it cannot check

The query matches words. It cannot tell whether a line is specific or whether it cites the right records: the prompt
asks for that, and the facts check ([`agent/facts.py`](../agent/facts.py)) removes a line whose amounts, dates or
links do not match the records it cites. A rule can also mark a plain line by accident; the officer decides.
On the 16 flagged firms in the demo, the offline briefs break no rule. No live model run has been counted yet.
