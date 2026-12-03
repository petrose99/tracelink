"""Brief me as a procedure (step 4zo): agent/procedures/brief.yaml walked by agent/runtime.py, each run kept in the
case copy as a small graph (agent/trace.py). The model is always mocked here."""

import json
import pathlib
import sys
import threading
import urllib.request

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import runtime as R  # noqa: E402
from agent import trace as T  # noqa: E402
from agent.graph import Graph  # noqa: E402
from world.generate import build, write  # noqa: E402

TIN = "NV-T-047"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(scope="module")
def g():
    return Graph(ROOT / "data" / "demo.rl")


def model(monkeypatch, *answers):
    """A fake model that gives these answers in turn (a str is the reply's text; an Exception is raised)."""
    calls = []
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    it = iter(answers)

    def chat(messages, cfg, tools=None):
        calls.append({"messages": messages, "tools": tools})
        a = next(it)
        if isinstance(a, Exception):
            raise a
        return {"role": "assistant", "content": a}
    monkeypatch.setattr(B, "chat", chat)
    return calls


def real_refs(g):
    return next(h for h in g.run_checks(TIN))["refs"][:2]


def good(g, **extra):
    return json.dumps({"summary": "s", "raises_question": True,
                       "findings": [{"text": "The firm and its peer share a director.", "refs": real_refs(g)}],
                       "may_say": [], "ask": [], **extra})


def path(b):
    return [s["step"] for s in b["run"]["steps"]]


# ---------- the procedure file and the runtime ----------

def test_procedure_file_loads_and_every_route_names_a_step():
    p = R.load("brief")
    names = [s["name"] for s in p["steps"]]
    assert names[:3] == ["gather", "draft", "guard"] and {"fix", "reguard", "deliver", "offline"} <= set(names)
    moves = R.edges(p)
    assert ("after_guard", "fix", "ROUTES_TO", "fix") in moves and ("draft", "offline", "ROUTES_TO", "model failed") in moves
    assert all(a in names and b in names for a, b, _, _ in moves)


def test_each_step_sees_only_its_inputs_and_sets_only_its_outputs():
    p = {"procedure": "t", "version": 1, "steps": [
        {"name": "a", "kind": "script", "inputs": ["x"], "outputs": ["y"]},
        {"name": "b", "kind": "end", "inputs": ["y"], "outputs": ["z"]}]}
    seen = {}
    h = {"a": lambda i: seen.setdefault("a", i) and {"y": 1}, "b": lambda i: seen.setdefault("b", i) and {"z": 2}}
    state, run = R.walk(p, h, {"x": 0, "secret": "s"})
    assert seen == {"a": {"x": 0}, "b": {"y": 1}} and state["z"] == 2 and run["outcome"] == "b"
    with pytest.raises(R.ProcedureError, match="does not declare"):
        R.walk(p, {"a": lambda i: {"y": 1, "w": 3}, "b": lambda i: {"z": 2}}, {"x": 0})
    with pytest.raises(R.ProcedureError, match="needs x"):
        R.walk(p, h, {})


def test_a_step_never_runs_twice():
    p = {"procedure": "t", "version": 1, "steps": [
        {"name": "a", "kind": "script", "inputs": [], "outputs": ["v"]},
        {"name": "r", "kind": "router", "on": "v", "inputs": ["v"], "routes": [{"when": "again", "to": "a"}]},
        {"name": "e", "kind": "end", "inputs": [], "outputs": []}]}
    with pytest.raises(R.ProcedureError, match="twice"):
        R.walk(p, {"a": lambda i: {"v": "again"}, "e": lambda i: {}}, {})


# ---------- the four paths ----------

