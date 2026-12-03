"""The officer decides, the agent must listen (step 4ze): each guess shows what argues against it and the records it
rests on; accept needs every record opened and a reason; decisions go to an append-only ledger; a rejection is a
fact about two records that carries to every later case and is refused IN CODE; a decision waits when a cited record
changed since the copy, until "Get changes"."""

import json
import pathlib
import sys
import threading

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import propose as P  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import guesses as G  # noqa: E402
from tracelink import review as R  # noqa: E402
from world.generate import build, write  # noqa: E402
from tests.test_casecopy import call  # noqa: E402


@pytest.fixture(scope="module")
def office(tmp_path_factory):
    d = tmp_path_factory.mktemp("review")
    write(build(7), d / "w.rl").close()
    db = relate.connect(str(d / "w.rl"), read_only=True)
    yield db, checks.run(db), d
    db.close()


def copy_with_guesses(office, ref, sub, rejected=()):
    db, hits, d = office
    cc = C.CaseCopy(ref, d / sub)
    cc.make(db, "demo file", hits)
    res = P.investigate(lambda fn: fn(cc.open()), ref, cfg=False, rejected=rejected)
    return cc, res


def test_why_not_names_what_argues_against_the_poor_guess(office):
    cc, _ = copy_with_guesses(office, "NV-T-047", "why")
    g = G.listing(cc.open())[0]
    lines = R.why_not(cc.open(), g)
    assert lines[0].startswith("Each has its own tax number (NV-T-047, NV-T-048) and files its own returns")
    assert any(x.startswith("Registered at different addresses") for x in lines)
    assert any(x.startswith("Different bank accounts") for x in lines)
    cc.close()


def test_every_scripted_guess_has_a_why_not_and_its_records_open(office):
    for ref in json.loads(P.SCRIPT.read_text())["cases"]:
        cc, _ = copy_with_guesses(office, ref, "all")
        for g in G.listing(cc.open()):
            assert R.why_not(cc.open(), g), ref
            cards = R.cards(cc.open(), g["refs"])
            assert set(cards) == set(g["refs"]), ref           # every cited record opens on the copy
            v = R.versions(cc.open(), g["refs"])
            assert all(v.values()) and v == R.versions(office[0], g["refs"]), ref   # copy = office store
        cc.close()


