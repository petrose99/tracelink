"""The information request's letter stage (step 4zv part 2): a letter in six headed parts is signed off with a
fingerprint, can be changed only before it is sent (which clears the sign-off), and is marked sent with an answer date
28 days on. Each step is a ledger line and sits on the case copy's note; the seal carries the letter as signed, and
verify_case checks it again. "Information request sent" needs the letter marked sent."""

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from tracelink import letter as L  # noqa: E402
from tracelink import verify_case as V  # noqa: E402
from tests.test_casecopy import call  # noqa: E402
from tests.test_parts import ready  # noqa: E402
from tests.test_review import site  # noqa: E402,F401

REF = "NV-T-047"


def test_the_six_parts_are_the_same_on_the_page_and_on_the_server():
    ts = (ROOT / "web" / "src" / "letterStage.ts").read_text()
    m = re.search(r"export const HEADINGS = \[([^\]]+)\]", ts)
    assert m and re.findall(r'"([^"]+)"', m.group(1)) == list(L.HEADINGS)
    assert f"ANSWER_DAYS = {L.ANSWER_DAYS}" in ts and L.DUE_SLOT in ts


def test_a_letter_missing_a_part_or_with_an_empty_part_is_not_signed_off():
    assert L.missing_parts(V.DEMO_LETTER) == []
    no_next = V.DEMO_LETTER.replace("What happens next\n", "")
    assert L.missing_parts(no_next) == ["What happens next"]
    empty = re.sub(r"What to send\n(- .*\n)+", "What to send\n\n", V.DEMO_LETTER)
    assert L.missing_parts(empty) == ["What to send"]
    with pytest.raises(ValueError, match='"What to send" part'):
        L.act(L.state({}), {"action": "signoff", "text": empty})
    with pytest.raises(ValueError, match="answer date"):
        L.act(L.state({}), {"action": "signoff", "text": V.DEMO_LETTER.replace(L.DUE_SLOT, "1 January 2027")})
    with pytest.raises(ValueError, match="case brief"):
        L.act(L.state({}), {"action": "signoff", "text": V.DEMO_LETTER}, briefed=False)


def test_sign_off_change_and_send_in_order_and_the_answer_date_is_28_days_on():
    st, f = L.act(L.state({}), {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"})
    assert st["state"] == "signed" and st["sha"] == L.sha(V.DEMO_LETTER) and f["line"].startswith("Letter signed off by A. Officer")
    with pytest.raises(ValueError, match="already signed off"):
        L.act(st, {"action": "signoff", "text": V.DEMO_LETTER})
    back, f = L.act(st, {"action": "change"})
    assert back == {"state": "draft"} and "sign-off is cleared" in f["line"]
    with pytest.raises(ValueError, match="sign off the letter before"):
        L.act(back, {"action": "sent"})
    sent, f = L.act(st, {"action": "sent"})
    assert sent["state"] == "sent" and sent["sha"] == st["sha"]          # the date is a stamp: same fingerprint
    assert L.due("2026-12-05T09:15:00Z") == "2027-01-02" and sent["due"] == L.due(sent["sentAt"])
    with pytest.raises(ValueError, match="not sent yet"):
        L.act(sent, {"action": "change"})
    assert L.state(L.props(sent)) == sent and L.state(L.props(back)) == {"state": "draft"}
    assert L.seal_part(sent)["line"].startswith("Letter: signed off by A. Officer; no second look asked for; sent ")


def test_the_letter_route_keeps_the_steps_on_the_copy_and_in_the_ledger(site, monkeypatch):
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)          # offline: no model calls
    url = f"/api/case/{REF}/letter"
    assert call(base, url)[1]["state"] == "draft"
    assert call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER})[0] == 409      # no copy yet
    assert call(base, f"/api/case/{REF}/copy", "POST", {})[0] == 200
    st, e = call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER})
    assert st == 400 and "case brief" in e["error"]
    assert call(base, f"/api/case/{REF}/brief", "POST", {})[0] == 200
    st, s = call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"})
    assert st == 200 and s["state"] == "signed" and s["signedBy"] == "A. Officer"
    assert call(base, url)[1]["sha"] == L.sha(V.DEMO_LETTER)
    # "Get changes" makes the copy again: the signed letter comes back with it
    assert call(base, f"/api/case/{REF}/refresh", "POST", {})[0] == 200
    assert call(base, url)[1]["state"] == "signed"
    assert call(base, url, "POST", {"action": "change"})[1]["state"] == "draft"
    assert call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER})[0] == 200
    st, s = call(base, url, "POST", {"action": "sent"})
    assert st == 200 and s["state"] == "sent" and s["due"] == L.due(s["sentAt"])
    lines = [x for x in map(json.loads, (folder / "ledger.jsonl").read_text().splitlines()) if x["decision"] != "part"]
    assert [x["step"] for x in lines] == ["signoff", "change", "signoff", "sent"]
    ready(base, world, REF)
    st, c = call(base, f"/api/case/{REF}/close", "POST", {"outcome": "request-sent", "reason": "Asked for the contracts"})
    assert st == 200 and c["seal"]["letter"]["text"] == V.DEMO_LETTER and c["closed"]["letterSent"] is True
    assert call(base, url, "POST", {"action": "change"})[0] == 409                                   # sealed
    got = call(base, url)[1]
    assert got["sealed"] is True and got["state"] == "sent"
    r = V.verify(folder / f"{REF}.seal.json")
    assert r["ok"], r["problems"]
    assert any(x.startswith("matches    the information request: Letter: signed off by") for x in r["lines"])


