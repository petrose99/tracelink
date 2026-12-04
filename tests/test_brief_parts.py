"""Step 4r: the brief in three parts (what our records show / what the firm may say / what to ask the firm), strict
source checking, the information request text, and GET /api/sources behind "Check the brief's sources".

No test here reaches a real model: the key is removed and `chat` is stubbed."""

import json
import pathlib
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import request as Q  # noqa: E402
from agent.graph import Graph  # noqa: E402


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(scope="module")
def g():
    return Graph(ROOT / "data" / "demo.rl")


def test_every_flagged_firm_gets_three_parts_all_cited(g):
    firms = sorted({m for h in g.run_checks() for m in h["members"]})
    assert len(firms) >= 15
    for tin in firms:
        b = B.offline(g, tin)
        assert b["findings"] and b["may_say"] and b["ask"] and not b["dropped"], tin
        lines = b["findings"] + b["may_say"] + b["ask"]
        refs = [r for x in lines for r in x["refs"]]
        assert all(x["refs"] for x in lines), tin
        assert all(g.exists(refs).values()), tin
        fired = {h["check"] for h in g.run_checks(tin)}
        assert {x["check"] for x in b["may_say"]} == fired == {x["check"] for x in b["ask"]}
        for a in b["ask"]:
            assert a["question"].endswith("?") and len(a["documents"]) >= 2
        for m in b["may_say"]:
            assert " If so, " in m["text"] and "{" not in m["text"]
        own = {r for h in g.run_checks(tin) for r in h["refs"]}
        assert {r for x in b["may_say"] + b["ask"] for r in x["refs"]} <= own, "parts 2 and 3 cite the hit's records"


def test_parts_cite_the_right_kind_of_record(g):
    b = B.offline(g, "NV-T-047")
    cards = g.cards([r for x in b["may_say"] for r in x["refs"]])
    nominee = next(x for x in b["may_say"] if "nominee" in x["text"])
    assert {cards[r]["kind"] for r in nominee["refs"]} == {"Register row"}
    market = next(x for x in b["may_say"] if "market prices" in x["text"])
    assert {cards[r]["kind"] for r in market["refs"]} == {"Payment"}
    assert "Zephyr Pharma (NV-T-048)" in b["ask"][0]["question"]


def test_a_firm_with_no_check_gets_no_parts(g):
    hit = {m for h in g.run_checks() for m in h["members"]}
    tin = next(t["id"] for t in g.taxpayers() if t["id"] not in hit)
    b = B.offline(g, tin)
    assert b["may_say"] == [] and b["ask"] == []


def test_verify_is_strict_in_every_part(g):
    real = ["PAY-00077", "company-register:NV-T-047:NV-P-047"]
    out = B.verify(g, {
        "findings": [{"text": "ok", "refs": real}, {"text": "half", "refs": real + ["PAY-99999"]},
                     {"text": "bare", "refs": []}],
        "may_say": [{"text": "maybe", "refs": real[:1]}, {"text": "made up", "refs": ["NV-T-999"]}],
        "ask": [{"question": "q?", "documents": ["d"], "refs": real[1:]}, {"question": "nothing?", "documents": []}],
    })
    assert [x["text"] for x in out["findings"]] == ["ok"]
    assert [x["text"] for x in out["may_say"]] == ["maybe"]
    assert [x["question"] for x in out["ask"]] == ["q?"] and out["ask"][0]["documents"] == ["d"]
    why = {(d["section"], d.get("text") or d.get("question")): d["reason"] for d in out["dropped"]}
    assert why == {("findings", "half"): "PAY-99999 is not in the store", ("findings", "bare"): "it cites no record",
                   ("may_say", "made up"): "NV-T-999 is not in the store", ("ask", "nothing?"): "it cites no record"}


def test_live_answer_in_three_parts_is_checked(g, monkeypatch):
    real = next(h for h in g.run_checks("NV-T-047"))["refs"]
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    monkeypatch.setattr(B, "chat", lambda messages, cfg, tools=None: {"role": "assistant", "content": json.dumps({
        "summary": "s", "findings": [{"text": "f", "refs": real}],
        "may_say": [{"text": "a declared group", "refs": real[:2]}, {"text": "a loan", "refs": ["LOAN-1"]}],
        "ask": [{"question": "why?", "documents": ["contracts"], "refs": real[2:]}]})})
    b = B.brief(g, "NV-T-047")
    assert b["mode"] == "agent" and len(b["findings"]) == 1 and len(b["may_say"]) == 1 and len(b["ask"]) == 1
    # Brief me refuses an id its reads never returned (step 4zr): it is not looked up, let alone pulled in
    assert b["dropped"] == [{"text": "a loan", "refs": ["LOAN-1"], "section": "may_say", "unknownRefs": ["LOAN-1"],
                             "refused": True,
                             "reason": "LOAN-1 was not read in this run (the agent may cite only the case's firms "
                                       "and the records its reads returned)"}]
    assert "may_say" in B.SYSTEM and "ask" in B.SYSTEM


def test_request_text(g):
    b = B.offline(g, "NV-T-047")
    t = Q.request_text(b, "Elm Minerals", "NV-T-047")
    assert t.startswith("Information request to Elm Minerals (NV-T-047)\n")
    assert "1. What is the shared director's role" in t and "PAY-00077" in t and "   - the board minutes approving them" in t


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    srv, world = server.serve(ROOT / "data" / "demo.rl", 0, quiet=True, cases_dir=tmp_path_factory.mktemp("cases"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_sources_endpoint(site):
    base, _ = site
    code, b = get(base + "/api/sources?ids=PAY-00077,company-register%3ANV-T-047%3ANV-P-047,PAY-99999")
    assert code == 200 and b["engine"] == "Relate" and b["ms"] >= 0
    assert b["records"] == [{"id": "PAY-00077", "found": True, "kind": "Payment"},
                            {"id": "company-register:NV-T-047:NV-P-047", "found": True, "kind": "Register row"},
                            {"id": "PAY-99999", "found": False, "kind": None}]
    assert get(base + "/api/sources")[0] == 400
    assert get(base + "/api/sources?ids=" + ",".join(f"X{i}" for i in range(201)))[0] == 400


def test_brief_over_http_has_name_and_cards_for_every_part(site):
    base, world = site
    world.forget_briefs()
    req = urllib.request.Request(base + "/api/case/NV-T-047/brief", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        b = json.loads(r.read())
    assert b["name"] == "Elm Minerals" and b["ask"] and b["may_say"]
    assert {r for k in ("findings", "may_say", "ask") for x in b[k] for r in x["refs"]} <= set(b["records"])


def test_in_short_names_who_and_what_without_codes_or_numbers(g):
    """4zw: "In short" says who is linked to whom, by what, and that it is a question; the check code moves to a label."""
    import re
    b = B.offline(g, "NV-T-047")
    s = b["summary"]
    assert not re.search(r"\d", s) and "NV-" not in s
    assert "Elm Minerals" in s and "Zephyr Pharma" in s and "not a finding" in s
    f = b["findings"][0]
    assert f["check"] == "R4" and f["checkName"].startswith("Common director") and not f["text"].startswith("R4")
    group = B.offline(g, "NV-T-043")
    ctx = [x for x in group["findings"] if x.get("context")]
    assert len(ctx) >= 5 and not group["findings"][0].get("context")
    assert B.offline(g, "NV-T-001")["summary"] == "No relationship check fired on Birch Hardware."
