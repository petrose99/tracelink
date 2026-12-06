"""The agent works on the case copy (step 4zd): it may write guesses there and nothing else, through two narrow tools;
its free Cypher stays read-only; the server, not the agent, works out what a guess would change; guesses never
appear as records; the scripted guesses for the demo cases work with no model key."""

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
from world.generate import build, write  # noqa: E402
from tests.test_casecopy import call  # noqa: E402

SCRIPT = json.loads(P.SCRIPT.read_text())


@pytest.fixture(scope="module")
def office(tmp_path_factory):
    d = tmp_path_factory.mktemp("guess")
    write(build(7), d / "w.rl").close()
    db = relate.connect(str(d / "w.rl"), read_only=True)
    yield db, checks.run(db), d
    db.close()


def copy_of(office, ref, sub):
    db, hits, d = office
    cc = C.CaseCopy(ref, d / sub)
    cc.make(db, "demo file", hits)
    return cc, hits


def run_on(cc):
    return lambda fn: fn(cc.open())


def test_scripted_guesses_are_stored_and_the_server_says_what_they_change(office):
    for ref, plan in SCRIPT["cases"].items():
        cc, hits = copy_of(office, ref, "scripted")
        before = checks.run(cc.open())
        res = P.investigate(run_on(cc), ref, cfg=False)
        assert res["mode"] == "scripted" and not res["refused"], (ref, res["refused"])
        gs = G.listing(cc.open())
        assert len(gs) == len(plan) and all(g["by"] == SCRIPT["by"] for g in gs)
        for g in gs:
            assert g["says"].startswith("With this guess") and g["whatIf"]["ms"] >= 0
            assert g["whatIf"]["added"] or g["whatIf"]["gone"], ref
        assert checks.run(cc.open()) == before            # a guess is never a record: the checks do not see it
        assert cc.check(hits)["same"]
        cc.close()


def test_what_if_names_the_new_finding(office):
    cc, _ = copy_of(office, "NV-T-043", "wi")
    P.investigate(run_on(cc), "NV-T-043", cfg=False)
    g = G.listing(cc.open())[0]
    assert [h["check"] for h in g["whatIf"]["added"]] == ["R2"]
    assert g["whatIf"]["added"][0]["members"] == ["NV-T-043"]
    assert g["whatIf"]["caseFirm"] == {"before": 1, "after": 2}
    assert g["says"] == "With this guess, R2 would also raise Kite Motors."
    cc.close()
    cc, _ = copy_of(office, "NV-T-047", "wi")     # the poor guess: one business under two names hides R4
    P.Desk(run_on(cc), "NV-T-047", "test").propose(          # not the agent's since 4zu part 5; the rules still hold
        "same", "NV-T-047", "NV-T-048", None, ["PAY-00077"], "one business under two names")
    g = G.listing(cc.open())[0]
    assert [h["check"] for h in g["whatIf"]["gone"]] == ["R4"] and not g["whatIf"]["added"]
    cc.close()


def test_a_guess_is_never_a_record(office):
    cc, _ = copy_of(office, "NV-T-051", "rec")
    P.investigate(run_on(cc), "NV-T-051", cfg=False)
    db = cc.open()
    g = G.listing(db)[0]
    assert not list(db.execute("MATCH (x:Guess) WHERE x.id IS NOT NULL RETURN x"))
    assert not list(db.execute("MATCH (x:Guess)-[]-() RETURN x"))
    assert not list(db.execute("MATCH (n {id: $i}) RETURN n", {"i": g["guessId"]}))
    graph = P.CopyGraph(run_on(cc))
    assert graph.exists([g["guessId"]]) == {g["guessId"]: False}
    assert not list(db.execute("MATCH (a {id: 'NV-P-049'})-[:DIRECTS]->(b {id: 'NV-T-052'}) RETURN a"))
    cc.close()


@pytest.mark.parametrize("kind,a,b,typ,refs,reason,says", [
    ("link", "NV-P-049", "NV-T-052", "DIRECTS", ["NOPE-1"], "x", "NOPE-1 is not in this case's copy"),
    ("link", "NV-P-049", "NV-T-999", "DIRECTS", ["taxpayer-register:NV-T-051"], "x", "NV-T-999 is not in"),
    ("link", "NV-T-051", "NV-T-052", "DIRECTS", ["taxpayer-register:NV-T-051"], "x", "DIRECTS goes from a Person"),
    ("link", "NV-P-049", "NV-T-051", "DIRECTS", ["taxpayer-register:NV-T-051"], "x", "already has"),
    ("link", "NV-P-049", "NV-T-052", "MARRIED", ["taxpayer-register:NV-T-051"], "x", "is one of"),
    ("link", "NV-P-049", "NV-T-052", "DIRECTS", [], "x", "cite the records"),
    ("link", "NV-P-049", "NV-T-052", "DIRECTS", ["taxpayer-register:NV-T-051"], "  ", "one-line reason"),
    ("same", "NV-P-049", "NV-T-052", None, ["taxpayer-register:NV-T-051"], "x", "both are firms, both people"),
    ("same", "NV-T-051", "NV-T-051", None, ["taxpayer-register:NV-T-051"], "x", "two different records"),
])
def test_refused_guesses_say_why(office, kind, a, b, typ, refs, reason, says):
    cc, _ = copy_of(office, "NV-T-051", "refuse")
    desk = P.Desk(run_on(cc), "NV-T-051", "test")
    r = desk.propose(kind, a, b, typ, refs, reason)
    assert says in r["error"] and not desk.made
    assert G.listing(cc.open()) == []
    cc.close()


