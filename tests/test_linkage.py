"""Step 4zu part 1: record linkage over every register entry (world/linkage.py, Splink). Splink is build-only
(requirements-build.txt); without it these tests are skipped. Counts against our own plants are a self-test, not
evidence: the cutoff was fixed from Splink's own probability scale (0.95) before any plant was counted."""

import math
import pathlib
import sys

import pytest
import relate

pytest.importorskip("splink")

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks.run import run  # noqa: E402
from world import linkage as L  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = tmp_path_factory.mktemp("lk")
    plain, linked = build(7, registers=True), build(7, registers=True, linkage=True)
    write(plain, d / "plain.rl").close()
    write(linked, d / "linked.rl").close()
    return d, linked


def test_cutoff_is_splinks_own_095():
    assert L.CUTOFF == round(math.log2(0.95 / 0.05), 2) == 4.25


def test_same_seed_same_matches(demo):
    _, w = demo
    again = build(7, registers=True, linkage=True)
    assert again.matches == w.matches and w.matches["pairs"]


def test_linkage_needs_registers():
    with pytest.raises(ValueError):
        build(7, linkage=True)


def test_records_come_from_the_registers_only(demo):
    _, w = demo
    recs = L.records(w)
    assert len(recs["Person"]) == len(w.nodes["Person"]) and len(recs["Taxpayer"]) == len(w.nodes["Taxpayer"])
    bank = [r for r in recs["ForeignParty"] if r["source"] == "bank"]
    assert bank and all(r["unique_id"].startswith("ACC-") for r in bank)   # only unkeyed accounts abroad


def test_cleaning():
    assert L.person_name("Osei, Ama") == L.person_name("Ama Osei") == ("ama", "osei")
    assert L.person_name("A. Osei") == ("a", "osei") and L.person_name("Ama K. Osei") == ("ama", "osei")
    assert L.address("12 Elm Rd Linden") == L.address("12 Elm Road, Linden")
    assert L.firm_name("ATLAS HOLDINGS LIMITED") == L.firm_name("Atlas Holdings Ltd") == "atlas holdings"


def test_each_pair_explains_its_weight(demo):
    _, w = demo
    for m in w.matches["pairs"]:
        assert m["weight"] >= L.FLOOR and m["a"] < m["b"]
        assert abs(m["prior"] + sum(f["weight"] for f in m["fields"]) - m["weight"]) < 0.02
        assert all(f["level"] for f in m["fields"])


def test_store_carries_the_pairs_and_checks_unchanged(demo):
    d, w = demo
    plain, linked = (relate.connect(str(d / f), read_only=True) for f in ("plain.rl", "linked.rl"))
    try:
        assert {(h["check"], tuple(h["members"])) for h in run(plain)} == \
               {(h["check"], tuple(h["members"])) for h in run(linked)}
        rows = list(linked.execute("MATCH (a)-[m:MAY_BE_SAME]->(b) RETURN a.id AS a, b.id AS b, m.weight AS w, "
                                   "m.fields AS f, m.levels AS l, m.fieldWeights AS fw, m.aboveCutoff AS up"))
        assert len(rows) == len(w.matches["pairs"])
        for r in rows:
            assert len(r["f"]) == len(r["l"]) == len(r["fw"]) and r["up"] == (r["w"] >= L.CUTOFF)
        run_ = list(linked.execute("MATCH (r:LinkageRun) RETURN r.cutoff AS c, r.settings AS s"))
        assert run_ == [{"c": L.CUTOFF, "s": L.SETTINGS_VERSION}]
        assert list(plain.execute("MATCH ()-[m:MAY_BE_SAME]->() RETURN count(m) AS n"))[0]["n"] == 0
    finally:
        plain.close()
        linked.close()


def test_selftest_seed7(demo):
    """Self-test, not evidence: what the frozen settings did on our own plants (seed 7, 68 + 7 firms)."""
    _, w = demo
    rep = L.selftest(w.matches, w.linkage)
    assert rep["same_person"] == {**rep["same_person"], "planted": 4, "above_cutoff": 4}
    assert rep["namesake"]["above_cutoff"] == 0
    assert rep["unkeyed_payee"]["above_cutoff"] == 0      # a name and a country alone stay below 0.95
    assert rep["other_pairs_above_cutoff"] == []


def test_stored_demo_linkage_is_what_splink_gives(demo):
    """data/linkage.json (read by the office loader when Splink is missing) is today's Splink result for seed 7."""
    import json
    _, w = demo
    stored = json.loads(L.STORED.read_text())
    assert stored["firms"] == 68 and {k: v for k, v in stored.items() if k != "firms"} == w.matches