def test_a_rejection_is_blocked_in_code_on_every_later_case(office, tmp_path):
    ledger = R.Ledger(tmp_path / "ledger.jsonl")
    cc, _ = copy_with_guesses(office, "NV-T-047", "rej")
    g = G.listing(cc.open())[0]
    reason, officer = R.check_decision(g, "reject", "  different tax numbers,\n addresses and accounts ", [], None)
    e = ledger.append(R.entry("NV-T-047", g, "reject", reason, officer, R.versions(office[0], g["refs"])))
    assert R.ruling(e) == "NV-T-047 is not NV-T-048" and officer == R.DEFAULT_OFFICER
    # the same guess from the other case, either way round, is refused with the officer's reason
    cc2, res = copy_with_guesses(office, "NV-T-048", "rej2", ledger.rejections())
    assert res["made"] == [] and len(res["refused"]) == 1
    err = res["refused"][0]["error"]
    assert "an officer ruled this out on case NV-T-047" in err and "different tax numbers, addresses and accounts" in err
    with pytest.raises(G.Refused, match="ruled this out"):
        G.check_guess(cc2.open(), "same", "NV-T-048", "NV-T-047", None, ["PAY-00077"], "again")
    assert G.listing(cc2.open()) == []
    # a stubbed live model proposing it is refused the same way: the prompt plays no part
    turns = iter([[("propose_same_taxpayer", {"a": "NV-T-048", "b": "NV-T-047", "refs": ["PAY-00077"],
                                              "reason": "they pay each other"})], None])

    def fake_chat(messages, cfg, tools=None):
        t = next(turns)
        if t is None:
            return {"role": "assistant", "content": '{"summary": "done"}'}
        return {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c0", "function": {"name": n, "arguments": json.dumps(a)}} for n, a in t]}
    B_chat = B.chat
    try:
        B.chat = fake_chat
        res = P.investigate(lambda fn: fn(cc2.open()), "NV-T-048", cfg={"key": "k", "base": "x", "model": "stub",
                                                                         "queue": []}, rejected=ledger.rejections())
    finally:
        B.chat = B_chat
    assert res["made"] == [] and "ruled this out" in res["refused"][0]["error"]
    # an accepted guess blocks nothing, and a link rejection is ordered with its type
    # the rejection is a link in the copy, either way round, carried once
    assert [dict(r) for r in cc2.open().execute(
        "MATCH (a)-[r:NOT_SAME]->(b) RETURN a.id AS a, b.id AS b, r.case AS c")] == \
        [{"a": "NV-T-047", "b": "NV-T-048", "c": "NV-T-047"}]
    # an accepted guess blocks nothing, and a link rejection is ordered with its type
    db = relate.connect(":memory:")
    db.execute("CREATE (:Person {id: 'NV-P-1'}), (:Taxpayer {id: 'NV-T-1'}), (:Taxpayer {id: 'NV-T-047'}), "
               "(:Taxpayer {id: 'NV-T-048'})")
    assert R.carry(db, [{**e, "decision": "accept"}]) == 0
    assert R.ruled_out(db, "same", None, "NV-T-047", "NV-T-048") is None
    R.carry(db, [{**e, "kind": "link", "type": "DIRECTS", "a": "NV-P-1", "b": "NV-T-1", "guessId": "G-x-9"}])
    assert R.ruled_out(db, "link", "DIRECTS", "NV-P-1", "NV-T-1") and \
        not R.ruled_out(db, "link", "OWNS", "NV-P-1", "NV-T-1") and \
        not R.ruled_out(db, "link", "DIRECTS", "NV-T-1", "NV-P-1") and \
        not R.ruled_out(db, "same", None, "NV-P-1", "NV-T-1")
    db.close()
    cc.close()
    cc2.close()


@pytest.mark.parametrize("decision,reason,seen,says", [
    ("maybe", "x", [], "accept or reject"),
    ("reject", "   ", [], "one-line reason"),
    ("reject", "x" * 241, [], "one line"),
    ("accept", "fine", [], "open every record"),
    ("accept", "fine", ["company-register:NV-T-047:NV-P-047"], "2 not opened"),
])
def test_bad_decisions_say_why(office, decision, reason, seen, says):
    cc, _ = copy_with_guesses(office, "NV-T-047", "bad")
    g = G.listing(cc.open())[0]
    with pytest.raises(ValueError, match=says):
        R.check_decision(g, decision, reason, seen, None)
    cc.close()


def test_the_ledger_only_grows(tmp_path):
    led = R.Ledger(tmp_path / "l.jsonl")
    led.append({"a": 1, "decision": "accept"})
    first = (tmp_path / "l.jsonl").read_text()
    led.append({"a": 2, "decision": "reject"})
    assert (tmp_path / "l.jsonl").read_text().startswith(first)
    assert [e["a"] for e in led.entries()] == [1, 2] and [e["a"] for e in led.rejections()] == [2]


# ---------- through the server ----------

@pytest.fixture()
def site(tmp_path):
    write(build(7), tmp_path / "w.rl").close()
    srv, world = server.serve(tmp_path / "w.rl", 0, quiet=True, office_uri="off", cases_dir=tmp_path / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, tmp_path / "cases"
    srv.shutdown()
    world.copies.close()


def test_server_officer_rejects_and_the_agent_cannot_propose_it_again(site, monkeypatch):
    base, world, folder = site
    monkeypatch.setattr(B, "config", lambda: None)
    assert call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": "G-NV-T-047-1"})[0] == 409   # no copy yet
    st, out = call(base, "/api/case/NV-T-047/guesses", "POST", {})
    g = out["guesses"][0]
    assert g["whyNot"] and set(out["records"]) == set(g["refs"]) and out["ledger"]["decisions"] == 0
    st, e = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "accept",
                                                            "reason": "ok", "seen": []})
    assert st == 400 and "open every record" in e["error"]
    st, d = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "reject",
                                                            "reason": "different tax numbers", "seen": []})
    assert st == 200 and d["ruling"] == "NV-T-047 is not NV-T-048" and d["guesses"][0]["status"] == "rejected"
    assert d["guesses"][0]["decisionReason"] == "different tax numbers" and d["ledger"]["decisions"] == 1
    line = json.loads((folder / "ledger.jsonl").read_text().splitlines()[0])
    assert line["decision"] == "reject" and line["case"] == "NV-T-047" and line["officer"] == R.DEFAULT_OFFICER
    assert [r["id"] for r in line["records"]] == g["refs"] and all(r["version"] for r in line["records"])
    st, e = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "accept",
                                                            "reason": "changed my mind", "seen": g["refs"]})
    assert st == 400 and "already decided" in e["error"]
    st, again = call(base, "/api/case/NV-T-048/guesses", "POST", {})
    assert st == 200 and again["run"]["made"] == [] and "different tax numbers" in again["run"]["refused"][0]["error"]
    assert call(base, "/api/ledger")[1]["entries"][0]["guessId"] == g["guessId"]
    # 4zt part 3: the rejection is a link in the office's review file and in both case copies
    assert [(x["kind"], x["a"], x["b"], x["case"]) for x in world.review.rejections()] == \
        [("same", "NV-T-047", "NV-T-048", "NV-T-047")]
    q = "MATCH (a)-[r:NOT_SAME]->(b) RETURN a.id AS a, b.id AS b, r.reason AS why"
    for ref in ("NV-T-047", "NV-T-048"):
        assert world.copies.run(ref, lambda db: [dict(r) for r in db.execute(q)]) == \
            [{"a": "NV-T-047", "b": "NV-T-048", "why": "different tax numbers"}], ref


