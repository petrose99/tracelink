# Self-check and self-test at size

## Check it works: `python -m tracelink.selfcheck`

One command opens `data/demo.rl` read-only, tries a write (Relate refuses it), runs the nine checks and confirms
that each of the demo's own planted cases (a self-test, not evidence; the blind test in [BLIND-RESULTS.md](BLIND-RESULTS.md) is the evidence) is caught, each lawful lookalike is left alone, nothing else fires, and every record a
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

A self-test (same authors wrote the plants and the checks), not evidence; the blind test in [BLIND-RESULTS.md](BLIND-RESULTS.md) is the evidence. The demo has 75 firms. `world/sweep.py` writes many bigger economies with the same seeded script (2,000 firms each:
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

What this shows, and what it doesn't: the checks run at size and find what they were written for, and of the ordinary firms and
lawful lookalikes among the 80,000, they question 2 ordinary firms and no lookalike. The background economy is made up and built lawful, so this is not a measured
accuracy on real data. One gap is known: two ordinary customers of one supplier who use one customs agent at its list
price are flagged by R3, unless a third importer pays the same price (worked through in [LIMITS.md](LIMITS.md)).

## Would the usual audit pick have found them?

Run on the self-test economies of the section above, so it compares ways of picking on patterns the checks were written for. The method was written down before the run. The same four picks on the blind plants are in "The usual audit pick on the same plants" in [BLIND-RESULTS.md](BLIND-RESULTS.md). In each economy of the sweep, four ways a tax office often picks firms for audit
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
[LIMITS.md](LIMITS.md), "What a flag does not tell you", for what the numbers can and cannot show, and two
worked examples where the checks are wrong.