def test_the_same_guess_twice_is_refused(office):
    cc, _ = copy_of(office, "NV-T-043", "twice")
    P.investigate(run_on(cc), "NV-T-043", cfg=False)
    res = P.investigate(run_on(cc), "NV-T-043", cfg=False)
    assert "already proposed as G-NV-T-043-1" in res["refused"][0]["error"]
    assert len(G.listing(cc.open())) == 1
    cc.close()


@pytest.mark.parametrize("q", ["CREATE (:X {id: 'a'})", "MATCH (n) SET n.x = 1", "MATCH (n) DETACH DELETE n",
                               "match (n) remove n.label", "MERGE (n:Taxpayer {id: 'x'})",
                               "CALL db.createLabel('X')", "MATCH (n) // comment\nDELETE n",
                               "LOAD CSV FROM 'x' AS r RETURN r", "MATCH (n) FOREACH (x IN [1] | SET n.y = x)"])
def test_free_cypher_on_the_copy_is_read_only(office, q):
    cc, _ = copy_of(office, "NV-T-043", "ro")
    graph = P.CopyGraph(run_on(cc))
    n = C.O.totals(cc.open())
    assert "error" in graph.cypher(q)
    assert C.O.totals(cc.open()) == n
    cc.close()


def test_plain_reads_pass_the_guard():
    for q in ["MATCH (t:Taxpayer {label: 'Set Create Delete'}) RETURN t.id",
              "MATCH (n) WHERE n.offset > 1 RETURN n.id ORDER BY n.id SKIP 1 LIMIT 2",
              "MATCH (t:Taxpayer) CALL { WITH t MATCH (t)-[:FILED]->(r) RETURN count(r) AS n } RETURN t.id, n",
              "MATCH (n) RETURN n.reset, n.created"]:
        assert P.not_a_read(q) is None, q


def test_a_stubbed_model_proposes_and_its_own_word_counts_for_nothing(office, monkeypatch):
    cc, _ = copy_of(office, "NV-T-043", "model")
    turns = iter([
        [("cypher", {"query": "CREATE (:Taxpayer {id: 'NV-T-900'})"})],
        [("propose_link", {"a": "FP-bluewatersupplyco", "b": "NV-T-043", "type": "OWNS", "refs": ["CUS-99999"],
                           "reason": "made-up record"})],
        [("propose_link", {"a": "FP-bluewatersupplyco", "b": "NV-T-043", "type": "OWNS",
                           "refs": ["CUS-00031"], "reason": "the supplier may own it"})],
        None,
    ])
    seen = []

    def fake_chat(messages, cfg, tools=None):
        seen.append(messages[-1])
        t = next(turns)
        if t is None:
            return {"role": "assistant", "content": '{"summary": "R9 passes and nothing else changes."}'}
        return {"role": "assistant", "content": None, "tool_calls": [
            {"id": f"c{i}", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(t)]}
    monkeypatch.setattr(B, "chat", fake_chat)
    res = P.investigate(run_on(cc), "NV-T-043", cfg={"key": "k", "base": "x", "model": "stub", "queue": []})
    assert res["mode"] == "agent" and res["made"] == ["G-NV-T-043-1"]
    assert "only read" in json.loads(seen[1]["content"])["error"]
    assert "CUS-99999 is not in" in res["refused"][0]["error"]
    assert "R2 would also raise Kite Motors" in json.loads(seen[3]["content"])["says"]
    g = G.listing(cc.open())[0]
    assert g["by"] == "stub" and "R2" in g["says"] and "R9" not in g["says"]
    assert not list(cc.open().execute("MATCH (t {id: 'NV-T-900'}) RETURN t"))
    cc.close()


def test_model_down_falls_back_to_the_scripted_guesses(office, monkeypatch):
    cc, _ = copy_of(office, "NV-T-044", "down")

    def down(messages, cfg, tools=None):
        raise B.ModelDown("stub: HTTP 503")
    monkeypatch.setattr(B, "ask_model", down)
    res = P.investigate(run_on(cc), "NV-T-044", cfg={"key": "k", "base": "x", "model": "stub", "queue": []})
    assert res["mode"] == "scripted" and "No model answered" in res["note"] and len(res["made"]) == 1
    cc.close()


def test_a_sealed_copy_takes_no_guess_and_the_seal_keeps_them(office):
    cc, _ = copy_of(office, "NV-T-055", "seal")
    P.investigate(run_on(cc), "NV-T-055", cfg=False)
    cc.seal()
    script = json.loads(cc.export.read_text())
    assert any("Guess" in b["cypher"] for b in script["batches"])
    res = P.investigate(run_on(cc), "NV-T-057", cfg=False)
    assert res["made"] == [] and "sealed" in res["refused"][0]["error"]
    cc.close()


# ---------- the server ----------

@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("gsrv")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()
    world.copies.close()


def test_server_guesses_offline(site, monkeypatch):
    base, _ = site
    monkeypatch.setattr(B, "config", lambda: None)
    st, none = call(base, "/api/case/NV-T-043/guesses")
    assert st == 200 and none["copy"] == "none" and none["guesses"] == []
    st, out = call(base, "/api/case/NV-T-043/guesses", "POST", {})
    assert st == 200 and out["copy"] == "open" and out["run"]["mode"] == "scripted"
    g = out["guesses"][0]
    assert g["guessId"] == "G-NV-T-043-1" and g["whatIf"]["added"][0]["check"] == "R2"
    assert call(base, "/api/case/NV-T-043/guesses")[1]["guesses"] == out["guesses"]
    assert call(base, "/api/case/NV-T-043/copy")[1]["check"]["same"] is True
    assert call(base, "/api/case/NV-T-043/seal", "POST", {})[0] == 200
    st, e = call(base, "/api/case/NV-T-043/guesses", "POST", {})
    assert st == 409 and "sealed" in e["error"]
    assert call(base, "/api/case/NV-X-1/guesses", "POST", {})[0] in (400, 404)
