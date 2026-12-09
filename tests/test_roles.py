"""Two people you can see (step ro1): Ana Lind, analyst, prepares; Ben Okoro, officer, decides. A request names its
role (`as`, or the X-Tracelink-As header); an action of the other role's part is refused with one plain line (403);
what is recorded names the person and role, in the ledger, on the copy, in the seal and in verify_case's lines.
A request that names no role works as before (command line, older pages, sealed files made before ro1)."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracelink import parts as PT  # noqa: E402
from tracelink import staff as S  # noqa: E402
from tracelink import verify_case as V  # noqa: E402
from tests.test_casecopy import call  # noqa: E402
from tests.test_parts import site  # noqa: E402,F401 - the fixture

ANA, BEN = "Ana Lind, analyst", "Ben Okoro, officer"


def test_each_action_belongs_to_one_role_and_the_refusal_is_one_plain_line():
    assert (S.label("analyst"), S.label("officer")) == (ANA, BEN)
    assert S.check({"as": "analyst"}, "handover") == ANA and S.check({"as": "officer"}, "close") == BEN
    with pytest.raises(S.WrongRole) as e:
        S.check({"as": "officer"}, "handover")
    assert str(e.value) == "This is the analyst's part. Switch to Ana Lind, analyst, to hand the case over."
    with pytest.raises(S.WrongRole) as e:
        S.check({"as": "analyst"}, "close")
    assert str(e.value) == "This is the officer's part. Switch to Ben Okoro, officer, to close the case."
    for action in ("decide", "match", "handover"):
        with pytest.raises(S.WrongRole):
            S.check({"as": "officer"}, action)
    for action in ("sendback", "firstlook", "brief", "letter", "close"):
        with pytest.raises(S.WrongRole):
            S.check({"as": "analyst"}, action)
    # asking the agent belongs to whichever part the case is in
    assert S.check({"as": "analyst"}, "agent", "prepare") == ANA and S.check({"as": "officer"}, "agent", "decide") == BEN
    with pytest.raises(S.WrongRole):
        S.check({"as": "analyst"}, "agent", "decide")
    with pytest.raises(S.WrongRole):
        S.check({"as": "boss"}, "close")
    # no role named: the old behaviour (the officer text, else the default)
    assert S.check({}, "close") is None and S.person({"officer": " A.  Officer "}, "close") == "A. Officer"


def test_the_server_refuses_the_other_roles_part_both_ways_and_names_who_did_what(site):
    base, world, folder = site
    ref = "NV-T-067"                    # R9: Prepare first
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    hand = {"action": "handover", "wrong": "A price list to unrelated buyers"}
    st, e = call(base, f"/api/case/{ref}/part", "POST", {**hand, "as": "officer"})
    assert st == 403 and e["error"] == "This is the analyst's part. Switch to Ana Lind, analyst, to hand the case over."
    assert call(base, f"/api/case/{ref}/part")[1]["part"] == "prepare"          # nothing moved
    st, p = call(base, f"/api/case/{ref}/part", "POST", hand, headers={"X-Tracelink-As": "analyst"})
    assert st == 200 and p["prepared"]["by"] == ANA
    seen = world._refs(ref)[:1]
    st, e = call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": seen, "as": "analyst"})
    assert st == 403 and "Switch to Ben Okoro, officer, to answer the first question" in e["error"]
    body = {"outcome": "no-risk", "reason": "The return declares the owner", "seen": seen}
    st, e = call(base, f"/api/case/{ref}/close", "POST", {**body, "as": "analyst"})
    assert st == 403 and e["error"] == "This is the officer's part. Switch to Ben Okoro, officer, to close the case."
    st, e = call(base, f"/api/case/{ref}/brief", "POST", {"as": "analyst"})
    assert st == 403 and "to ask for a case brief" in e["error"]
    st, s = call(base, f"/api/case/{ref}/close", "POST", {**body, "as": "officer"})
    assert st == 200 and s["closed"]["officer"] == BEN
    sp = s["seal"]["parts"]
    assert (sp["preparedBy"], sp["decidedBy"]) == (ANA, BEN)
    assert PT.who_line(sp) == "Prepared by Ana Lind, analyst; decided by Ben Okoro, officer"
    lines = [e for e in world.ledger.entries() if e.get("case") == ref and e["decision"] in ("part", "close")]
    assert [(e.get("action") or e["decision"], e.get("officer")) for e in lines] == \
        [("opened", None), ("handover", ANA), ("close", BEN)]
    r = V.verify(folder / f"{ref}.seal.json")
    assert r["ok"], r["problems"]
    assert any("who prepared and who decided: Prepared by Ana Lind, analyst; decided by Ben Okoro, officer" in x
               for x in r["lines"]), r["lines"]


def test_judging_a_link_is_the_analysts_and_the_letter_the_officers(site):
    base, world, folder = site
    ref = "NV-T-043"                    # R3: Prepare first, with the agent's suggestions
    assert call(base, f"/api/case/{ref}/guesses", "POST", {"as": "analyst"})[0] == 200
    g = call(base, f"/api/case/{ref}/part")[1]["open"][0]
    judge = {"guessId": g, "decision": "reject", "reason": "Different people", "seen": []}
    st, e = call(base, f"/api/case/{ref}/decide", "POST", {**judge, "as": "officer"})
    assert st == 403 and "Switch to Ana Lind, analyst, to judge a link" in e["error"]
    st, out = call(base, f"/api/case/{ref}/decide", "POST", {**judge, "as": "analyst"})
    assert st == 200 and out["decided"]["officer"] == ANA
    st, e = call(base, f"/api/case/{ref}/letter", "POST", {"action": "signoff", "text": V.DEMO_LETTER, "as": "analyst"})
    assert st == 403 and "to work on the letter" in e["error"]
    # the officer may ask the agent from Decide (it returns the case to Prepare); the analyst may not from Decide
    call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "Invoices from another supplier",
                                                  "as": "analyst"})
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "agent", "as": "analyst"})[0] == 403
    st, p = call(base, f"/api/case/{ref}/part", "POST", {"action": "agent", "as": "officer"})
    assert st == 200 and p["part"] == "prepare" and p["sentBack"]["by"] == BEN


def test_a_seal_made_before_ro1_still_verifies_and_reads_the_old_name():
    seal = ROOT / "examples" / "case-file" / "NV-T-047" / "NV-T-047.seal.json"
    r = V.verify(seal)
    assert r["ok"], r["problems"]
    old = json.loads(seal.read_text())
    assert old["outcome"]["officer"] == "officer on this computer"
    assert PT.who_line({"preparedBy": "officer on this computer", "decidedBy": "officer on this computer"}) == \
        "Prepared and decided by officer on this computer"
    assert old.get("outcome", {}).get("officer") not in (ANA, BEN)
