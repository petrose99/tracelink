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
    with pytest.raises(G.Refused, match="ruled this out"):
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


# ---------- step 4zu part 5: the card a tax officer can decide from ----------

def test_listing_gives_what_it_would_change_without_writing(copy):
    """The lead sentence needs the what-if before anyone presses; a read must not write to the copy."""
    def count():
        return [dict(r) for r in copy.execute("MATCH (n) RETURN count(n) AS n")][0]["n"]
    n = count()
    ms = G.matches(copy, None, "NV-T-003")
    pair = next(r for r in ms["rows"] if {r["a"], r["b"]} == {"NV-P-003", "NV-P-065"})
    assert [(h["check"], sorted(h["members"])) for h in pair["whatIf"]["added"]] == [("R4", ["NV-T-003", "NV-T-069"])]
    assert pair["refs"][:2] == [pair["a"], pair["b"]]
    quiet = [r for r in ms["rows"] if r is not pair]
    assert quiet and all(not r["whatIf"]["added"] and not r["whatIf"]["gone"] for r in quiet)
    assert count() == n and G.listing(copy) == []
    assert all("whatIf" not in r for r in G.matches(copy, None, "NV-T-003", what_ifs=0)["rows"])


def test_why_not_lines_name_people_not_ids(copy):
    pair = next(r for r in G.matches(copy, what_ifs=0)["rows"] if {r["a"], r["b"]} == {"NV-P-003", "NV-P-065"})
    line = next(x for x in pair["whyNot"] if x.startswith("Each directs a different firm"))
    assert "Rosa Reyes directs Heron Electrics" in line and "R. Reyes directs Cobalt Foods" in line
    assert "NV-" not in line and "60-different-firms" in pair["whyNotFrom"]


def test_a_ruled_out_pair_is_listed_as_ruled_with_the_officers_words(copy):
    e = {"kind": "same", "a": "NV-P-003", "b": "NV-P-065", "case": "NV-T-003", "at": "2026-12-04T14:05:00Z",
         "reason": "Different dates of birth on the two entries.", "officer": "o", "guessId": "G-NV-T-003-1",
         "decision": "reject"}
    R.carry(copy, [e])
    ms = G.matches(copy, what_ifs=0)
    assert not any({r["a"], r["b"]} == {"NV-P-003", "NV-P-065"} for r in ms["rows"])
    assert [(r["aName"], r["bName"], r["reason"]) for r in ms["ruled"]] == \
        [("Rosa Reyes", "R. Reyes", "Different dates of birth on the two entries.")]
    with pytest.raises(G.Refused, match="ruled this out"):
        G.add_match(copy, "NV-T-003", "NV-P-003", "NV-P-065")


def test_the_model_writes_only_a_plain_reason_else_the_template(copy):
    assert G.plain_reason("Same family name and the same home address; one entry gives only an initial.")
    for bad in ("Weight 7.72 says so.", "NV-P-003 is R. Reyes.", "line one\nline two", "x" * 300, ""):
        assert G.plain_reason(bad) is None
    g = G.add_match(copy, "NV-T-003", "NV-P-003", "NV-P-065", None, "Score 9 says they are one.")   # not plain
    assert g["reasonBy"] == "template" and g["reason"].startswith("Record linkage:")
    other = next(r for r in G.matches(copy, what_ifs=0)["rows"] if not r["guessId"])
    g2 = G.add_match(copy, "NV-T-003", other["a"], other["b"], None, "Same name and the same home address.")
    assert g2["reasonBy"] == "model" and g2["reason"] == "Same name and the same home address."


def test_the_agent_may_not_propose_two_entries_as_one():
    from agent import propose as P
    assert "propose_same_taxpayer" not in {s["function"]["name"] for s in P.tool_specs()}
    assert "propose_same_taxpayer" not in P.SYSTEM

    class Desk(P.Desk):
        def __init__(self):     # noqa: no copy needed: the tool is refused before any read
            self.made, self.refused = [], []
    d = Desk()
    out = P.dispatch(d, "propose_same_taxpayer", {"a": "NV-T-047", "b": "NV-T-048", "refs": ["PAY-00077"],
                                                  "reason": "one business"})
    assert out == {"error": P.SAME_FROM_MATCHING} and d.refused[0]["kind"] == "same"
    assert P.match_reason({"reasons": []}, cfg=False) is None


def test_no_scripted_same_entry_guess_is_left():
    import json
    cases = json.loads((ROOT / "agent" / "offline_guesses.json").read_text())["cases"]
    assert all(s["tool"] == "propose_link" for plan in cases.values() for s in plan)