def test_a_firm_no_check_fired_on_has_no_letter_and_cannot_close_as_request_sent(site):
    base, world, folder = site
    quiet = next(t for t in sorted(world.cases.taxpayers) if not any(t in h["members"] for h in world.cases.hits))
    assert call(base, f"/api/case/{quiet}/copy", "POST", {})[0] == 200
    assert call(base, f"/api/case/{quiet}/letter", "POST", {"action": "signoff", "text": V.DEMO_LETTER})[0] == 409
    ready(base, world, quiet)
    st, e = call(base, f"/api/case/{quiet}/close", "POST", {"outcome": "request-sent", "reason": "x"})
    assert st == 400 and "no information request" in e["error"]


def test_the_page_builds_the_shipped_demo_letter_from_the_offline_brief(site, monkeypatch):
    """The demo case file's letter (verify_case.DEMO_LETTER) is the letter the case page builds for NV-T-047."""
    import subprocess
    import urllib.request
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)
    case = json.loads(urllib.request.urlopen(f"{base}/data/cases/{REF}.json").read())
    b = call(base, f"/api/case/{REF}/brief", "POST", {})[1]
    out = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(ROOT / "web" / "scripts" / "case-order.mjs")],
                         input=json.dumps({"letters": [{"ref": REF, "firm": REF, "hits": case["hits"], "brief": b}]}),
                         capture_output=True, text=True, timeout=60, check=True)
    x = json.loads(out.stdout)["letters"][0]
    assert all(c["ok"] for c in x["checks"]), x["checks"]
    text = x["text"].replace("Tax officer\n", "Demo officer\n")
    assert text == V.DEMO_LETTER


# ---- 4zv part 3: the second look (letter-stage-ux.md §4–§6) ----

MINE = {"guessId": "G-NV-T-003-1", "kind": "same", "status": "accepted", "a": "P-1", "b": "P-2", "aName": "Rosa Reyes",
        "bName": "R. Reyes", "decidedBy": "A. Officer", "decidedAt": "2026-12-04T14:05:00Z"}


def _signed(guesses=(), who="A. Officer"):
    return L.act(L.state({}), {"action": "signoff", "text": V.DEMO_LETTER, "officer": who}, guesses=guesses)[0]


def test_the_rule_asks_for_a_look_only_when_the_signer_accepted_the_link_themselves():
    st = _signed([MINE])
    assert st["lookRule"] == "Rosa Reyes and R. Reyes, 2026-12-04" and st["lookRuleKind"] == "match"
    assert "lookRule" not in _signed([{**MINE, "decidedBy": "B. Colleague"}])        # someone else's judgment
    assert "lookRule" not in _signed([{**MINE, "status": "proposed"}])
    assert "lookRule" not in _signed([{**MINE, "status": "rejected"}])
    assert _signed([{**MINE, "kind": "link", "decidedBy": " a.  officer "}])["lookRuleKind"] == "link"
    # the rule asks: Mark as sent waits until a look is given or "No second look" is written
    with pytest.raises(ValueError, match="second look is asked for"):
        L.act(st, {"action": "sent"})
    # no rule: sending goes on, and the seal keeps its earlier shape exactly
    plain = _signed()
    sent, _ = L.act(plain, {"action": "sent"})
    assert "look" not in L.seal_part(sent) and "no second look asked for" in L.seal_part(sent)["line"]


