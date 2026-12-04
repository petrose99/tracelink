"""Suggestions from record linkage (step 4zu, part 4): two register entries that may be one are listed from the
match links in the case copy at or above a cutoff the officer can change (a Cypher parameter; no record changes),
each with what every field added to its weight. Weighing one stores it as a suggestion with what the nine checks
would find; no model takes part. An officer's rejection (a NOT_SAME link) cuts the match. The firm for the demo
moment (the strongest match between two people) gets a case page and a card on the worklist."""

import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import guesses as G  # noqa: E402
from tracelink import review as R  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


@pytest.fixture(scope="module")
def demo():
    db = relate.connect(str(DEMO), read_only=True)
    yield db, checks.run(db)
    db.close()


@pytest.fixture
def copy(demo, tmp_path):
    db, hits = demo
    cc = C.CaseCopy("NV-T-003", tmp_path)
    cc.make(db, "demo file", hits)
    yield cc.open()
    cc.close()


def test_matches_at_the_runs_cutoff_with_reasons_that_add_up(copy):
    ms = G.matches(copy)
    assert ms["settings"] == "linkage-1" and ms["cutoff"] == ms["default"] == 4.25 and ms["floor"] == -2.0
    pair = next(r for r in ms["rows"] if {r["a"], r["b"]} == {"NV-P-003", "NV-P-065"})
    assert pair["kind"] == "Person" and pair["guessId"] is None
    assert [r["field"] for r in pair["reasons"]] == ["name", "home address"]
    assert round(sum(r["weight"] for r in pair["reasons"]) + pair["start"], 2) == pair["weight"]
    assert all(r["weight"] >= 4.25 for r in ms["rows"])
    assert [r["weight"] for r in ms["rows"]] == sorted((r["weight"] for r in ms["rows"]), reverse=True)


def test_the_officers_cutoff_is_a_parameter_and_changes_no_record(copy):
    def count():
        return [dict(r) for r in copy.execute("MATCH (n) RETURN count(n) AS n")][0]["n"]
    n = count()
    assert G.matches(copy, 30)["rows"] == []
    assert G.matches(copy, 99)["cutoff"] == 30.0                 # clamped
    assert G.matches(copy, -50)["cutoff"] == -2.0                # never below the run's floor
    assert G.matches(copy, "not a number")["cutoff"] == 4.25
    assert count() == n


def test_weighing_a_match_stores_a_suggestion_and_r4_would_raise_the_hidden_pair(copy):
    g = G.add_match(copy, "NV-T-003", "NV-P-065", "NV-P-003")    # either order
    assert g["kind"] == "same" and g["by"] == "record linkage (linkage-1)" and g["source"] == "linkage"
    assert {g["a"], g["b"]} == {"NV-P-003", "NV-P-065"} and set(g["refs"]) == {"NV-P-003", "NV-P-065"}
    assert g["reason"].startswith("Record linkage:") and "Weight 7.72, cutoff 4.25" in g["reason"]
    assert any(h["check"] == "R4" and set(h["members"]) == {"NV-T-003", "NV-T-069"} for h in g["whatIf"]["added"])
    stored = G.listing(copy)[0]
    assert stored["matchReasons"]["reasons"][0]["field"] == "name" and stored["matchWeight"] == 7.72
    assert next(r for r in G.matches(copy)["rows"] if r["a"] == "NV-P-003")["guessId"] == g["guessId"]
    with pytest.raises(G.Refused, match="already a suggestion"):
        G.add_match(copy, "NV-T-003", "NV-P-003", "NV-P-065")
    with pytest.raises(G.Refused, match="not a match"):
        G.add_match(copy, "NV-T-003", "NV-P-003", "NV-P-031")
    with pytest.raises(G.Refused, match="not a match at or above the cutoff 30.00"):
        G.add_match(copy, "NV-T-003", "NV-P-031", "NV-P-067", 30)


def test_an_officers_rejection_cuts_the_match(copy):
    e = {"at": "2026-12-04T10:00:00Z", "officer": "o", "case": "NV-T-001", "guessId": "G-NV-T-001-1", "kind": "same",
         "type": None, "a": "NV-P-065", "b": "NV-P-003", "decision": "reject", "reason": "two people", "seq": 1}
    R.carry(copy, [e])
    assert not any({r["a"], r["b"]} == {"NV-P-003", "NV-P-065"} for r in G.matches(copy)["rows"])
    with pytest.raises(G.Refused, match="not a match"):
        G.add_match(copy, "NV-T-003", "NV-P-003", "NV-P-065")


def test_the_demo_firm_gets_a_case_page_and_a_worklist_card(demo):
    from tracelink.cases import Cases
    db, hits = demo
    cs = Cases(db, hits, {i: checks.load(i)[0] for i in checks.IDS})
    lk = cs.meta["linkageDemo"]
    assert lk["firm"] == "NV-T-003" and {lk["a"], lk["b"]} == {"NV-P-003", "NV-P-065"}
    assert cs.meta["demo"]["linkage"] == "NV-T-003"
    c = cs.cases["NV-T-003"]
    assert c["demo"] == "linkage" and c["hits"] == [] and c["lever"] == "no_action"
    assert "NV-T-003" not in {r["ref"] for r in cs.rows}         # not on the worklist itself: no check fired
