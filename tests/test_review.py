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


SAME_REFS = ["company-register:NV-T-047:NV-P-047", "company-register:NV-T-048:NV-P-047", "PAY-00077"]
SAME_WHY = "Rosa Lima is on the register of both firms and they pay each other; they may be one business under two names."


def same_guess(run, ref, rejected=()):
    """The poor same-entry guess (NV-T-047 and NV-T-048 one business), stored through the Desk's own rules. Since 4zu
    part 5 the agent cannot make it (same-entry suggestions come from record matching), but the decision rules for
    a 'same' guess are the ones record matching's suggestions use, so the tests keep this fixture."""
    desk = P.Desk(run, ref, "test", rejected)
    desk.propose("same", "NV-T-047", "NV-T-048", None, SAME_REFS, SAME_WHY)
    return {"made": [g["guessId"] for g in desk.made], "refused": desk.refused}


def copy_with_same(office, ref, sub, rejected=()):
    db, hits, d = office
    cc = C.CaseCopy(ref, d / sub)
    cc.make(db, "demo file", hits)
    return cc, same_guess(lambda fn: fn(cc.open()), ref, rejected)


def test_why_not_names_what_argues_against_the_poor_guess(office):
    cc, _ = copy_with_same(office, "NV-T-047", "why")
    g = G.listing(cc.open())[0]
    lines = R.why_not(cc.open(), g)
    assert lines[0].startswith("Each has its own tax number and files its own returns")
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
    cc, _ = copy_with_same(office, "NV-T-047", "rej")
    g = G.listing(cc.open())[0]
    reason, officer = R.check_decision(g, "reject", "  different tax numbers,\n addresses and accounts ", [], None)
    e = ledger.append(R.entry("NV-T-047", g, "reject", reason, officer, R.versions(office[0], g["refs"])))
    assert R.ruling(e) == "NV-T-047 is not NV-T-048" and officer == R.DEFAULT_OFFICER
    # the same guess from the other case, either way round, is refused with the officer's reason
    cc2, res = copy_with_same(office, "NV-T-048", "rej2", ledger.rejections())
    assert res["made"] == [] and len(res["refused"]) == 1
    err = res["refused"][0]["error"]
    assert "an officer ruled this out on case NV-T-047" in err and "different tax numbers, addresses and accounts" in err
    with pytest.raises(G.Refused, match="ruled this out"):
        G.check_guess(cc2.open(), "same", "NV-T-048", "NV-T-047", None, ["PAY-00077"], "again")
    assert G.listing(cc2.open()) == []
    # a stubbed live model asking for it is refused outright: same-entry suggestions come from record matching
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
    assert res["made"] == [] and res["refused"][0]["error"] == P.SAME_FROM_MATCHING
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
    cc, _ = copy_with_same(office, "NV-T-047", "bad")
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
    assert call(base, "/api/case/NV-T-047/copy", "POST", {})[0] == 200
    from tests.test_parts import to_prepare
    to_prepare(base, "NV-T-047")                  # pd1: links are judged in Prepare (NV-T-047 opens in Decide)
    assert same_guess(lambda fn: world.copies.run("NV-T-047", fn), "NV-T-047")["made"]
    st, out = call(base, "/api/case/NV-T-047/guesses")
    g = out["guesses"][0]
    assert g["whyNot"] and set(out["records"]) == set(g["refs"]) and out["ledger"]["decisions"] == 0
    assert g["whyNotFrom"] and set(g["whyNotFrom"]) <= set(out["whyNotQueries"])      # 4zt part 4: "Show the Cypher"
    assert out["whyNotQueries"]["10-own-tax-number"].lstrip().startswith("MATCH")
    st, e = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "accept",
                                                            "reason": "ok", "seen": []})
    assert st == 400 and "open every record" in e["error"]
    st, d = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "reject",
                                                            "reason": "different tax numbers", "seen": []})
    assert st == 200 and d["ruling"] == "NV-T-047 is not NV-T-048" and d["guesses"][0]["status"] == "rejected"
    assert d["guesses"][0]["decisionReason"] == "different tax numbers" and d["ledger"]["decisions"] == 1
    line = [x for x in map(json.loads, (folder / "ledger.jsonl").read_text().splitlines())
            if x["decision"] != "part"][0]
    assert line["decision"] == "reject" and line["case"] == "NV-T-047" and line["officer"] == R.DEFAULT_OFFICER
    assert [r["id"] for r in line["records"]] == g["refs"] and all(r["version"] for r in line["records"])
    st, e = call(base, "/api/case/NV-T-047/decide", "POST", {"guessId": g["guessId"], "decision": "accept",
                                                            "reason": "changed my mind", "seen": g["refs"]})
    assert st == 400 and "already decided" in e["error"]
    assert call(base, "/api/case/NV-T-048/copy", "POST", {})[0] == 200
    again = same_guess(lambda fn: world.copies.run("NV-T-048", fn), "NV-T-048", world.review.rejections())
    assert again["made"] == [] and "different tax numbers" in again["refused"][0]["error"]
    assert [e for e in call(base, "/api/ledger")[1]["entries"] if e["decision"] != "part"][0]["guessId"] == g["guessId"]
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
    assert not [e for e in world.ledger.entries() if e["decision"] != "part"]   # nothing written while it waits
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


