"""The case brief: POST /api/case/<ref>/brief on its own agent thread, model fallback, offline briefing, record cards.

No test here reaches a real model: `config` and `chat` are stubbed (the local .env may hold a live key)."""

import io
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
from agent import ask as K  # noqa: E402
from agent import brief as B  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("brief")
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


def post(base, path, body, headers=None):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def flagged(world):
    return next(h for h in world.cases.hits if h["check"] == "R4")["members"][0]


def http_error(code):
    return urllib.error.HTTPError("u", code, "busy", {}, io.BytesIO(b"{}"))


def live(monkeypatch, models, answer):
    """A fake model list: models[i] is True (answers) or an HTTP code (refuses)."""
    names = list(models)
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": names[0], "queue": names[1:],
                                              "tried": []})

    def fake_chat(messages, cfg, tools=None):
        how = models[cfg["model"]]
        if how is not True:
            raise http_error(how)
        return {"role": "assistant", "content": answer(messages)}
    monkeypatch.setattr(B, "chat", fake_chat)


def test_offline_brief_over_http(site):
    base, world = site
    world.forget_briefs()
    tin = flagged(world)
    code, b = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and b["mode"] == "offline" and b["model"] is None and not b["kept"]
    assert b["ref"] == tin and b["findings"] and not b["dropped"]
    refs = {r for f in b["findings"] for r in f["refs"]}
    assert refs and refs <= set(b["records"]), "every cited id opens on its record"
    pay = [c for c in b["records"].values() if c["kind"] == "Payment"]
    assert pay and all(c["link"]["type"] == "PAID" and c["link"]["from"] and c["link"]["to"] for c in pay)
    assert any(c["kind"] == "Register row" and c["link"]["type"] == "DIRECTS" for c in b["records"].values())
    code, again = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and again["kept"] and again["findings"] == b["findings"]


def test_question_without_key_says_so(site):
    base, world = site
    code, b = post(base, f"/api/case/{flagged(world)}/brief", {"question": "Who else does the director run?"})
    assert code == 200 and b["mode"] == "offline" and not b["answered"] and not b["findings"]
    assert "language model" in b["notAnswered"]["says"] and b["run"]["procedure"] == "ask"
    assert b["question"] == "Who else does the director run?"


def test_busy_model_hands_over_to_the_fallback(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    tin = flagged(world)
    real = next(h for h in world.cases.hits if tin in h["members"])["refs"][:2]
    live(monkeypatch, {"gemma": 503, "flash": True}, lambda m: json.dumps(
        {"summary": "s", "next_steps": ["ask"], "findings": [{"text": "cited", "refs": real},
                                                              {"text": "invented", "refs": ["PAY-99999"]}]}))
    code, b = post(base, f"/api/case/{tin}/brief", {})
    assert code == 200 and b["mode"] == "agent" and b["model"] == "flash"
    assert b["tried"] == [{"model": "gemma", "error": "HTTP 503"}]
    assert [f["text"] for f in b["findings"]] == ["cited"] and b["dropped"][0]["unknownRefs"] == ["PAY-99999"]
    assert set(real) <= set(b["records"]) and "PAY-99999" not in b["records"]


def test_every_model_down_gives_the_offline_brief(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    live(monkeypatch, {"gemma": 503, "flash": 429}, lambda m: "{}")
    code, b = post(base, f"/api/case/{flagged(world)}/brief", {})
    assert code == 200 and b["mode"] == "offline" and b["findings"]
    assert "gemma: HTTP 503" in b["note"] and "flash: HTTP 429" in b["note"]
    assert not list(world.cases_dir.glob("*.brief.json")), "a fallback briefing is not kept"


def test_answer_that_is_not_json_gives_the_offline_brief(site, monkeypatch):
    base, world = site
    world.forget_briefs()
    live(monkeypatch, {"m": True}, lambda m: "I think the firm is fine.")
    code, b = post(base, f"/api/case/{flagged(world)}/brief", {})
    assert code == 200 and b["mode"] == "offline" and "form asked" in b["note"]


def test_other_model_errors_are_not_retried(monkeypatch):
    calls = []

    def fake_chat(messages, cfg, tools=None):
        calls.append(cfg["model"])
        raise http_error(401)
    monkeypatch.setattr(B, "chat", fake_chat)
    with pytest.raises(urllib.error.HTTPError):
        B.ask_model([], {"model": "a", "queue": ["b"], "tried": []})
    assert calls == ["a"]


def test_config_fallbacks(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    monkeypatch.setenv("LLM_MODEL", "gemma-4-31b-it")
    assert B.config()["queue"] == [B.GOOGLE_FALLBACK]
    assert B.describe() == {"live": True, "model": "gemma-4-31b-it", "fallbacks": [B.GOOGLE_FALLBACK],
                            "tools": ["taxpayer", "run_checks", "money"],
                            "questions": [w for w, *_ in K.MENU.values()]}
    assert "cypher" not in B.describe()["tools"]
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "a, b,gemma-4-31b-it")
    assert B.config()["queue"] == ["a", "b"]
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.test/v1")
    monkeypatch.delenv("LLM_FALLBACK_MODELS")
    assert B.config()["queue"] == []
    monkeypatch.delenv("LLM_API_KEY")
    assert B.describe()["live"] is False


def test_health_says_how_the_agent_runs(site):
    base, _ = site
    with urllib.request.urlopen(base + "/api/health") as r:
        h = json.loads(r.read())
    assert h["agent"] == {"live": False, "model": None, "fallbacks": [], "tools": ["taxpayer", "run_checks", "money"],
                          "questions": [w for w, *_ in K.MENU.values()]}


def test_brief_guards(site):
    base, world = site
    tin = flagged(world)
    assert post(base, "/api/case/NV-X-1/brief", {})[0] == 400
    assert post(base, "/api/case/NV-T-99999/brief", {})[0] == 404
    assert post(base, f"/api/case/{tin}/brief", {"question": 5})[0] == 400
    assert post(base, f"/api/case/{tin}/brief", {"question": "x" * 501})[0] == 400
    assert post(base, f"/api/case/{tin}/brief", [])[0] == 400
    assert post(base, f"/api/case/{tin}/brief", {}, {"Origin": "https://elsewhere.test"})[0] == 403
    assert post(base, f"/api/case/{tin}/brief", b"not json")[0] == 400
    assert post(base, f"/api/case/{tin}/brief/x", {})[0] == 405
    world.forget_briefs()
    world.queue.wait_s = 0.3      # another run holds the agent longer than this request will wait (step 4zm)
    try:
        with world.queue.turn("brief", "NV-T-000"):
            code, b = post(base, f"/api/case/{tin}/brief", {})
    finally:
        world.queue.wait_s = 240
    assert code == 503 and b["busy"] and "try again" in b["error"]