def test_passed_goes_straight_to_deliver_with_one_model_call(g, monkeypatch):
    calls = model(monkeypatch, good(g))
    b = B.brief(g, TIN)
    assert path(b) == ["gather", "draft", "guard", "after_guard", "deliver"]
    assert b["mode"] == "agent" and len(b["findings"]) == 1 and b["run"]["modelCalls"] == 1 and len(calls) == 1
    assert calls[0]["tools"] == []                 # the draft step offers the model no tools
    facts = json.loads(calls[0]["messages"][1]["content"].split("The facts:\n", 1)[1])
    assert facts["firm"]["id"] == TIN and {h["check"] for h in facts["checks"]} == {"R4"}
    gather = b["run"]["steps"][0]
    assert gather["inputKeys"] == ["firm"] and set(real_refs(g)) <= set(gather["read"])


def test_guard_fail_fixes_once_then_delivers(g, monkeypatch):
    bad = good(g, may_say=[{"text": "made up", "refs": ["PAY-99999"]}])
    fixed = json.dumps({"lines": [{"was": 1, "section": "may_say", "text": "The payments may be ordinary trade.",
                                   "refs": real_refs(g)}]})
    calls = model(monkeypatch, bad, fixed)
    b = B.brief(g, TIN)
    assert path(b) == ["gather", "draft", "guard", "after_guard", "fix", "reguard", "after_reguard", "deliver"]
    assert b["mode"] == "agent" and b["may_say"][0]["text"].startswith("The payments") and b["dropped"] == []
    assert b["checked"]["fixed"] == 1 and len(calls) == 2
    sent = calls[1]["messages"][1]["content"]
    assert "PAY-99999" in sent and "not read in this run" in sent      # the fix sees the failed line and why


def test_second_fail_goes_offline(g, monkeypatch):
    bad = good(g, may_say=[{"text": "made up", "refs": ["PAY-99999"]}])
    still = json.dumps({"lines": [{"was": 1, "section": "may_say", "text": "still made up", "refs": ["PAY-88888"]}]})
    model(monkeypatch, bad, still)
    b = B.brief(g, TIN)
    assert path(b)[-2:] == ["after_reguard", "offline"] and b["mode"] == "offline"
    assert "brief written from the nine checks" in b["note"]
    assert b["run"]["steps"][-2]["route"] == {"when": "else", "to": "offline"}


@pytest.mark.parametrize("answer", ["", "not json at all", json.dumps({"summary": "s"}),
                                    B.ModelDown("m: HTTP 503")])
def test_model_error_or_empty_goes_offline(g, monkeypatch, answer):
    model(monkeypatch, answer)
    b = B.brief(g, TIN)
    assert path(b) == ["gather", "draft", "offline"] and b["mode"] == "offline" and b["findings"]
    assert b["run"]["steps"][1]["route"]["when"] == "model failed" and b["note"]


def test_nothing_held_up_stops(g, monkeypatch):
    model(monkeypatch, json.dumps({"summary": "s", "findings": [{"text": "x", "refs": ["PAY-99999"]}]}))
    b = B.brief(g, TIN)
    assert path(b)[-2:] == ["after_guard", "offline"] and b["run"]["steps"][3]["summary"] == "stop → offline"


def test_no_key_takes_the_offline_route_without_a_note(g):
    b = B.brief(g, TIN)
    assert path(b) == ["gather", "draft", "offline"] and b["mode"] == "offline" and "note" not in b
    assert b["run"]["model"] is None and b["run"]["modelCalls"] == 0


def test_ask_walks_its_own_procedure_with_no_tools(g, monkeypatch):
    calls = model(monkeypatch, json.dumps({"calls": [], "missing": "a loan contract"}))
    b = B.brief(g, TIN, "who else does its director run?")
    assert b["run"]["procedure"] == "ask" and calls[0]["tools"] == []   # 4zp: the model only picks fixed questions


# ---------- the trace in the case copy ----------

