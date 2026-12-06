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
    lines = [json.loads(x) for x in (folder / "ledger.jsonl").read_text().splitlines()]
    assert [x["step"] for x in lines] == ["signoff", "change", "signoff", "sent"]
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
