# The blind test, written down before it runs

The nine cases in the demo world were planted by the same people who wrote the nine checks. Finding them is a
self-test: it shows the checks run and do what they were written to do, but it cannot show whether they find an
arrangement they were not written for. This page fixes the rules of a blind test **before any blind plant exists**.
It is committed on its own, so its date comes before the plants and the results.

## Who does what

- **The planter** is a fresh AI session that has never seen the checks, the check wording, the tests, the results
  or this page. It works in a scratch copy that holds only the world generator, with the demo's own planted cases
  taken out (they show the checks' shapes). It gets:
  - the record kinds and how to add them: taxpayers, people, foreign parties, clearing agents, addresses, bank
    accounts, customs entries, invoices, bank payments, tax returns, ledger entries, and the links between them;
  - that the records cover the calendar year 2025 and amounts are in XTS;
  - the ten arrangement families below and the lawful lookalike for each, in the plain words written here, with no
    amounts, percentages, day counts or other limits from the checks.
- It writes one seeded script, `world/blind/plants_<batch>.py`, that adds its plants to an economy after the
  ordinary firms are built, and an **answer key** (which firms belong to which scheme or lookalike, and the family).
  The key stays outside the repository; only its sha256 is committed, before any check runs on the blind worlds.
- **The builder** (the session that wrote the checks) then builds the worlds, runs the nine checks unchanged, opens
  the key and grades. It does not read the plant script to adjust anything.

## The ten arrangement families

Each is something a tax officer meets. The planter decides how to build each one: how many firms, which records,
how much money, which dates, and how hard it is to see.

| | Family | The arrangement | Its lawful lookalike |
|---|---|---|---|
| F1 | Foreign owner, undeclared | A foreign company owns part of a local firm and sells it goods or services, and the local firm's return declares no related party. Profit can be moved abroad through the price. | The same ownership and trade, declared as related on the return. |
| F2 | Common control, undeclared | One person directs or owns two local firms, the firms trade with each other, and neither declares the other as related. | The same, declared; or two firms with a common director that never trade with each other. |
| F3 | Fees to a related party abroad | Several local firms pay management fees, royalties or service charges to the same foreign party that is in fact connected to them, reported as an ordinary payee. | Several unrelated firms paying a genuine foreign service provider at normal rates, or a related party that is declared. |
| F4 | Shared premises or bank account | Firms that use the same premises or the same bank account trade with each other, and the connection is not declared. | Firms in a shared building or office park, or at their agent's address, that trade in the ordinary way. |
| F5 | Money going round | Money moves around a ring of local firms and comes back to where it started, to make turnover or claims look larger. | An ordinary supply chain where goods and money move on and do not come back. |
| F6 | Through a firm and out again | Money arrives from abroad and leaves for abroad again almost at once; the local firm keeps very little and does little else. | A freight forwarder, travel agent or buying agent that passes customers' money on and keeps a normal commission. |
| F7 | Successor firm | A firm stops filing with tax still owed, and a new firm run by the same people, or at the same place, or with the same account, carries on the business. | A business that is sold or closed with its tax paid, and a new firm that starts up afterwards. |
| F8 | Customs value below what was paid | An importer declares goods to customs at less than it really pays the supplier, and the difference is paid separately. | An importer whose bank payments are a little above the customs value for ordinary reasons (bank charges, exchange rates, separately invoiced freight). |
| F9 | Importers moving together | Two or more importers bring in the same goods from the same foreign supplier through the same clearing agent at the same price, because they act together or for one owner. | Unrelated customers of one popular supplier who happen to use the same agent and pay the list price. |
| F10 | Split invoices | A large sale or payment is split into many small invoices or payments, across dates or firms, so no single record looks large. | A genuine customer that pays an ordinary large bill in instalments. |

## How many

- **Worlds:** 5, built with `--firms 2000` (the same size as the 40-economy sweep), seeds **201, 202, 203, 204,
  205**. None of these seeds has been used before (the sweep used 1–40).
- **Plants per world:** each family twice as a scheme and twice as a lawful lookalike: 20 schemes and 20 lookalikes
  per world, **100 schemes and 100 lookalikes** in all. The planter's script varies them by seed.
- The demo's nine self-planted cases and their lookalikes are still inside each world (they come with every seed).
  They are left out of the blind grading, and listed separately.

## What counts

Every check result names the firms it flags (its members).

- **Caught:** some check result flags at least one firm of the scheme; for a scheme of two or more firms, one result
  must flag at least two of its firms (so the link itself is found, not just one firm). Any of the nine checks may
  catch any family.
- **Touched:** a scheme not caught, but at least one of its firms is flagged by some result. Reported, never counted
  as caught.
- **Missed:** neither caught nor touched.
- **Lookalike wrongly flagged:** the same rule as caught, applied to a lawful lookalike. Touched lookalikes are
  reported too.
- **Ordinary flags:** check results whose members include no blind plant, no blind lookalike, and none of the demo's
  self-planted firms: firms of the ordinary economy questioned for no planted reason.
- Every miss and every wrongly flagged lookalike is explained in an officer's words: what the check does not look at,
  or what made a lawful arrangement look like a scheme.

## The prediction, made now

What we expect each check to find among the blind plants, per family, as a range out of 10 schemes (two per world,
five worlds). The checks were written for their own pattern; the planter will build each family its own way, so
many will fall outside a check's exact shape (a ring of four firms instead of three, a payment split in two, a
missing return, an owner holding through a relative).