def test_ask_then_agree_lets_the_letter_go_and_the_seal_names_the_reviewer():
    st = _signed([MINE])
    with pytest.raises(ValueError, match="A second look needs someone else"):
        L.act(st, {"action": "ask", "reviewer": "a. officer"})
    asked, f = L.act(st, {"action": "ask", "reviewer": "Lindiwe P."})
    assert asked["look"] == "asked" and asked["lookOf"] == "Lindiwe P."
    assert f["line"].startswith("Second look asked of Lindiwe P. by officer on this computer") and "rule: rests on the signer's own match" in f["line"]
    with pytest.raises(ValueError, match="Lindiwe P.'s second look"):
        L.act(asked, {"action": "sent"})
    with pytest.raises(ValueError, match="A second look needs someone else"):
        L.act(asked, {"action": "look", "reviewer": "A. Officer", "result": "agree"})
    with pytest.raises(ValueError, match="type your own name"):
        L.act(asked, {"action": "look", "result": "agree"})
    ok, f = L.act(asked, {"action": "look", "reviewer": "Lindiwe P.", "result": "agree"})
    assert ok["look"] == "agreed" and ok["lookSha"] == st["sha"] and f["line"].endswith(f"agreed · fingerprint {st['sha'][:8]}")
    sent, _ = L.act(ok, {"action": "sent"})
    seal = L.seal_part(sent)
    assert ", agreed; sent " in seal["line"] and seal["line"].startswith("Letter: signed off by A. Officer; second look by Lindiwe P., ")
    assert seal["look"]["lookBy"] == "Lindiwe P." and L.state(L.props(sent)) == sent


