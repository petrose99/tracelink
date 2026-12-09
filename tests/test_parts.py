"""One case, two parts: Prepare, then Decide (step pd1, two-part-case-ux.md). Where a check's hits open is a rule
on its latest blind run (tracelink/routing.py), read by checks/worklist.cypher from the findings graph; a case also
opens in Prepare when record matching lists a pair on its copy that changes a finding. Hand over needs one line;
Send back needs a reason; the first look in Decide waits until a record was opened; the case closes only in Decide,
after the first look or with "No risk to address"; every move is one ledger line; the seal says who did what."""

import json
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from tracelink import parts as PT  # noqa: E402
from tracelink import routing as RT  # noqa: E402
from tracelink import verify_case as V  # noqa: E402
from world.generate import build, write  # noqa: E402
from tests.test_casecopy import call  # noqa: E402


def to_prepare(base, ref):
    """Return a Decide case to Prepare the way the page does before asking the agent."""
    if call(base, f"/api/case/{ref}/part")[1]["part"] == "decide":
        st, out = call(base, f"/api/case/{ref}/part", "POST", {"action": "agent"})
        assert st == 200 and out["part"] == "prepare", out


def ready(base, world, ref, wrong="The firm's contracts would show the price"):
    """Bring an open case to where it can close: handed over if in Prepare, first question answered."""
    if call(base, f"/api/case/{ref}/part")[1]["part"] == "prepare":
        st, out = call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": wrong})
        assert st == 200, out
    seen = world._refs(ref)[:1] or ["any record"]
    st, out = call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": seen})
    assert st == 200, out


def test_the_routing_file_is_what_the_rule_gives_and_matches_the_spec():
    assert RT.main(["--check"]) == 0
    r = {x["check"]: x for x in RT.load()["routes"]}
    assert sorted(c for c, x in r.items() if x["part"] == "decide") == ["R1", "R2", "R4", "R7", "R8"]
    assert {c: x["why"] for c, x in r.items() if x["part"] == "prepare"} == \
        {"R3": "few", "R5": "few", "R6": "few", "R9": "lawful"}
    assert (r["R4"]["schemes"], r["R4"]["lawful"]) == (9, 1)        # exactly on the 1-in-10 line: stays in Decide
    assert RT.strip_line(r["R9"]) == "Prepare first: R9 often raises firms that did nothing wrong (3 of the 9 it raised in our test)"
    assert RT.worklist_line(r["R3"]) == "R3 is not tested enough to trust alone"
    # pd1 part 3b: plain words, no test-lab terms, on the strip and the worklist
    lines = [f(x) for x in r.values() for f in (RT.strip_line, RT.worklist_line) if f(x)]
    assert lines and not any(w in ln for ln in lines for w in ("blind", "planted", "lawful"))


def test_the_rule_reads_its_numbers_from_the_settings():
    blind = {"summary": {"perCheck": {"R1": {"schemes": 5, "lookalikes": 0}, "R2": {"schemes": 9, "lookalikes": 1}}},
             "worlds": [{"ordinary": [{"check": "R2"}]}]}
    st = {"decide.minSchemes": 5, "decide.maxLawfulShare": 0.1, "run": "x", "runName": "run x"}
    got = {x["check"]: (x["part"], x["why"]) for x in RT.routes(st, blind, ["R1", "R2", "R10"])["routes"]}
    assert got == {"R1": ("decide", "ok"), "R2": ("prepare", "lawful"), "R10": ("prepare", "noblind")}
    looser = {**st, "decide.maxLawfulShare": 0.2}
    assert RT.routes(looser, blind, ["R2"])["routes"][0]["part"] == "decide"
    assert RT.strip_line(RT.route("R10", None, st)) == "Prepare first: R10 is new and not tested yet"


