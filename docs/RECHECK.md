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

## Opening a second review

When the latest re-check of a sealed case says "No longer holds", the case page shows "Open a second review" under
the re-check line. Only the officer can press it; the analyst sees the button greyed out with a note saying whose
part it is, and `POST /api/case/<ref>/reopen` sent as the analyst answers 403. A case that still holds, or that no
re-check has touched, answers 409.

The second review is a new case copy of the same firm, made from the office store as it is now. The amendments the
office holds for the copy's records are applied to it, as "Pull them in" does on an open copy. Its files sit beside
the first review's under a name of their own:

| Review | Files in `cases/` |
| --- | --- |
| First | `<ref>.rl`, `<ref>.json`, `<ref>.seal.json`, `<ref>.info.json` |
| Second | `<ref>.r2.rl`, `<ref>.r2.json`, `<ref>.r2.seal.json`, `<ref>.r2.info.json`, `<ref>.r2.reopen.json` |

`<ref>.r2.reopen.json` says which review the second one follows: the first review's file, seal and seal fingerprint,
its outcome, who opened the second review, when, and the re-check line that sent it back. The copy's `CaseCopy` note
carries `review: 2` and `follows: <first seal fingerprint>`. A third review, if the second comes back too, is `.r3`.

The first review's four files are never written again, so `python -m tracelink.verify_case cases/<ref>.seal.json`
still passes on them. The review ledger gets one `reopen` line: who, when, why, the amendments, and the seal it
follows.

The second review is an ordinary open case. It opens in Prepare or Decide by the same rules as any case, needs its
own case brief, and keeps its own moves: ledger lines from before the `reopen` line stay with the first review. At
the top of the case page a "Second review" card says when and by whom the first review was closed, how it ended,
its seal fingerprint and the amendment it no longer holds after. "Read the first review" opens the first review's
outcome, letter, findings and re-checks read-only, with "Check this review again" on its seal. On the worklist the
case's status reads "Second review" followed by its part, and the Status filter has a "Second review" option.

Closing the second review seals `<ref>.r2.rl` with a seal of its own, which names the first: `review: 2` and
`follows` (the first review's file, seal and fingerprint). From then on the re-check reads the second review's seal
only; the first was answered when the second review opened.

On the demo, NV-T-048 comes back after the setup and the button is there to press; the setup does not press it.
`tests/test_reopen.py` opens and closes the second review on a fresh demo state.

## Not done yet

- The office store's own worklist does not read amendments: the nine checks there still see the old records. The
  re-check applies amendments only on the case's throwaway copy.
- The no-install demo in the browser cannot open a second review: the button's place says it needs the server.
- A second review still shows the office's finding at the top of the case page, because the office's worklist does
  not read amendments. The "Second review" card says what the nine checks find on the new copy (on the demo:
  nothing for NV-T-048), so the officer can weigh one against the other.
- The no-install demo in the browser does not run re-checks. Its builder runs the demo setup once and ships the
  result, so a closed case that came back is there to read.
- A real office needs its source systems to report changes with a date. If a system keeps only the latest
  version, the office has to keep its own dated copies of each extract.
