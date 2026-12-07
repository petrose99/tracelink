# Sealed cases that re-check themselves

A sealed case file (`cases/<ref>.rl`, its plain export `<ref>.json` and the seal `<ref>.seal.json`) holds every
record the officer's decision rested on. Records change after a case closes: a firm amends a return, an invoice is
reversed, the company register corrects a director's appointment date, a bank account moves. Tracelink re-runs the
checks of every sealed case that rests on a changed record and tells the officer whether the decision still holds.

## What an amendment is

An amendment is a dated event in the office store: an `(:Amendment)` node with the key of the record it supersedes
(a record's `id`, or a register row's `sourcePk`), the key of the new record, the date it arrived, one plain
sentence saying what changed, and the change itself. Where the store holds the old record as a node, an
`(:Amendment)-[:SUPERSEDES]->(old)` link joins them. The old record is never edited or deleted.

The `corrections` stage (`world/corrections.py`) makes these events for a seeded world, after the register mess
stage: for seed 7, ten amendments of four kinds, dated January to March 2026. One of each kind lands on a record a
planted case rests on. None of them changes a planted case: what they change (a resubmission flag, a reversal flag,
an appointment date, a bank code) is not a property any of the nine checks reads, and `tests/test_recheck.py`
runs the nine checks before and after on the demo world and on a 400-firm blind world and gets the same findings.

## What the re-check does

```bash
python -m tracelink.recheck                       # re-check the sealed cases in cases/
python -m tracelink.recheck --apply-all           # first write the corrections stage's amendments
python -m tracelink.recheck --demo                # first write one amendment that answers a sealed case
python -m tracelink.recheck --office ...          # amendments in the office graph server over Bolt
```

1. It collects the keys of every record in every sealed case's export.
2. One Cypher over the office store, `review/amended.cypher`, returns the amendments that supersede any of them.
   Without `--office`, the demo keeps amendments in `cases/office-amendments.rl`, because `data/demo.rl` stays
   read-only.
3. A case that rests on no amended record is not opened.
4. For each other case, the sealed export is loaded into an in-memory Relate graph, the amendments are applied (the
   new record replaces the old, every link and property that named the old one names the new one), and the nine
   checks run in the version the officer ran (from git when `checks/` has changed since). `checks/recheck.cypher` compares the result with the officer's, as
   `verify_case` does. A record that was only corrected counts as the same record.
5. The result goes to the review ledger as a new `recheck` line: "Still holds", or "No longer holds" with the
   amendment that changed the result (each is tried alone), its date, and the finding that is gone, changed or new.
   The seal and the case file are not touched. A case already re-checked against the same amendments is skipped.

The worklist shows a "Still holds" or "No longer holds" badge next to the closed status, and the case page shows the
line under "Case closed". Both read it from `GET /api/closed`.

## On the demo world

With the sixteen firms on the demo worklist closed and sealed, the corrections stage plus the demo amendment touch
five cases, and eleven stay quiet. The run takes about 0.6 seconds.

| Case | Result |
| --- | --- |
| NV-T-043, NV-T-044 | Still holds after the company register corrected the date Hugo Quinn became a director of Kite Motors (26 March 2026) |
| NV-T-067 | Still holds after invoice HIG-87667 to Pine Trading was reversed (18 January 2026) |
| NV-T-047, NV-T-048 | No longer holds: Elm Minerals amended its company tax return and now declares Zephyr Pharma as a related party (16 February 2026), so the common-director finding is gone |

`--demo` picks the first sealed case with a common-director finding and amends its latest company tax return to
declare the other firm as related, which is the answer an information request hopes for.

## Not done yet

- The office store's own worklist does not read amendments: the nine checks there still see the old records. The
  re-check applies amendments only on the case's throwaway copy.
- A case that no longer holds goes back to the officer as a line, not as open work: the sealed case refuses new
  steps, and the app has no way yet to start a second review of the same firm.
- The no-install demo in the browser does not run re-checks. Its builder runs the demo setup once and ships the
  result, so a closed case that came back is there to read.
- A real office needs its source systems to report changes with a date. If a system keeps only the latest
  version, the office has to keep its own dated copies of each extract.