def test_the_worklist_query_sets_each_cases_part(site):
    _, world, _ = site
    rows = {r["ref"]: r for r in world.cases.rows}
    for r in rows.values():
        want = "prepare" if set(r["rel"]) & {"R3", "R5", "R6", "R9"} else "decide"
        assert r["relPart"] == want and (r["relPrepare"] != []) == (want == "prepare"), r["ref"]
    from checks import findings as F
    bare = F.worklist(F.graph(world.cases.hits, world.cases.rec, routing=None), 5)
    assert {r["part"] for r in bare} == {"prepare"}           # no routing file: every check counts as unproven


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "config", lambda: None)          # offline: no model calls
    write(build(7), tmp_path / "w.rl").close()
    srv, world = server.serve(tmp_path / "w.rl", 0, quiet=True, office_uri="off", cases_dir=tmp_path / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, tmp_path / "cases"
    srv.shutdown()
    world.copies.close()


def test_a_decide_case_waits_for_the_first_look_and_judging_needs_prepare(site):
    base, world, folder = site
    ref = "NV-T-047"
    assert call(base, f"/api/case/{ref}/part")[1]["copy"] == "none"
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    st, p = call(base, f"/api/case/{ref}/part")
    assert st == 200 and p["part"] == "decide" and p["nothingToJudge"] is True and p["route"]["why"] == []
    st, e = call(base, f"/api/case/{ref}/close", "POST", {"outcome": "explained", "reason": "x"})
    assert st == 409 and "is there a risk to address" in e["error"]
    assert call(base, f"/api/case/{ref}/guesses", "POST", {})[0] == 409          # the agent: Prepare only
    st, e = call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": ["not-a-record"]})
    assert st == 409 and e["error"] == "open at least one record first"
    st, p = call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": world._refs(ref)[:1]})
    assert st == 200 and p["firstLook"]["answer"] == "yes"
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": world._refs(ref)})[0] == 409
    lines = [e for e in world.ledger.entries() if e["decision"] == "part"]
    assert [(e["action"], e.get("to")) for e in lines] == [("opened", "decide"), ("firstlook", None)]


def test_prepare_hands_over_with_one_line_and_decide_sends_it_back(site):
    base, world, folder = site
    ref = "NV-T-043"                    # R3: too few planted schemes in the blind run, so Prepare first
    assert call(base, f"/api/case/{ref}/guesses", "POST", {})[0] == 200      # copy made, the agent asked
    st, p = call(base, f"/api/case/{ref}/part")
    assert p["part"] == "prepare" and p["route"]["why"][0]["check"] == "R3" and p["open"]
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "firstlook", "seen": world._refs(ref)})[0] == 409
    st, e = call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "  "})
    assert st == 409 and e["error"] == "write what would show this is wrong"
    st, p = call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "Different suppliers' invoices"})
    assert st == 200 and p["part"] == "decide" and p["prepared"]["wrong"] == "Different suppliers' invoices"
    assert p["prepared"]["leftOpen"]                     # the agent's suggestion was left open, and it says so
    g = p["open"][0]
    assert call(base, f"/api/case/{ref}/decide", "POST", {"guessId": g, "decision": "reject", "reason": "x",
                                                          "seen": []})[0] == 409    # judged in Prepare only
    st, e = call(base, f"/api/case/{ref}/part", "POST", {"action": "sendback", "reason": ""})
    assert st == 409 and "why the case goes back" in e["error"]
    st, p = call(base, f"/api/case/{ref}/part", "POST", {"action": "sendback", "reason": "Check the second supplier"})
    assert st == 200 and p["part"] == "prepare" and p["sentBack"]["reason"] == "Check the second supplier"
    # Get changes keeps the part
    assert call(base, f"/api/case/{ref}/refresh", "POST", {})[0] == 200
    assert call(base, f"/api/case/{ref}/part")[1]["sentBack"]["reason"] == "Check the second supplier"
    moves = [(e["action"], e.get("from"), e.get("to")) for e in world.ledger.entries() if e["decision"] == "part"]
    assert moves == [("opened", None, "prepare"), ("handover", "prepare", "decide"),
                     ("sendback", "decide", "prepare")]


def test_a_possible_link_that_changes_a_finding_opens_the_case_in_prepare(tmp_path):
    srv, world = server.serve(ROOT / "data" / "demo.rl", 0, quiet=True, office_uri="off", cases_dir=tmp_path / "c")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        _linkage_case_opens_in_prepare(base, world)
    finally:
        srv.shutdown()
        world.copies.close()


def _linkage_case_opens_in_prepare(base, world):
    lk = world.cases.linkage_demo()
    assert lk, "the demo world has a record-linkage case"
    assert call(base, f"/api/case/{lk['firm']}/copy", "POST", {})[0] == 200
    p = call(base, f"/api/case/{lk['firm']}/part")[1]
    assert p["part"] == "prepare" and [w["kind"] for w in p["route"]["why"]] == ["guess"]