def test_server_decision_waits_when_a_record_changed_until_get_changes(site, monkeypatch):
    base, world, _ = site
    monkeypatch.setattr(B, "config", lambda: None)
    g = call(base, "/api/case/NV-T-043/guesses", "POST", {})[1]["guesses"][0]
    # the copy and the office store disagree on one cited record (here: the copy was written to)
    world.copies.run("NV-T-043", lambda db: (db.execute("MATCH (n {id: 'CUS-00031'}) SET n.units = 1"), db.flush()))
    body = {"guessId": g["guessId"], "decision": "accept", "reason": "same supplier, same price", "seen": g["refs"]}
    st, e = call(base, "/api/case/NV-T-043/decide", "POST", body)
    assert st == 409 and e["changed"] == [{"id": "CUS-00031", "state": "changed"}]
    assert not (world.ledger.path.is_file() and world.ledger.entries())       # nothing written while it waits
    st, r = call(base, "/api/case/NV-T-043/refresh", "POST", {})
    assert st == 200 and r["check"]["same"] is True
    kept = call(base, "/api/case/NV-T-043/guesses")[1]["guesses"]
    assert [x["guessId"] for x in kept] == [g["guessId"]] and kept[0]["status"] == "proposed"
    st, d = call(base, "/api/case/NV-T-043/decide", "POST", body)
    assert st == 200 and d["guesses"][0]["status"] == "accepted" and d["ruling"] is None
    assert call(base, "/api/case/NV-T-043/seal", "POST", {})[0] == 200
    assert call(base, "/api/case/NV-T-043/decide", "POST", body)[0] == 409
    assert call(base, "/api/case/NV-T-043/refresh", "POST", {})[0] == 409


