# The blind test: 58 of 100 schemes caught, 3 of 100 lawful lookalikes questioned

How the test was set up is in [BLIND-TEST.md](BLIND-TEST.md), committed before any plant existed. This page is the result.
The checks and the demo's planted cases were written by the same authors, so finding those is only a self-test. The
evidence is a blind test, written down first in [BLIND-TEST.md](BLIND-TEST.md) (committed on its own, before
any plant existed): a separate AI session that never saw the checks, their wording, the tests or the results was
given only the world generator and ten arrangements a tax officer meets, each with a lawful lookalike, in plain
words. It plants each family twice as a scheme and twice as a lookalike in five new 2,000-firm economies. The answer
key stays outside the repository; its sha256 is committed before any check runs. Then the nine checks run
**unchanged** and the key is opened: `python -m world.blind.grade build …` then `score …`.

It ran twice:

- **Blind run 1 (before fixes):** planter `world/blind/plants_a.py`, seeds 201–205, key `results/blind-key.sha256`,
  result `results/blind.json`.
- **Blind run 2 (fresh plants, after fixes):** run 1 showed where the checks do not look. Seven checks were changed
  using only run 1's written explanations (commit fe66de9), then new predictions were committed, then a **new**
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
joined. Below the prediction; why, in [LINKAGE.md](LINKAGE.md#the-blind-test).

Per family in run 2 (prediction in brackets), run 1 beside it, how many the largest-turnover audit pick reaches on
run 2's plants ("The usual audit pick on the same plants", below), and why each miss happened, in an officer's words:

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

## The usual audit pick on the same plants

The four usual ways of picking firms for audit ("Would the usual audit pick have found them?" in [SELF-TEST.md](SELF-TEST.md)) were run on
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