def test_no_risk_to_address_closes_without_a_brief_and_the_seal_says_who(site):
    base, world, folder = site
    ref = "NV-T-067"                    # R9: often lawful, so Prepare first
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    body = {"outcome": "no-risk", "reason": "The return declares the owner", "seen": world._refs(ref)[:1]}
    st, e = call(base, f"/api/case/{ref}/close", "POST", body)
    assert st == 409 and "hand it over" in e["error"]
    call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "A price list to unrelated buyers"})
    assert call(base, f"/api/case/{ref}/close", "POST", {**body, "seen": []})[0] == 409
    st, s = call(base, f"/api/case/{ref}/close", "POST", body)       # no brief needed for a first-look close
    assert st == 200 and s["seal"]["outcome"]["outcomeLabel"] == "No risk to address"
    sp = s["seal"]["parts"]
    assert sp["opened"] == "prepare" and sp["firstLook"] == "no" and sp["wrong"] == "A price list to unrelated buyers"
    assert PT.who_line(sp) == f"Prepared and decided by {sp['decidedBy']}"
    r = V.verify(folder / f"{ref}.seal.json")
    assert r["ok"], r["problems"]
    assert any("who prepared and who decided: Prepared and decided by" in x for x in r["lines"])
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "sendback", "reason": "x"})[0] == 409


def test_a_copy_made_before_parts_closes_as_before():
    assert PT.close_ready(PT.state({}), "explained", [], []) is None
    assert PT.state({})["part"] is None
    st = PT.opening({"part": "decide", "why": [], "run": "r", "checks": []})
    assert PT.state(json.loads(json.dumps(PT.props(st)))) == st


def test_a_page_asking_for_the_part_while_the_copy_opens_never_sees_a_case_without_a_part(site):
    """The case page opens the copy and reads its part at once; the part is written just after the copy is made,
    so a reader waits for it rather than seeing a copy with no part (which would hide the strip)."""
    base, world, folder = site
    ref = "NV-T-061"
    got = []
    t = [threading.Thread(target=lambda: got.append(call(base, f"/api/case/{ref}/copy", "POST", {})[1]["state"]))
         for _ in range(3)]
    t += [threading.Thread(target=lambda: got.append(call(base, f"/api/case/{ref}/part")[1].get("part", "x")))
          for _ in range(3)]
    for x in t:
        x.start()
    for x in t:
        x.join()
    parts = [g for g in got if g not in ("open",)]
    assert len(got) == 6 and all(p in (None, "decide") for p in parts)
    # a reader that came before the copy existed may see none; once the copy exists, every reader sees its part
    assert call(base, f"/api/case/{ref}/part")[1]["part"] == "decide"
    for _ in range(3):
        assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
        assert call(base, f"/api/case/{ref}/part")[1]["part"] == "decide"
    assert sum(e["action"] == "opened" for e in world.ledger.entries() if e.get("case") == ref) == 1


def test_the_strip_counts_what_is_left_to_judge_in_prepare_only(site):
    base, world, folder = site
    ref = "NV-T-043"
    assert call(base, f"/api/case/{ref}/guesses", "POST", {})[0] == 200      # copy made, the agent asked
    p = call(base, f"/api/case/{ref}/part")[1]
    assert p["part"] == "prepare" and p["toJudge"] >= len(p["open"]) >= 1
    p = call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "Invoices from other suppliers"})[1]
    assert p["part"] == "decide" and p["toJudge"] is None


def test_decide_reads_the_signed_judgments_and_sends_one_back(site):
    """pd1 part 2b (spec §4–§5): what Prepare accepted reaches Decide as a signed judgment (who, when, reason);
    sending it back returns the whole case to Prepare naming the judgment, and the link is a question again."""
    base, world, folder = site
    ref = "NV-T-043"
    st, out = call(base, f"/api/case/{ref}/guesses", "POST", {})
    g = next(x for x in out["guesses"] if x["status"] == "proposed")
    body = {"guessId": g["guessId"], "decision": "accept", "reason": "Same address on both", "seen": g["refs"]}
    assert call(base, f"/api/case/{ref}/decide", "POST", body)[0] == 200
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "Two dates of birth"})[0] == 200
    p = call(base, f"/api/case/{ref}/part")[1]
    j = next(x for x in p["judged"] if x["guessId"] == g["guessId"])
    assert j["status"] == "accepted" and j["decisionReason"] == "Same address on both" and j["decidedBy"]
    assert p["part"] == "decide" and g["guessId"] not in p["open"]
    st, p = call(base, f"/api/case/{ref}/part", "POST",
                 {"action": "sendback", "reason": "The second entry has another birth date", "guessId": g["guessId"]})
    assert st == 200 and p["part"] == "prepare" and p["sentBack"]["guessId"] == g["guessId"]
    assert g["guessId"] in p["open"] and not any(x["guessId"] == g["guessId"] for x in p["judged"])
    back = next(x for x in call(base, f"/api/case/{ref}/guesses")[1]["guesses"] if x["guessId"] == g["guessId"])
    assert back["status"] == "proposed"
    line = [e for e in world.ledger.entries() if e.get("action") == "sendback"][-1]
    assert line["guessId"] == g["guessId"] and line["reason"] == "The second entry has another birth date"