# ---------- 4zt part 3: rejections as links in Relate ----------

def _old_rejection(rejected, kind, type_, a, b):
    """The Python rule before 4zt part 3, kept frozen to show Relate answers the same."""
    k = R.pair(kind, type_, a, b)
    for e in reversed(list(rejected or [])):
        if e.get("decision") == "reject" and R.pair(e["kind"], e.get("type"), e["a"], e["b"]) == k:
            return e
    return None


def test_relate_rules_out_exactly_what_the_old_python_rule_did():
    """Random ledgers of accepts and rejects (same either way round, links with a type, repeats with newer reasons)
    against every guess between the records: review/ruled-out.cypher on the carried links gives the old refusal."""
    import random
    ids = ["NV-T-1", "NV-T-2", "NV-T-3", "NV-P-1", "NV-P-2", "NV-F-1"]
    types = ["DIRECTS", "OWNS", "HOLDS", "LOCATED_AT"]
    rnd = random.Random(7)
    asked = blocked = 0
    for trial in range(25):
        db = relate.connect(":memory:")
        db.execute("UNWIND $ids AS i CREATE (:Rec {id: i})", {"ids": ids})
        ledger = []
        for n in range(rnd.randint(0, 9)):
            a, b = rnd.sample(ids, 2)
            kind = rnd.choice(["same", "link"])
            ledger.append({"at": f"2026-12-0{1 + n // 5}T10:0{n % 5}:00Z", "officer": "o", "case": rnd.choice(ids[:3]),
                           "guessId": f"G-{trial}-{n}", "kind": kind, "type": rnd.choice(types) if kind == "link" else None,
                           "a": a, "b": b, "decision": rnd.choice(["reject", "reject", "accept"]),
                           "reason": f"reason {n}"})
        R.carry(db, ledger)
        for a in ids:
            for b in ids:
                if a == b:
                    continue
                for kind, t in [("same", None)] + [("link", x) for x in types]:
                    old = _old_rejection(ledger, kind, t, a, b)
                    new = R.ruled_out(db, kind, t, a, b)
                    asked += 1
                    assert (old is None) == (new is None), (kind, t, a, b, ledger)
                    if old:
                        blocked += 1
                        assert R.refusal(new) == R.refusal(old)
        db.close()
    assert asked > 2000 and blocked > 50


def test_the_review_file_holds_every_rejection_and_is_made_again_from_the_ledger(tmp_path):
    led = R.Ledger(tmp_path / "ledger.jsonl")
    base = {"officer": "o", "case": "NV-T-047", "type": None, "reason": "r"}
    led.append({**base, "at": "2026-12-01T10:00:00Z", "guessId": "G-1", "kind": "same", "a": "NV-T-047",
                "b": "NV-T-048", "decision": "reject"})
    led.append({**base, "at": "2026-12-01T10:01:00Z", "guessId": "G-2", "kind": "same", "a": "NV-T-047",
                "b": "NV-T-049", "decision": "accept"})
    rv = R.ReviewGraph(tmp_path / "review.rl", led)
    got = rv.rejections()
    assert [(x["kind"], x["a"], x["b"], x["guessId"]) for x in got] == [("same", "NV-T-047", "NV-T-048", "G-1")]
    e = led.append({**base, "at": "2026-12-01T10:02:00Z", "guessId": "G-3", "kind": "link", "type": "DIRECTS",
                    "a": "NV-P-1", "b": "NV-T-047", "decision": "reject"})
    rv.add(e)
    assert [(x["kind"], x["type"], x["seq"]) for x in rv.rejections()] == [("same", None, 0), ("link", "DIRECTS", 1)]
    rv.close()
    (tmp_path / "review.rl").unlink()                     # lost: made again from the ledger at start
    rv = R.ReviewGraph(tmp_path / "review.rl", led)
    assert len(rv.rejections()) == 2
    rv.close()