def test_a_stop_or_a_change_is_passed_only_by_changing_the_letter_which_then_needs_a_new_look():
    asked = L.act(_signed([MINE]), {"action": "ask", "reviewer": "Lindiwe P."})[0]
    with pytest.raises(ValueError, match="one line"):
        L.act(asked, {"action": "look", "reviewer": "Lindiwe P.", "result": "stop"})
    stop, f = L.act(asked, {"action": "look", "reviewer": "Lindiwe P.", "result": "stop", "line": "Question 2 asks about prices"})
    assert f["line"].endswith(': stopped: "Question 2 asks about prices"')
    for b in ({"action": "sent"}, {"action": "nolook", "reason": "only officer"}, {"action": "ask", "reviewer": "Sam"}):
        with pytest.raises(ValueError):
            L.act(stop, b)
    draft, _ = L.act(stop, {"action": "change"})
    assert draft["state"] == "draft" and draft["look"] == "stopped"
    same, _ = L.act(draft, {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"}, guesses=[MINE])
    assert same["look"] == "stopped"          # the same text signed again: the stop stands
    with pytest.raises(ValueError):
        L.act(same, {"action": "sent"})
    again, f = L.act(draft, {"action": "signoff", "text": V.DEMO_LETTER + "\n", "officer": "A. Officer"}, guesses=[MINE])
    assert again["look"] == "stale" and "needs a new look" in f["line"]
    with pytest.raises(ValueError, match="needs a new look"):
        L.act(again, {"action": "sent"})
    waived, f = L.act(again, {"action": "nolook", "reason": "Lindiwe is on leave until January"})
    assert f["line"].startswith('No new look: "Lindiwe is on leave until January"')
    sent, _ = L.act(waived, {"action": "sent"})
    assert L.seal_part(sent)["line"].startswith('Letter: signed off by A. Officer; no second look: "Lindiwe is on leave')
    # asked again in place of the waiver: the earlier reviewer's result is cleared, the new ask waits
    re_ask, _ = L.act(again, {"action": "ask", "reviewer": "Lindiwe P."})
    assert re_ask["look"] == "asked" and "lookLine" not in re_ask
    # a change asked for: Change the letter, never "No second look"
    chg = L.act(asked, {"action": "look", "reviewer": "Lindiwe P.", "result": "change", "line": "Say why we write first"})[0]
    with pytest.raises(ValueError, match="change the letter first"):
        L.act(chg, {"action": "nolook", "reason": "x"})


def test_no_second_look_needs_a_reason_and_a_change_clears_it():
    st = _signed([MINE])
    with pytest.raises(ValueError, match="one line"):
        L.act(st, {"action": "nolook", "reason": "  "})
    w, f = L.act(st, {"action": "nolook", "reason": "I am the only officer at this station this month"})
    assert w["look"] == "waived" and f["line"].startswith('No second look: "I am the only officer')
    back, _ = L.act(w, {"action": "change"})
    assert "look" not in back and "noLook" not in back
    st2 = L.act(back, {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"}, guesses=[MINE])[0]
    with pytest.raises(ValueError, match="second look is asked for"):
        L.act(st2, {"action": "sent"})


def test_the_second_look_on_the_server_reaches_the_ledger_the_seal_and_verify_case(site, monkeypatch):
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)
    url = f"/api/case/{REF}/letter"
    assert call(base, f"/api/case/{REF}/copy", "POST", {})[0] == 200
    assert call(base, f"/api/case/{REF}/brief", "POST", {})[0] == 200
    assert call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"})[0] == 200
    st, e = call(base, url, "POST", {"action": "look", "reviewer": "Lindiwe P.", "result": "agree"})
    assert st == 400 and "no second look is asked for" in e["error"]
    st, s = call(base, url, "POST", {"action": "ask", "reviewer": "Lindiwe P."})
    assert st == 200 and s["look"] == "asked"
    st, s = call(base, url, "POST", {"action": "look", "reviewer": "Lindiwe P.", "result": "agree"})
    assert st == 200 and s["look"] == "agreed" and call(base, url)[1]["lookBy"] == "Lindiwe P."
    assert call(base, url, "POST", {"action": "sent"})[0] == 200
    lines = [x for x in map(json.loads, (folder / "ledger.jsonl").read_text().splitlines()) if x["decision"] != "part"]
    assert [x["step"] for x in lines] == ["signoff", "ask", "look", "sent"]
    ready(base, world, REF)
    st, c = call(base, f"/api/case/{REF}/close", "POST", {"outcome": "request-sent", "reason": "Asked for the contracts"})
    assert st == 200 and c["seal"]["letter"]["look"]["lookBy"] == "Lindiwe P."
    r = V.verify(folder / f"{REF}.seal.json")
    assert r["ok"], r["problems"]
    assert any("second look by Lindiwe P." in x for x in r["lines"])


def test_the_server_reads_the_case_suggestions_for_the_rule(site, monkeypatch):
    from tracelink import guesses as G
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)
    url = f"/api/case/{REF}/letter"
    assert call(base, f"/api/case/{REF}/copy", "POST", {})[0] == 200
    assert call(base, f"/api/case/{REF}/brief", "POST", {})[0] == 200
    monkeypatch.setattr(G, "listing", lambda db: [{**MINE, "decidedBy": L.DEFAULT_OFFICER}])
    st, s = call(base, url, "POST", {"action": "signoff", "text": V.DEMO_LETTER})
    assert st == 200 and s["lookRuleKind"] == "match"
    st, e = call(base, url, "POST", {"action": "sent"})
    assert st == 400 and "second look is asked for" in e["error"]
    assert call(base, url, "POST", {"action": "nolook", "reason": "One officer in this demo"})[0] == 200
    assert call(base, url, "POST", {"action": "sent"})[0] == 200


def test_the_browser_and_the_server_take_the_same_second_look_steps_with_the_same_words():
    """web/src/letterStage.ts letterAct (the static site) against tracelink/letter.py act, step by step."""
    import subprocess
    steps = [{"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"}, {"action": "sent"},
             {"action": "ask", "reviewer": "A. OFFICER"}, {"action": "ask", "reviewer": "Lindiwe P."},
             {"action": "look", "reviewer": "Lindiwe P.", "result": "stop"},
             {"action": "look", "reviewer": "Lindiwe P.", "result": "stop", "line": "Question 2 asks too much"},
             {"action": "nolook", "reason": "x"}, {"action": "change"},
             {"action": "signoff", "text": V.DEMO_LETTER, "officer": "A. Officer"}, {"action": "sent"},
             {"action": "nolook", "reason": "On leave"}, {"action": "sent"}]
    out = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(ROOT / "web" / "scripts" / "look-parity.mjs")],
                         input=json.dumps({"ref": REF, "guesses": [MINE], "steps": steps}),
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    cur = L.state({})
    day = re.compile(r"\d{4}-\d{2}-\d{2}(T[\d:]+Z)?")
    for body, got in zip(steps, js):
        try:
            cur, f = L.act(cur, body, guesses=[MINE])
        except ValueError as e:
            assert got.get("error") == str(e), (body, got)
            continue
        assert "error" not in got, (body, got)
        assert day.sub("D", got["line"]) == day.sub("D", f["line"]), body
        assert day.sub("D", got["seal"] or "") == day.sub("D", (L.seal_part(cur) or {}).get("line", "")), body
        strip = lambda st: {k: v for k, v in st.items() if not k.endswith("At") and k != "due"}  # noqa: E731
        assert strip(got["state"]) == strip(cur), body
