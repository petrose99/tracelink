"""Step 4zm, the live model holds up: no model is reached here (config and chat are stubbed).

An empty or failed model answer gives a labelled fallback, never a blank card; overlapping agent requests wait their
turn (and can see their place) instead of a 429; a run's model calls end at a time limit; a brief is shown again,
dated, while the case copy is unchanged; every run records its model calls, tokens and seconds."""

import json
import pathlib
import sys
import threading
import time
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import trace as T  # noqa: E402
from tracelink.agentqueue import AgentQueue, Busy  # noqa: E402
from world.generate import build, write  # noqa: E402
from tests.test_brief_api import flagged, http_error, post  # noqa: E402


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("live")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


def get(base, path):
    with urllib.request.urlopen(base + path) as r:
        return json.loads(r.read())


def fake(monkeypatch, answer, models=("m1",), delay=0.0, run_s=120, tokens=(100, 20)):
    """A stub model: `answer(messages, tools)` gives the reply text (or a dict message); records every call."""
    calls = []
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": models[0], "queue": list(models[1:]),
                                              "tried": [], "t0": time.monotonic(),
                                              "deadline": time.monotonic() + run_s, "log": []})

    def chat(messages, cfg, tools=None):
        calls.append(cfg["model"])
        time.sleep(delay)
        got = answer(messages, tools)
        if isinstance(got, Exception):
            raise got
        cfg["_usage"] = {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}
        return got if isinstance(got, dict) else {"role": "assistant", "content": got}
    monkeypatch.setattr(B, "chat", chat)
    return calls


def good_brief(world, tin):
    real = next(h for h in world.cases.hits if tin in h["members"])["refs"][:2]
    return lambda m, t: json.dumps({"summary": "s", "findings": [{"text": "cited", "refs": real}]})