| Family | Check expected to catch it | Schemes caught (of 10) | Lookalikes wrongly flagged (of 10) |
|---|---|---|---|
| F1 Foreign owner, undeclared | R2 (foreign owner ships goods in) | 4–9 | 0–2 |
| F2 Common control, undeclared | R4 (common director, trade) | 6–10 | 0–2 |
| F3 Fees to a related party abroad | R1 (shared foreign payee) | 2–7 | 0–2 |
| F4 Shared premises or bank account | R5 (shared address or account, trade) | 5–9 | 1–7 |
| F5 Money going round | R6 (circular flow) | 3–7 | 1–6 |
| F6 Through a firm and out again | R7 (pass-through) | 4–8 | 1–6 |
| F7 Successor firm | R8 (new firm takes over) | 5–9 | 0–2 |
| F8 Customs value below what was paid | R9 (paid far more than the customs value) | 3–8 | 0–5 |
| F9 Importers moving together | R3 (same agent, supplier, goods, price) | 4–8 | 3–8 |
| F10 Split invoices | none is written for it | 0–3 | 0–1 |
| **All** | | **40–75 of 100** | **6–40 of 100** |

- **Ordinary flags:** 0–5 over the five worlds (the 40-economy sweep had none; blind plants can pull an ordinary
  firm into a result, which then counts as touching a plant, not as an ordinary flag).
- **The demo's self-planted cases:** all 9 caught in each world and their lookalikes left alone, as in the sweep.

A score below 100% is expected. The point of the test is to see where the checks stop.

## Rules after the run

- The checks are **not tuned** on these plants. The nine checks, their limits and the grading rule stay as they are
  for this result.
- Any later change to a check is reported as a **second blind run**: a new planter session, new seeds, new plants,
  graded by the same rules, with both results shown.
- The family list, the counts, the grading rule and the predictions on this page are not edited after the plants
  exist. Mistakes found later are noted below this line with a date, not fixed in place.
- The results go in `results/blind.json` (caught, touched, missed, lookalikes flagged and ordinary flags, per family
  and per check), with the plant script, and on the About page and README as the blind result. The self-test figure
  (the demo's planted cases found in all 40 economies) is shown at most once, labelled as a self-test.
- The data stays synthetic: no open tax, customs or bank data of this kind exists.