def test_decide_page_puts_the_judgments_first_and_folds_what_is_open():
    """Source order (spec §4): in Decide the judged card comes before the brief, the suggestions card leaves the main
    column, asking the agent returns the case to Prepare after one confirmation, and a brief from before the
    hand-over says so."""
    web = ROOT / "web" / "src"
    page = (web / "pages" / "CasePage.tsx").read_text()
    assert page.index("<JudgedCard") < page.index("<BriefPanel")
    assert '!prep && !inPart("decide") && <GuessesCard' in page
    card = (web / "pages" / "JudgedCard.tsx").read_text()
    for words in ("Judged before hand-over", "This holds for every case", "Not yet judged:",
                  "None of it is drawn, in the brief or in a letter.", "Send the case back to Prepare",
                  "Why send it back? (required)", "Send back to Prepare"):
        assert words in card, words
    gc = (web / "pages" / "GuessesCard.tsx").read_text()
    assert "This returns the case to Prepare, so its suggestions are judged before the officer acts." in gc
    assert "Return to Prepare and ask" in gc and 'action: "agent"' in gc
    assert "Made before the hand-over; run it again to include the judged links." in (web / "pages" / "BriefPanel.tsx").read_text()
    assert "Handed over to Decide by" in (web / "pages" / "CloseCase.tsx").read_text()


def test_the_worklist_reads_each_open_cases_part_and_the_prepare_lines(site):
    """pd1 part 3 (spec §11.3): GET /api/parts gives each open copy's part (it moves on hand-over and send back) and
    the worklist line of each check routed to Prepare, for cases not opened yet."""
    base, world, folder = site
    st, p = call(base, "/api/parts")
    assert st == 200 and p["parts"] == {}
    assert p["routes"] == {"R3": "R3 is not tested enough to trust alone", "R5": "R5 is not tested enough to trust alone",
                           "R6": "R6 is not tested enough to trust alone", "R9": "R9 often raises firms that did nothing wrong"}
    ref = "NV-T-043"
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    assert call(base, "/api/parts")[1]["parts"][ref] == {"part": "prepare", "line": "R3 is not tested enough to trust alone",
                                                        "firstLook": False}
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "handover", "wrong": "Two suppliers"})[0] == 200
    assert call(base, "/api/parts")[1]["parts"][ref] == {"part": "decide", "line": None, "firstLook": False}
    assert call(base, f"/api/case/{ref}/part", "POST", {"action": "sendback", "reason": "Look again"})[0] == 200
    assert call(base, "/api/parts")[1]["parts"][ref]["line"] == "Sent back from Decide"


def test_an_accepted_link_names_the_checks_it_makes_fire_and_the_page_says_so():
    """pd1 part 3: GET /part's judged lines carry `addsChecks`; the case page's tag, lede, band, first question and
    Relationships card read them, so none says "no check fired" alone beside a judgment that makes one fire."""
    src = (ROOT / "server.py").read_text()
    assert '"addsChecks"' in src
    web = ROOT / "web" / "src"
    assert "copyFires" in (web / "parts.ts").read_text()
    for f in ("pages/CasePage.tsx", "pages/CaseParts.tsx", "pages/Relationships.tsx"):
        assert "copyFires(" in (web / f).read_text(), f
    wl = (web / "pages" / "Worklist.tsx").read_text()
    assert "ready to decide" in wl and "preparing" in wl and "caseParts()" in wl


def test_judged_lines_name_the_checks_an_accepted_link_makes_fire(site):
    base, world, folder = site
    ref = "NV-T-043"
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    wi = json.dumps({"added": [{"check": "R4", "title": "", "members": [], "names": []}], "gone": []})

    def put(db):
        db.execute("CREATE (x:Guess {guessId: 'g-90', kind: 'same', a: 'NV-P-001', b: 'NV-P-002', refs: [], "
                   "status: 'accepted', decidedBy: 'Ana', decidedAt: '2026-12-09T09:00:00Z', whatIf: $w})", {"w": wi})
        db.flush()
    world.copies.run(ref, put)
    j = next(x for x in call(base, f"/api/case/{ref}/part")[1]["judged"] if x["guessId"] == "g-90")
    assert j["adds"] is True and j["addsChecks"] == ["R4"]
