# The agent's suggestions and the officer's decisions

## The agent suggests links on the case copy; the checks say what they would change

The case copy is the only place the agent may write, and only guesses, through one narrow tool:
`propose_link` (a person or party DIRECTS or OWNS a firm, a firm HOLDS an account or is LOCATED_AT an address).
That two register entries are one comes only from record linkage, never from the agent. Each guess must cite
records that are in the copy and give a one-line reason; it is stored as a `:Guess` node with no `id` and no links,
so no check, search, record card or brief ever meets it. The agent's own Cypher on the copy stays read-only: any
write clause or procedure call is refused before it runs. After each guess the server, not the agent, loads the
copy into a throwaway in-memory Relate graph, makes the guess real there, works out the shared-director/address/
account/agent links again and reruns the nine checks: "Bluewater Supply Co may own part of Kite Motors → R2 Foreign
owner ships goods in would also be raised for Kite Motors". A record-matching suggestion can also make a finding go ("Elm Minerals and
Zephyr Pharma may be one firm → R4 no longer raised"); the case page says to check the records first. What the agent
says a check does counts for nothing. With no model key (and on the no-install demo, where the same rules run in the
browser) a scripted set of suggestions for the demo cases goes through the same tools (`agent/offline_guesses.json`).

```bash
python -m agent.propose NV-T-043      # the case copy, then the agent's suggestions and what each would change
```

## The analyst decides, and the agent must listen

Each suggestion on the case page shows what in the copy argues against it ("each has its own tax number and files its
own returns", "registered at different addresses", "two other people are also called …") and the records it rests on.
Accept stays off until the analyst has opened every one of those records; accept or reject needs a one-line reason.
Each decision is one line appended to the review ledger, `cases/ledger.jsonl` (who, when, the case, the guess, the
records with a fingerprint of each, the decision, the reason). A rejection is kept as a fact about two records
("NV-T-047 is not NV-T-048"), never a mark against a person, and it holds on every later case: the propose tool
refuses the same guess in code, by the two records' keys, and hands the agent the officer's reason. No prompt line
asks the agent to remember. Before a decision is written the cited records are read again from the office store; if
one changed since the copy was made, the decision waits and the page offers "Get changes". On the no-install demo
the ledger is kept in the browser's local storage.

Try it: open NV-T-047, ask the agent, open the three records under "Elm Minerals and Zephyr Pharma may be one firm",
reject it with a reason, then open NV-T-048: the pair is no longer suggested and is listed under the pairs ruled out, with your reason.

## Several explanations, side by side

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
no record shows, in a fixed order. No winner, no ranking, no score: in a randomised trial with 50 analysts, those trained to weigh competing explanations used base rates less
([Dhami, Belton and Mandel, 2019](https://strathprints.strath.ac.uk/69049/)). The no-install demo runs the same catalogue on in-memory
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