# ---------- 4zt part 4: why-not as Cypher files ----------

def _one(db, q, p):
    r = R._rows(db, q, p)
    return r[0] if r else {}


def _set(db, q, key):
    return sorted({str(r["x"]) for r in R._rows(db, q, {"k": key}) if r["x"] is not None})


def _ls(xs):
    return ", ".join(xs)


def _old_why_not(db, g):
    """The Python why-not before 4zt part 4, kept frozen to show the review/why-not/ files say the same."""
    a, b, an, bn = g["a"], g["b"], g.get("aName") or g["a"], g.get("bName") or g["b"]
    lab = {k: _one(db, "MATCH (n {id: $k}) RETURN labels(n) AS l, n.label AS name, n.sector AS sector, "
                       "n.country AS country", {"k": k}) for k in (a, b)}
    la, lb = set(lab[a].get("l") or []), set(lab[b].get("l") or [])
    out = []
    if g["kind"] == "same":
        if "Taxpayer" in la & lb:
            ra = _one(db, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", {"k": a}).get("n", 0)
            rb = _one(db, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", {"k": b}).get("n", 0)
            out.append("Each has its own tax number" +       # 4zu part 5: no ids in the line
                       (f" and files its own returns ({ra} and {rb} in the copy)." if ra and rb else "."))
            for rel, what in (("LOCATED_AT", "Registered at different addresses"), ("HOLDS", "Different bank accounts")):
                q = f"MATCH (n {{id: $k}})-[:{rel}]->(x) RETURN coalesce(x.label, x.id) AS x"
                xa, xb = _set(db, q, a), _set(db, q, b)
                if xa and xb and not set(xa) & set(xb):
                    out.append(f"{what}: {_ls(xa)} / {_ls(xb)}.")
            sa, sb = lab[a].get("sector"), lab[b].get("sector")
            if sa and sb and sa != sb:
                out.append(f"Different trades on the register: {sa} / {sb}.")
        elif "Person" in la & lb:
            out.append(f"The register keeps them as two people ({a}, {b}).")
            q = "MATCH (n {id: $k})-[:DIRECTS]->(t) RETURN t.label AS x"
            xa, xb = _set(db, q, a), _set(db, q, b)
            if xa and xb and not set(xa) & set(xb):
                out.append(f"Each directs a different firm: {an} directs {_ls(xa)}; {bn} directs {_ls(xb)}.")
        elif "ForeignParty" in la & lb:
            ca, cb = lab[a].get("country"), lab[b].get("country")
            if ca and cb and ca != cb:
                out.append(f"Different countries: {ca} / {cb}.")
        if an == bn:
            out.append("Same name, different entries: they could be namesakes.")
    else:
        t = g.get("type")
        if t in ("DIRECTS", "OWNS"):
            out.append(f"No register row says {an} {'directs' if t == 'DIRECTS' else 'owns part of'} {bn}.")
            if "Person" in la:
                n = _one(db, "MATCH (p:Person) WHERE p.label = $n AND p.id <> $k RETURN count(p) AS n",
                         {"n": an, "k": a}).get("n", 0)
                if n:
                    out.append(f"{n} other {'person' if n == 1 else 'people'} in the copy {'is' if n == 1 else 'are'} "
                               f"also called {an}: a namesake is possible.")
                q = "MATCH ({id: $k})-[:DIRECTS]->(:Taxpayer)-[:LOCATED_AT]->(x) RETURN x.label AS x"
                xa = _set(db, q, a)
                xb = _set(db, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", b)
                if xa and xb and not set(xa) & set(xb):
                    out.append(f"{an}'s firms are at other addresses than {bn} ({_ls(xa)} / {_ls(xb)}).")
            if "ForeignParty" in la:
                out.append(f"Selling to a firm is also what an unrelated supplier does"
                           + (f"; {an} is abroad ({lab[a]['country']})." if lab[a].get("country") else "."))
        elif t == "HOLDS":
            h = _set(db, "MATCH (x)-[:HOLDS]->({id: $k}) RETURN x.label AS x", b)
            if h:
                out.append(f"The bank's registry lists {_ls(h)} as the holder of {b}.")
        elif t == "LOCATED_AT":
            h = _set(db, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", a)
            if h:
                out.append(f"{an} is registered at {_ls(h)}.")
    return out or ["Nothing in the copy argues against it; the records only hint at it."]


def _why_not_pairs(db, rnd, n):
    """Random guesses between the records of a graph: same-kind pairs within a label, links of every type, names as
    the register has them, the same name on both, or none."""
    by = {}
    for r in R._rows(db, "MATCH (n) WHERE n.id IS NOT NULL RETURN n.id AS id, labels(n) AS l, n.label AS name"):
        by.setdefault((r["l"] or ["?"])[0], []).append(r)
    allr = [r for rs in by.values() for r in rs]
    out = []
    for _ in range(n):
        kind = rnd.choice(["same", "link"])
        pool = rnd.choice(list(by.values())) if kind == "same" and rnd.random() < 0.8 else allr
        if len(pool) < 2:
            continue
        x, y = rnd.sample(pool, 2)
        names = rnd.choice(["register", "register", "same", "none"])
        an = x["name"] if names != "none" else None
        bn = (x["name"] if names == "same" else y["name"]) if names != "none" else None
        out.append({"kind": kind, "type": rnd.choice(["DIRECTS", "OWNS", "HOLDS", "LOCATED_AT", "TRADES"])
                    if kind == "link" else None, "a": x["id"], "b": y["id"], "aName": an, "bName": bn})
    return out


def test_relate_why_not_says_exactly_what_the_old_python_did(office):
    """Every scripted guess on every demo case, random guesses between the records of each copy, and a small graph
    made for the edge cases (no sector, shared address, namesakes, a supplier with no country, an unnamed account):
    the files in review/why-not/ give the old lines, word for word and in order."""
    import random
    rnd = random.Random(11)
    asked, lines = 0, set()
    for ref in [*json.loads(P.SCRIPT.read_text())["cases"], "NV-T-047", "NV-T-048"]:
        cc, _ = copy_with_guesses(office, ref, "wn")
        if ref in ("NV-T-047", "NV-T-048"):        # no scripted guess since 4zu part 5: the old poor guess instead
            same_guess(lambda fn: fn(cc.open()), ref)
        db = cc.open()
        for g in G.listing(db) + _why_not_pairs(db, rnd, 120):
            old, new = _old_why_not(db, g), R.why_not(db, g)
            assert new == old, (ref, g, old, new)
            asked += 1
            lines.update(new)
        cc.close()
    edge = relate.connect(":memory:")
    edge.execute("""
      CREATE (t1:Taxpayer {id: 'T1', label: 'Acme', sector: 'retail'}), (t2:Taxpayer {id: 'T2', label: 'Acme'}),
             (t3:Taxpayer {id: 'T3', label: 'Bolt', sector: 'mining'}), (t4:Taxpayer {id: 'T4', label: 'Bolt', sector: 'mining'}),
             (ad1:Address {id: 'A1', label: '1 High St'}), (ad2:Address {id: 'A2', label: '2 Low Rd'}), (ad3:Address {id: 'A3'}),
             (k1:BankAccount {id: 'K1'}), (k2:BankAccount {id: 'K2', label: 'acct 2'}),
             (p1:Person {id: 'P1', label: 'Ann Lee'}), (p2:Person {id: 'P2', label: 'Ann Lee'}), (p3:Person {id: 'P3', label: 'Ann Lee'}),
             (p4:Person {id: 'P4', label: 'Bo Ng'}),
             (f1:ForeignParty {id: 'F1', label: 'Oro', country: 'XA'}), (f2:ForeignParty {id: 'F2', label: 'Oro'}),
             (f3:ForeignParty {id: 'F3', label: 'Oro', country: 'XB'}),
             (t1)-[:LOCATED_AT]->(ad1), (t2)-[:LOCATED_AT]->(ad2), (t2)-[:LOCATED_AT]->(ad3), (t3)-[:LOCATED_AT]->(ad1),
             (t4)-[:LOCATED_AT]->(ad1), (t1)-[:HOLDS]->(k1), (t2)-[:HOLDS]->(k2), (t3)-[:HOLDS]->(k1), (p4)-[:HOLDS]->(k1),
             (p1)-[:DIRECTS]->(t1), (p2)-[:DIRECTS]->(t2), (p2)-[:DIRECTS]->(t3), (p3)-[:DIRECTS]->(t1),
             (t1)-[:FILED]->(:Return {id: 'R1'}), (t3)-[:FILED]->(:Return {id: 'R2'})""")
    for g in _why_not_pairs(edge, rnd, 600):
        assert R.why_not(edge, g) == _old_why_not(edge, g), g
        asked += 1
    edge.close()
    assert asked > 1500
    for start in ("Each has its own tax number", "Registered at different addresses", "Different bank accounts",
                  "No register row says", "Same name, different entries", "The register keeps them as two people",
                  "Selling to a firm", "The bank's registry lists", "Nothing in the copy"):
        assert any(x.startswith(start) for x in lines), start