def test_empty_answer_gives_the_labelled_offline_brief(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    fake(monkeypatch, lambda m, t: "   ")
    code, b = post(base, f"/api/case/{flagged(world)}/brief", {})
    assert code == 200 and b["mode"] == "offline" and b["findings"]
    assert "empty answer" in b["note"] and "written from the nine checks" in b["note"]
    assert b["run"]["usage"]["calls"] == 1 and b["run"]["usage"]["answered"] == 1


def test_run_time_limit_ends_model_calls(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    calls = fake(monkeypatch, lambda m, t: "{}", run_s=0)
    code, b = post(base, f"/api/case/{flagged(world)}/brief", {})
    assert code == 200 and b["mode"] == "offline" and not calls
    assert f"within the run's {B.RUN_S} s" in b["note"]


def test_chat_waits_no_longer_than_the_run_has_left():
    cfg = {"deadline": time.monotonic() + 5}
    assert 4 < B.left(cfg) <= 5 and B.left({}) == B.CHAT_TIMEOUT_S
    assert B.left({"deadline": time.monotonic() - 1}) == 0


def test_usage_recorded_in_the_run_and_its_trace(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    tin = flagged(world)
    fake(monkeypatch, good_brief(world, tin), tokens=(1200, 300))
    code, b = post(base, f"/api/case/{tin}/brief", {})
    u = b["run"]["usage"]
    assert code == 200 and b["mode"] == "agent"
    assert u["calls"] == 1 and u["tokensIn"] == 1200 and u["tokensOut"] == 300 and u["models"] == ["m1"]
    assert u["firstAnswerSeconds"] is not None
    runs = world.copies.run(tin, T.read_runs)
    mine = next(r for r in runs if r["id"] == b["run"]["id"])
    assert mine["usage"]["calls"] == 1 and mine["usage"]["tokensIn"] == 1200 and mine["usage"]["tokensOut"] == 300


def test_unchanged_copy_reuses_the_brief_and_again_asks_anew(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    tin = flagged(world)
    calls = fake(monkeypatch, good_brief(world, tin))
    code, first = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and first["mode"] == "agent" and not first["kept"] and len(calls) == 1
    code, same = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and same["kept"] and same["keptAt"] and same["findings"] == first["findings"]
    assert len(calls) == 1, "an unchanged copy costs no model call"
    code, again = post(base, f"/api/case/{tin}/brief", {"again": True})
    assert code == 200 and not again["kept"] and len(calls) == 2
    # a record changes in the case copy: the kept brief is not shown again
    world.copies.run(tin, lambda db: (db.execute("MATCH (t:Taxpayer {id: $id}) SET t.note = 'changed'", {"id": tin}),
                                      db.flush()))
    code, fresh = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and not fresh["kept"] and len(calls) == 3


def test_agent_work_does_not_change_the_fingerprint(site):
    base, world = site
    tin = flagged(world)
    world.copies.open(tin)
    fp = world.copies.fingerprint(tin)
    world.copies.run(tin, lambda db: (db.execute("CREATE (:AgentRun {id: 'x-run'})"),
                                      db.execute("CREATE (:Guess {guessId: 'x-g'})"), db.flush()))
    assert world.copies.fingerprint(tin) == fp
    world.copies.run(tin, lambda db: (db.execute("MATCH (n) WHERE n.id = 'x-run' OR n.guessId = 'x-g' DETACH DELETE n"),
                                      db.flush()))
    assert world.copies.fingerprint("NV-T-99998") is None


def test_overlapping_requests_queue_instead_of_429(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    tins = [h["members"][0] for h in world.cases.hits][:3]
    seen = {}

    def slow(m, t):
        return json.dumps({"summary": "s", "findings": []})
    fake(monkeypatch, slow, delay=0.6)
    out = {}

    def go(i, tin):
        out[i] = post(base, f"/api/case/{tin}/brief", {"ticket": f"tab-{i}", "again": True})
    ts = [threading.Thread(target=go, args=(i, t)) for i, t in enumerate(tins)]
    for t in ts:
        t.start()
        time.sleep(0.15)
    for _ in range(20):         # while the first runs, the others can see their place in the line
        q = get(base, "/api/agent/queue?ticket=tab-2")
        if q.get("ahead"):
            seen = q
            break
        time.sleep(0.05)
    for t in ts:
        t.join()
    assert all(out[i][0] == 200 for i in out), out
    assert seen.get("ahead", 0) >= 1 and seen["running"]["what"] == "Brief me"
    assert max(out[i][1]["waitedSeconds"] for i in out) > 0.3
    assert get(base, "/api/agent/queue?ticket=bad%20ticket!")["running"] is None


def test_queue_order_and_timeout():
    q = AgentQueue(wait_s=0.2)
    order = []
    with q.turn("brief", "A", "t1"):
        assert q.where("t1")["ahead"] == 0 and q.where("t1")["running"]["mine"]
        with pytest.raises(Busy):
            with q.turn("ask", "B", "t2"):
                pass
        assert q.where()["waiting"] == 0
    q.wait_s = 5

    def run(name):
        with q.turn("brief", name, name):
            order.append(name)
            time.sleep(0.05)
    with q.turn("brief", "first", "first"):
        ts = []
        for n in ("a", "b", "c"):
            ts.append(threading.Thread(target=run, args=(n,)))
            ts[-1].start()
            time.sleep(0.05)
        assert q.where("c")["ahead"] == 3
    for t in ts:
        t.join()
    assert order == ["a", "b", "c"]


def prepare(base, ref):
    """pd1: the agent is asked in Prepare; a case that opens in Decide is returned to Prepare first, as the page does."""
    from tests.test_parts import to_prepare
    post(base, f"/api/case/{ref}/copy", {})
    to_prepare(base, ref)


def test_guesses_empty_model_answer_falls_back_labelled(site, monkeypatch):
    base, world = site
    tin = "NV-T-047" if "NV-T-047" in world.cases.taxpayers else flagged(world)
    fake(monkeypatch, lambda m, t: {"role": "assistant", "content": "{\"summary\": \"nothing\"}"})
    prepare(base, tin)
    code, d = post(base, f"/api/case/{tin}/guesses", {"ticket": "g-1"})
    run = d["run"]
    assert code == 200 and run["mode"] == "scripted" and run["fallback"]
    assert run["note"].startswith("The model gave no suggestions.") and "scripted" in run["note"]
    assert run["usage"]["calls"] == 1 and "waitedSeconds" in run


def test_guesses_model_down_falls_back_with_usage(site, monkeypatch):
    base, world = site
    fake(monkeypatch, lambda m, t: http_error(503), models=("m1", "m2"))
    prepare(base, flagged(world))
    code, d = post(base, f"/api/case/{flagged(world)}/guesses", {})
    assert code == 200 and d["run"]["fallback"] and d["run"]["note"].startswith("No model answered")
    assert d["run"]["usage"]["calls"] == 2 and d["run"]["usage"]["failed"] == 2


def test_explanations_record_usage_and_agent(site, monkeypatch):
    base, world = site
    fake(monkeypatch, lambda m, t: "not json")
    code, d = post(base, f"/api/case/{flagged(world)}/explanations", {"ticket": "e-1"})
    assert code == 200 and d["state"] == "done" and "agent" in d and "seconds" in d
    if d["usage"]["calls"]:     # options above the minimum: the model was asked, its answer unreadable
        assert d["by"] == "scripted" and "could not be read" in d["note"]


def test_busy_model_rests_and_next_run_starts_on_the_backup(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    monkeypatch.setenv("LLM_MODEL", "gemma")
    cfg = B.config()
    assert cfg["model"] == "gemma" and cfg["queue"] == [B.GOOGLE_FALLBACK]
    seen = []

    def chat(messages, c, tools=None):
        seen.append(c["model"])
        if c["model"] == "gemma":
            raise http_error(503)
        return {"role": "assistant", "content": "{}"}
    monkeypatch.setattr(B, "chat", chat)
    B.ask_model([], cfg, [])
    assert seen == ["gemma", B.GOOGLE_FALLBACK] and "gemma" in B.RESTING
    nxt = B.config()
    assert nxt["model"] == B.GOOGLE_FALLBACK and nxt["tried"][0]["model"] == "gemma"
    B.RESTING["gemma"] = 0      # rested: the first model is asked again
    assert B.config()["model"] == "gemma"


def test_measure_live_rows_and_summary_hold_no_text():
    from agent import measure_live as M
    u = {"calls": 2, "failed": 1, "tokensIn": 900, "tokensOut": 100, "modelSeconds": 3.2, "firstAnswerSeconds": 2.0,
         "models": ["m2"]}
    brief = {"mode": "offline", "findings": [{"text": "secret words", "refs": ["X"]}], "dropped": [{}],
             "note": "The model's brief did not hold up", "tried": [{"model": "m1", "error": "HTTP 503"}],
             "run": {"usage": u}, "waitedSeconds": 1.5}
    r = M.row("brief", "NV-T-1", 200, brief, 4.0)
    assert r["fallback"] and r["lines"] == 1 and r["removed"] == 1 and r["calls"] == 2 and r["waitedSeconds"] == 1.5
    assert "secret words" not in json.dumps(r)
    g = M.row("guesses", "NV-T-1", 200, {"run": {"usage": u, "mode": "scripted", "made": [], "refused": [],
                                                  "fallback": True, "note": "The model gave no suggestions."}}, 9.0)
    assert g["fallback"] and g["empty"] and g["calls"] == 2
    busy = M.row("ask", "NV-T-1", 503, {"error": "busy", "busy": True}, 0.3)
    s = M.summary([r, g, busy, {**r, "kind": "again", "kept": True, "calls": 0}])
    assert s["brief"]["fallback"] == 1 and s["ask"]["errors"] == 1 and s["again"]["reused"] == 1
    assert s["guesses"]["calls"] == 2 and s["brief"]["answeredBy"] == ["m2"]
