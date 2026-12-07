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
  and per check), with the plant script, and in the README and the app's footer as the blind result. The self-test figure
  (the demo's planted cases found in all 40 economies) is shown at most once, labelled as a self-test.
- The data stays synthetic: no open tax, customs or bank data of this kind exists.

## Blind run 2, written down before its plants exist (3 Dec 2026)

Blind run 1 (seeds 201–205, `results/blind.json`) caught 55 of 100 schemes and wrongly questioned 9 of 100 lawful
lookalikes, all of them importers buying from one supplier through one agent. Under the rules above, the checks were
then changed and are graded again only on **new plants**. The changes used only run 1's per-family explanation of
each miss (the `explained` sentences in `results/blind.json`) and an officer's reasoning about what the arrangement
looks like; the run-1 plant script was not used to shape them. They were committed (fe66de9) before this
section, and this section is committed on its own before any run-2 plant exists.

### What changed in the checks

| Check | Run 1 | Run 2 |
|---|---|---|
| R2 | a foreign owner that ships goods in through customs | a foreign owner that ships goods in **or is paid by the firm** (fees, royalties, charges), together at least the floor |
| R3 | same agent, supplier, goods and price | the same, **unless a third importer pays that supplier the same price** for the same goods (then it is a list price) |
| R4 | one person on the register of both firms | the same, **or two register entries whose names are one slip of the pen apart** (a letter dropped, doubled, added or two letters swapped, in a name part of five letters or more), said as "perhaps one person entered twice" |
| R6 | a ring of exactly three local firms, 90 days | a ring of **three to five** accounts, **one may be abroad**, at least two local firms, at most 45 days between legs and 120 days in all |
| R7 | one firm passes money from abroad to abroad, keeping under 2% | the same, **or the money passes through one or two more local firms** first, each step within 10 days, each keeping under 2% |
| R8 | the new firm registered after the old firm's last return, at least the floor unpaid | the new firm registered **within 6 months before or after** the last return, **at least half the floor** unpaid |
| R9 | payments matched to imports by the invoice number quoted on them | **everything the importer paid that supplier** in the year against the customs value of everything that supplier sent it, invoice number quoted or not |
| R1, R5 | — | unchanged |
| F10 | no check | still no check |

The checks as they were for run 1 are kept in `checks/run1/`.

### What stays the same

The ten families and their lawful lookalikes (the table above, given to the planter word for word), the planter's
isolation (a fresh session in a scratch copy holding only the world generator with the demo's planted cases taken
out; it never sees the checks, the tests, the results, this page, run 1's plant script or answer key), two schemes and
two lookalikes per family per world, `--firms 2000`, the grading rule, and the rules after the run.

### New

- **Seeds 301, 302, 303, 304, 305.** Unused so far (the self-test sweep used 1–40, run 1 used 201–205, the tests
  7, 11 and 23).
- **A new planter**: a different fresh session from run 1's, writing `world/blind/plants_b.py` and its own sealed key
  (only the key's sha256 is committed before any check runs).
- **The same plants graded twice**: by the checks in use and by the run-1 checks (`checks/run1/`). The difference
  is what the changes did on plants neither set of checks was written against.
- **Reported as it comes out**, even if worse than run 1. The checks are not changed on run 2's plants; a further
  change would need a run 3 under the same rules.

### The prediction, made now

| Family | Check expected to catch it | Schemes caught (of 10) | Lookalikes wrongly flagged (of 10) |
|---|---|---|---|
| F1 Foreign owner, undeclared | R2 | 6–10 | 0–2 |
| F2 Common control, undeclared | R4 | 6–10 | 0–2 |
| F3 Fees to a related party abroad | R1 | 5–10 | 0–2 |
| F4 Shared premises or bank account | R5 | 5–10 | 1–7 |
| F5 Money going round | R6 | 4–9 | 0–4 |
| F6 Through a firm and out again | R7 | 4–9 | 1–6 |
| F7 Successor firm | R8 | 4–9 | 0–3 |
| F8 Customs value below what was paid | R9 | 5–9 | 0–5 |
| F9 Importers moving together | R3 | 3–8 | 1–6 |
| F10 Split invoices | none | 0–3 | 0–1 |
| **All, checks in use** | | **55–85 of 100** | **5–35 of 100** |
| **All, run-1 checks on the same plants** | | **35–70 of 100** | **5–40 of 100** |

- **Ordinary flags:** 0–3 over the five worlds. The 40-economy self-test after the changes had
  2 ordinary flags (run 1's checks: 0), both R4: two different people whose names are one typo apart and whose firms trade (`results/sweep-after-fixes.json`, seeds 6 and 17).
- **The demo's self-planted cases:** all 9 caught in each world and their lookalikes left alone (the 40-economy
  self-test after the changes: 360 of 360, lookalikes 0 of 360).

## Blind record-linkage run 1, written down before its plants exist (6 Dec 2026)

The nine checks have their blind runs above. Record linkage (`world/linkage.py`: which register entries may be one
person, one firm or one party abroad) has so far been scored only on duplicates this project planted itself
(`results/linkage-selftest-*.json`: 4 of 4 and 36 of 36 duplicate directors joined, 0 of 4 and 0 of 36 unkeyed
payees abroad, no namesake joined). That is a self-test. Before it was frozen, the model for parties abroad was
changed twice after its first weights were seen. This section fixes a blind test for it. It is committed on its own, before any
blind plant exists.

### Frozen

- The settings as committed with this section: `world/linkage.py`, `SETTINGS_VERSION = "linkage-1"`. Three models
  (people on the company register; firms on the taxpayer register; parties abroad, register entries against the
  names banks wrote on accounts abroad), their field comparisons and levels, blocking rules, training blocks, the
  priors (2 in 100 entries a second entry; abroad, half the bank names a register party), u from random pairs
  (abroad, from register pairs), m by EM without labels.
- The cutoff: match weight **4.25** (Splink probability 0.95), fixed from Splink's own scale before any plant was
  seen. Entries joined by pairs at or above it, chains included, form one entity.
- The grader: `world/blind/linkage_grade.py`, as committed with this section.
- Nothing above changes after the plants exist. A change makes a new run 2 with new plants and new seeds.

### Who does what

- **The planter** is a fresh AI session. It has never seen `world/linkage.py`, its settings or cutoff, the demo's
  register stage (`world/registers.py`), its labels, the self-test results or this section. It works in a scratch
  copy that holds the world generator and `world/homes.py` only. It gets a brief in plain words: the kinds of mess
  real registers have, and that it chooses how many of each.
- It writes `world/blind/plants_linkage_a.py` with `plant(w, seed)`. The function adds entries to a built world
  (after every person has a home address) and returns the answer key. The key is a list of groups. A **same** group
  is entries that are one person, one firm or one party abroad. A **different** group is entries that look alike
  and are not the same. Each group carries a short word for the kind of mess.
- **The builder** (this project's session) builds the worlds, commits only the key's sha256, then scores once. It
  does not read the plant script to change anything.

### The worlds

- **Seeds 401, 402, 403, 404, 405**, `--firms 2000`. Unused so far.
- Each world: the ordinary economy for the seed, a home address for every person (`world.homes.add_homes`), then
  the planter's entries. The ordinary 2,000-firm economy already has about 3 in 100 directors sharing a name with
  someone else (different people); they are ordinary entries, not plants.

### What counts

- **Same group joined:** all its entries end in one entity at the cutoff. **Partly joined:** some do. **Not
  joined:** none do.
- **Different group wrongly joined:** any two of its entries end in one entity.
- **Wrong pairs:** every two entries in one entity that no same group says are one, split into pairs touching a
  planted entry and **ordinary** pairs (neither entry in the key).
- Reported overall, per kind of entry (person, firm, party abroad) and per kind of mess the planter named. Every
  not-joined same group and every wrongly joined different group gets its match weight in the result.

### The prediction, made now

| | Expected |
|---|---|
| Same groups joined: people | 55–85% |
| Same groups joined: firms | 30–70% |
| Same groups joined: parties abroad | 0–40% (the self-test joined none of its own) |
| Same groups joined: all | 40–75% |
| Different groups wrongly joined | 0–25% |
| Ordinary wrong pairs, five worlds together | 0–10 |

A duplicate entered at a new address under a new spelling, or a firm re-registered under a new name, is expected to
be missed: the models compare names, addresses, directors and countries, nothing else.

### After the run

The result goes in `results/blind-linkage.json` with the plant script and on the README as the blind linkage
result, beside the self-test numbers labelled self-test. It is published as it comes out. If it is poor, the README
says so and says why. The settings are not tuned on these plants.