def test_trace_round_trips_and_untaken_moves_are_the_fix_and_offline_routes(g, monkeypatch, tmp_path):
    model(monkeypatch, good(g))
    b = B.brief(g, TIN)
    db = relate.connect(str(tmp_path / "copy.rl"))
    for r in g.rows("MATCH (n) WHERE n.id IN $ids RETURN n.id AS id, labels(n)[0] AS l",
                    {"ids": b["run"]["steps"][0]["read"]}):
        db.execute(f"CREATE (:{r['l']} {{id: $id}})", {"id": r["id"]})
    proc = R.load("brief")
    links = T.write_run(db, proc, b["run"], case=TIN)
    assert links >= 3
    steps = T.run_path(db, b["run"]["id"])
    assert [s["step"] for s in steps] == path(b) and steps[0]["linked"] >= 3
    untaken = {(m["from"], m["to"]) for m in T.untaken(db)}
    assert {("after_guard", "fix"), ("after_guard", "offline"), ("draft", "offline"), ("fix", "reguard"),
            ("after_reguard", "offline")} <= untaken
    assert ("after_guard", "deliver") not in untaken and ("gather", "draft") not in untaken
    T.write_run(db, proc, b["run"] | {"id": "run-z"}, case=TIN)       # the procedure is written once, runs add up
    assert list(db.execute("MATCH (p:Procedure) RETURN count(p) AS n"))[0]["n"] == 1
    assert list(db.execute("MATCH (s:Step) RETURN count(s) AS n"))[0]["n"] == len(proc["steps"])
    assert [r["id"] for r in T.read_runs(db)] == [b["run"]["id"], "run-z"]
    stored = json.dumps([dict(r["x"]) for r in db.execute("MATCH (x) RETURN properties(x) AS x")], default=str)
    assert "You are a case agent" not in stored and '"k"' not in stored        # no prompts, no key
    db.close()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("proc")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, office_uri="off", cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, d
    srv.shutdown()


