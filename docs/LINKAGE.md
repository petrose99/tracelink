# Record linkage: which register entries may be one

Registers hold the same person twice, under an initial here and with the names swapped there. Banks write a party
abroad their own way. Two different people can share a name. Tracelink compares every register entry with the others
of its kind and suggests pairs that may be one. It never merges or changes a record. An officer decides each pair on
the case page, in the card "Links the register may be missing", under "Two entries, maybe one".

## How a pair gets its score

`world/linkage.py` runs [Splink](https://github.com/moj-analytical-services/splink) 5.0 (MIT licence, DuckDB) when
the world is generated. It is a build step only (`requirements-build.txt`). The result is stored in the demo file and
in `data/linkage.json`, so the app, the browser demo and the office loader never need Splink.

- **Three kinds of entry, one model each:** people on the company register (name, home address); firms on the
  taxpayer register (name, registered address, directors' family names); parties abroad (register entries against
  the names banks wrote on accounts abroad that nobody is recorded as holding; name and country).
- **Only some pairs are scored.** For people, pairs that share a family name, a home address, or a house number and
  an initial. For firms, pairs that share a first name word or an address. For parties abroad, pairs that share a
  country or a first name word.
- **The weights come from the generated world, not from labels.** For each field level, Splink estimates how often it
  happens between random pairs, and how often between true pairs (by expectation maximisation, with no answers
  given). The prior is an assumption written down first: about 2 in 100 entries are a second entry.
- **Score.** The screen says "score". It is Splink's match weight: each field adds or takes away, and the parts
  add up to the score shown beside each pair. A pair is suggested at a score of **4.25** or more, which is Splink's
  own probability of 0.95. The cutoff was fixed from that scale before any planted duplicate was looked at. Entries
  joined by suggested pairs, chains included, form one entity (`:Entity`, linked to each entry by `RESOLVES`).
  Pairs down to −2 are kept, so a case can list weaker ones.

## What the officer's decisions are for

Accept ("one person") and Reject ("two people") are stored on the case copy with the pair's score and its field
reasons. A rejected pair is cut with a `NOT_SAME` link, so it is not suggested again on that copy. These decisions
are the only labelled data the project has: a later model that learns from pairs would learn from them. There is no
such model now, and no graph neural network. With no labels, a learned model would only learn this project's own
plants, would give a score without the records behind it, and would not run inside Relate or the browser.

## Self-test, not evidence

The demo world's duplicates were planted by the same session that wrote the model
(`world/registers.py`, `results/linkage-selftest-seed7.json`, `…-seed23-600.json`):

| | Demo world (seed 7) | 600-firm world (seed 23) |
|---|---|---|
| duplicate directors joined | 4 of 4 | 36 of 36 |
| namesakes joined (wrongly) | 0 of 2 | 0 of 18 |
| parties abroad joined to a bank's spelling | 0 of 4 | 0 of 36 |

The self-test is also not clean. After the first run, all four bank spellings scored the same low weight. The model
for parties abroad was then changed twice (pairs only across the two sources; random pairs drawn from the register
alone). The cutoff stayed as it was, but the model was changed after its scores were seen.

## The blind test

Written down first in [BLIND-TEST.md](BLIND-TEST.md#blind-record-linkage-run-1-written-down-before-its-plants-exist-6-dec-2026),
with the settings `linkage-1` and the cutoff frozen (commit b97623d). A fresh AI session that never saw the model,
its settings or the demo's duplicates wrote `world/blind/plants_linkage_a.py`. It was given the kinds of mess real
registers have in plain words and chose its own mix. It planted them in five new 2,000-firm economies (seeds
401–405). The key's sha256 was committed before scoring (`results/blind-linkage-key.sha256`). The worlds were scored
once, and the settings were not changed afterwards. Result: `results/blind-linkage.json`
(`python -m world.blind.linkage_grade build …` then `score …`).

| | Blind result | Predicted |
|---|---|---|
| people entered more than once, all entries joined | **25 of 57** (5 more partly) | 55–85% |
| firms entered twice, joined | **19 of 32** | 30–70% |
| parties abroad, bank spellings joined to the register entry | **0 of 35** | 0–40% |
| all same-entry groups joined | **44 of 124** (35%) | 40–75% |
| look-alike entries wrongly joined | **6 of 65**, all family members at one home | 0–25% |
| ordinary entries wrongly joined, five worlds | **2 pairs** | 0–10 |

The result is poor for people and parties abroad, and below the prediction overall. What the model does not do:

- **It leans on the home address.** Same name and same home score high. A person who moved house, or whose home
  address was written differently in any way other than a shortened street word, falls below −2 even with the same name. A married name
  changes the family name, which is one way people are paired for scoring; with a new home as well, as in every planted married name, the pair is never scored.
- **It knows one form of swapped names**, "Weber, Yar" with a comma. "Weber Yar" and "TORRES Bella" are read as
  given name Weber and given name TORRES.
- **Parties abroad never reach the cutoff.** The starting point for one bank name against one register party is
  about 1 in 150 (half the bank names are assumed to be a register party, spread over about 75 parties in these
  worlds), a score near −7. The same name in the same country adds under 8, so even an exact copy ends below 4.25,
  and a bank's form (upper case, cut off, abbreviated) ends lower. The same thing happened in the self-test.
- **Firms re-registered under a new name, or at a new address,** score low: name and address are most of what the
  firm model has.
- **Family members at one home are joined.** Same family name plus same home outweighs a different given name.
- **The two ordinary pairs** are different firms that share their first two name words and stand on the same street
  ("32 River Lane" and "328 River Lane" count as an address close enough), and have a director's family name in
  common.

These are written down for a second run. Under the rules, a fix to the model would be graded on new plants and new
seeds by a new planter, and this result would stay as it is.
