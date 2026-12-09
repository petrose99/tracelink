"""Close the case in Next step, and the seal is visible (step 4zv): one action records how the case ended (outcome,
one-line reason, who, when, letter sent or not, a note on any suggestion left open) in the review ledger and on the
case copy, then seals the copy with the outcome inside the seal's fingerprint. A closed case takes nothing new: no
suggestions, no decisions, no Brief me or Ask runs, no explanations. An audit is one outcome among others, never the
default."""

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from tracelink import letter as L  # noqa: E402
from tracelink import review as R  # noqa: E402
from tracelink import verify_case as V  # noqa: E402
from tests.test_casecopy import call  # noqa: E402
from tests.test_review import same_guess, site  # noqa: E402,F401
from tests.test_parts import ready  # noqa: E402

REF = "NV-T-047"
OK = {"outcome": "request-sent", "reason": "Asked for the agreement behind the payments", "letterSent": True}


def test_check_close_needs_an_outcome_a_reason_and_a_note_on_each_open_suggestion():
    with pytest.raises(ValueError, match="pick how the case ended"):
        R.check_close({"reason": "x"}, [])
    with pytest.raises(ValueError, match="pick how the case ended"):
        R.check_close({"outcome": "fine", "reason": "x"}, [])
    with pytest.raises(ValueError, match="one-line reason"):
        R.check_close({"outcome": "explained", "reason": "  "}, [])
    with pytest.raises(ValueError, match="one line"):
        R.check_close({"outcome": "explained", "reason": "x" * 241}, [])
    with pytest.raises(ValueError, match="case brief"):
        R.check_close({"outcome": "explained", "reason": "x"}, [], brief_needed=True, briefed=False)
    g = {"guessId": "G-1", "a": "NV-T-047", "b": "NV-T-048"}
    with pytest.raises(ValueError, match="G-1 has neither"):
        R.check_close({"outcome": "explained", "reason": "x"}, [g])
    c = R.check_close({"outcome": "audit", "reason": " the  books do not add up ", "notes": {"G-1": "for the audit"}},
                      [g])
    assert c == {"outcome": "audit", "outcomeLabel": "Passed on for an audit", "reason": "the books do not add up",
                 "officer": R.DEFAULT_OFFICER, "letterSent": False,
                 "leftOpen": [{"guessId": "G-1", "a": "NV-T-047", "b": "NV-T-048", "note": "for the audit"}]}


def test_the_page_offers_the_same_outcomes_in_the_same_order_and_none_is_preselected():
    ts = (ROOT / "web" / "src" / "closing.ts").read_text()
    assert re.findall(r'"([a-z-]+)": "([^"]+)",', ts) == list(R.OUTCOMES.items())
    assert list(R.OUTCOMES)[-1] == "audit"       # one option among others, last, never the default
    page = (ROOT / "web" / "src" / "pages" / "CloseCase.tsx").read_text()
    assert "useState<OutcomeKey | null>(preset ?? null)" in page    # only "No risk to address" (pd1) opens with one picked
    assert "Closing seals the case file for good" in page