def test_server_keeps_the_run_in_the_case_copy_never_the_office_store(site):
    base, world, d = site
    req = urllib.request.Request(base + f"/api/case/{TIN}/brief", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        b = json.loads(r.read())
    assert b["trace"]["kept"] and b["trace"]["file"].endswith(f"{TIN}.rl") and b["procedure"]["steps"]
    assert all(r in b["records"] for s in b["run"]["steps"] for r in s["read"] if r in b["records"])
    n = world.copies.run(TIN, lambda db: list(db.execute("MATCH (r:AgentRun) RETURN count(r) AS n"))[0]["n"])
    assert n == 1
    office = world.pool.submit(lambda: list(world.db.execute(
        "MATCH (x) WHERE x:AgentRun OR x:StepRun OR x:Procedure RETURN count(x) AS n"))[0]["n"]).result()
    assert office == 0
    world.copies.refresh(TIN)                                       # "Get changes" puts the runs back
    assert world.copies.run(TIN, lambda db: [r["id"] for r in T.read_runs(db)]) == [b["run"]["id"]]
    chk = world.copies.status(TIN)["check"]
    assert chk["same"]                                              # the trace changes no check's findings


def test_the_case_file_export_carries_the_runs(g, monkeypatch, tmp_path):
    """The seal's export (tracelink/dump.py) matches nodes on `id`: every trace node has one, so a rebuilt copy has
    the same runs, steps and links."""
    from tracelink import dump as D
    model(monkeypatch, good(g))
    b = B.brief(g, TIN)
    db = relate.connect(str(tmp_path / "a.rl"))
    T.write_run(db, R.load("brief"), b["run"], case=TIN)
    script = D.dump(db)
    db2 = relate.connect(str(tmp_path / "b.rl"))
    from tracelink import casecopy as C
    C.load(db2, script)
    count = "MATCH (x) WHERE x:Procedure OR x:Step OR x:AgentRun OR x:StepRun OPTIONAL MATCH (x)-[r]->() RETURN count(DISTINCT x) AS n, count(r) AS r"
    assert list(db.execute(count)) == list(db2.execute(count))
    assert [s["step"] for s in T.run_path(db2, b["run"]["id"])] == path(b)
    db.close()
    db2.close()


# ---------- the moves come from Relate (step 4zt) ----------

def _old_next(proc, name, failed=False, value=None):
    """The walk's moves as the Python runtime picked them before 4zt (file order, a router's routes, on_error)."""
    steps = proc["steps"]
    i = [s["name"] for s in steps].index(name)
    s = steps[i]
    if failed:
        return s.get("on_error")
    if s["kind"] == "router":
        routes = {str(r["when"]): r["to"] for r in s["routes"]}
        return routes.get(value, routes.get("else"))
    if s["kind"] == "end":
        return None
    return steps[i + 1]["name"] if i + 1 < len(steps) else None


@pytest.mark.parametrize("name", ["brief", "ask"])
def test_relate_picks_the_same_move_as_the_old_python_walk_for_every_step(name):
    p = R.load(name)
    mv = R.Moves(p)
    try:
        assert [s["name"] for s in mv.steps()] == [s["name"] for s in p["steps"]]
        for s in p["steps"]:
            values = [str(r["when"]) for r in s.get("routes") or []] + ["no such value"]
            for v in values if s["kind"] == "router" else [None]:
                got = mv.next(s["name"], value=v)
                assert (got[0] if got else None) == _old_next(p, s["name"], value=v), (s["name"], v)
            if s["kind"] != "router":
                got = mv.next(s["name"], failed=True)
                assert (got[0] if got else None) == s.get("on_error"), s["name"]
    finally:
        mv.close()


def test_the_walk_follows_the_graph_not_the_file():
    p = {"procedure": "t", "version": 1, "steps": [
        {"name": "a", "kind": "script", "inputs": [], "outputs": ["v"]},
        {"name": "r", "kind": "router", "on": "v", "inputs": ["v"],
         "routes": [{"when": "go", "to": "b"}, {"when": "else", "to": "c"}]},
        {"name": "b", "kind": "end", "inputs": [], "outputs": []},
        {"name": "c", "kind": "end", "inputs": [], "outputs": []}]}
    h = {"a": lambda i: {"v": "go"}, "b": lambda i: {}, "c": lambda i: {}}
    _, run = R.walk(p, h, {})
    assert [s["step"] for s in run["steps"]] == ["a", "r", "b"] and run["movesAsked"] == 2
    db = relate.connect(":memory:")
    try:
        T.write_procedure(db, p)       # the same seed, then one route changed in Relate only
        db.execute("MATCH (:Step {name: 'r'})-[m:ROUTES_TO {when: 'go'}]->() DELETE m")
        db.execute("MATCH (a:Step {name: 'r'}), (c:Step {name: 'c'}) CREATE (a)-[:ROUTES_TO {when: 'go'}]->(c)")
        _, run = R.walk(p, h, {}, db=db)
        assert [s["step"] for s in run["steps"]] == ["a", "r", "c"] and run["steps"][1]["route"]["to"] == "c"
    finally:
        db.close()


def test_the_case_copy_keeps_the_step_graph_the_walk_used(g, monkeypatch, tmp_path):
    model(monkeypatch, good(g))
    b = B.brief(g, TIN)
    db = relate.connect(str(tmp_path / "copy.rl"))
    try:
        T.write_run(db, R.load("brief"), b["run"], case=TIN)
        mv = R.Moves(R.load("brief"), db=db)
        assert [s["name"] for s in mv.steps()][:3] == ["gather", "draft", "guard"]
        taken = [s["step"] for s in b["run"]["steps"]]
        for s, nxt in zip(b["run"]["steps"], taken[1:]):     # every move the run took, asked again of the kept copy
            r = s.get("route")
            failed = bool(r and r["when"] == "model failed")
            got = mv.next(s["step"], failed=failed, value=None if failed or not r else r["when"])
            assert got and got[0] == nxt, s["step"]
    finally:
        db.close()