def test_closing_records_the_outcome_seals_the_copy_and_refuses_anything_new(site, monkeypatch):
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)          # offline: no model calls
    assert call(base, f"/api/case/{REF}/close", "POST", OK)[0] == 409                 # no copy yet
    assert call(base, f"/api/case/{REF}/copy", "POST", {})[0] == 200
    g = same_guess(lambda fn: world.copies.run(REF, fn), REF)["made"][0]
    ready(base, world, REF)                                       # pd1: in Decide, the first question answered
    st, e = call(base, f"/api/case/{REF}/close", "POST", OK)
    assert st == 400 and "case brief" in e["error"]                                    # a check fired: brief first
    assert call(base, f"/api/case/{REF}/brief", "POST", {})[0] == 200
    st, e = call(base, f"/api/case/{REF}/close", "POST", OK)
    assert st == 400 and g in e["error"] and e["open"] == [g]                          # the open suggestion
    st, e = call(base, f"/api/case/{REF}/close", "POST", {**OK, "outcome": None, "notes": {g: "left for the reply"}})
    assert st == 400 and "how the case ended" in e["error"]
    st, e = call(base, f"/api/case/{REF}/close", "POST", {**OK, "notes": {g: "left for the reply"}})
    assert st == 400 and "mark the information request as sent" in e["error"]   # the letter, not a tick box
    for b in ({"action": "signoff", "text": V.DEMO_LETTER}, {"action": "sent"}):
        assert call(base, f"/api/case/{REF}/letter", "POST", b)[0] == 200
    st, s = call(base, f"/api/case/{REF}/close", "POST", {**OK, "notes": {g: "left for the reply"}, "officer": "A. Officer"})
    assert st == 200 and s["state"] == "sealed"
    out = s["seal"]["outcome"]
    assert out == s["closed"] and out["outcomeLabel"] == "Information request sent" and out["officer"] == "A. Officer"
    assert out["letterSent"] is True and out["leftOpen"][0]["note"] == "left for the reply"
    # in the ledger, once, after the guess decisions; not among the seal's guess decisions
    lines = [json.loads(x) for x in (folder / "ledger.jsonl").read_text().splitlines()]
    lines = [x for x in lines if x["decision"] != "part"]       # pd1's moves between parts are their own lines
    assert [x["decision"] for x in lines] == ["letter", "letter", "close"] and lines[-1] == out
    assert s["seal"]["letter"]["state"] == "sent" and s["seal"]["letter"]["sha"] == L.sha(V.DEMO_LETTER)
    assert all(d.get("decision") != "close" for d in s["seal"]["decisions"])
    # on the copy's own note, and anyone can check it again
    r = V.verify(folder / f"{REF}.seal.json")
    assert r["ok"], r["problems"]
    assert any(x.startswith("matches    how the case closed: Information request sent") for x in r["lines"])
    # the worklist and the outcomes route see it
    st, c = call(base, "/api/closed")
    assert st == 200 and c["closed"][REF]["outcomeLabel"] == "Information request sent"
    assert c["closed"][REF]["sealSha256"] == s["seal"]["sealSha256"]
    assert call(base, f"/api/case/{REF}/outcomes")[1]["closed"]["outcome"] == "request-sent"
    # nothing new runs on a closed case
    assert call(base, f"/api/case/{REF}/close", "POST", OK)[0] == 409
    assert call(base, f"/api/case/{REF}/guesses", "POST", {})[0] == 409
    assert call(base, f"/api/case/{REF}/decide", "POST", {"guessId": g, "decision": "reject", "reason": "x",
                                                          "seen": []})[0] == 409
    assert call(base, f"/api/case/{REF}/explanations", "POST", {})[0] == 409
    assert call(base, f"/api/case/{REF}/pull", "POST", {})[0] == 409
    st, b = call(base, f"/api/case/{REF}/brief", "POST", {})
    assert st == 200 and b["kept"] is True                    # the brief it was closed on
    st, b = call(base, f"/api/case/{REF}/brief", "POST", {"question": "do these firms pay each other?"})
    assert st == 409 and b["sealed"] is True


def test_a_firm_no_check_fired_on_closes_without_a_brief(site):
    base, world, folder = site
    quiet = next(t for t in sorted(world.cases.taxpayers) if not any(t in h["members"] for h in world.cases.hits))
    assert call(base, f"/api/case/{quiet}/copy", "POST", {})[0] == 200
    ready(base, world, quiet)
    st, s = call(base, f"/api/case/{quiet}/close", "POST", {"outcome": "explained", "reason": "Nothing to ask"})
    assert st == 200 and s["seal"]["outcome"]["letterSent"] is False


def test_the_shipped_case_file_is_closed_with_an_outcome():
    seal = json.loads((V.DEMO / "NV-T-047" / "NV-T-047.seal.json").read_text())
    assert seal["outcome"]["outcome"] == "request-sent" and seal["outcome"]["case"] == "NV-T-047"
    assert [d["decision"] for d in seal["decisions"]] == ["reject", "letter", "letter"]
    assert seal["letter"]["state"] == "sent" and seal["outcome"]["letterSent"] is True
