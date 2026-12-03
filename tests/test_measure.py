"""Step 4x: the agent measure picks the right firms, counts claims, drops and wrong questions, and keeps the key out.

The model is stubbed; no test reaches a real model. The committed results file is checked for shape and for secrets."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent import measure as M  # noqa: E402
from agent.graph import Graph  # noqa: E402

P78 = "PAY-00078"       # 59,643.37 Elm Minerals -> Zephyr Pharma
SECRET = "sk-test-secret-123"


@pytest.fixture(scope="module")
def g():
    return Graph(ROOT / "data" / "demo.rl")


@pytest.fixture(autouse=True)
def stub(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    monkeypatch.setattr(B, "config", lambda: {"key": SECRET, "base": "https://models.example.test/v1/openai/",
                                              "model": "m1", "queue": [], "tried": []})


def test_pick_cases_lookalikes_and_ordinary(g):
    firms = M.pick(g, 7, 4)
    groups = [f[1] for f in firms]
    assert groups.count("case") == 9 and groups.count("lookalike") == 9 and groups.count("ordinary") == 4
    assert ("NV-T-047", "case", "R4") in firms and ("NV-T-049", "lookalike", "R4") in firms
    flagged = {m for h in g.hits() for m in h["members"]}
    assert not flagged & {t for t, grp, _ in firms if grp == "ordinary"}
    assert M.pick(g, 7, 4) == firms                    # seeded: the same draw every time


def test_pick_refuses_another_seed(g):
    with pytest.raises(SystemExit):
        M.pick(g, 8, 4)


OWN = {"NV-T-047": (P78, "59,643"), "NV-T-049": ("PAY-00087", None), "NV-T-004": ("PAY-00004", None)}


def answer(question, wrong=False, tin="NV-T-047", g=None):
    # Brief me sends a draft with no line that holds up to the brief written from the checks (4zo), so every draft
    # here keeps one right line, citing a payment of the firm's own (an id its reads never returned is refused, 4zr);
    # `wrong` adds a line with the wrong amount.
    pid, amt = OWN[tin]
    if amt is None:
        amt = f"{round(g.cards([pid])[pid]['values']['amount']):,}"
    return {"summary": "s", "raises_question": question, "findings": [
        {"text": f"The firm's bank shows a payment of {amt} XTS.", "refs": [pid]},
        {"text": "A payment that is not there.", "refs": ["PAY-99999"]},
        {"text": "No record cited."}] + ([{"text": "Elm Minerals paid Zephyr Pharma 900,000 XTS.", "refs": [P78]}]
                                         if wrong else []),
        "may_say": [], "ask": []}


def test_counts_and_wrong_questions(g, monkeypatch):
    """Every brief: one right line, one unknown record, one with no record. Lookalike R4 wrongly raises a question,
    and one brief gives a wrong amount."""
    calls = {"n": 0}

    def chat(messages, cfg, tools=None):
        calls["n"] += 1
        if messages[0]["content"] == B.FIX_SYSTEM:      # Brief me's one fix (4zo): the model leaves the lines out
            return {"role": "assistant", "content": json.dumps({"lines": []})}
        tin = messages[1]["content"].split("taxpayer ")[1].split(".")[0]
        a = answer(question=tin in ("NV-T-047", "NV-T-049"), wrong=tin == "NV-T-047", tin=tin, g=g)
        return {"role": "assistant", "content": json.dumps(a)}

    monkeypatch.setattr(B, "chat", chat)
    monkeypatch.setattr(M.time, "sleep", lambda s: None)
    monkeypatch.setattr(M, "pick", lambda g, seed, n: [("NV-T-047", "case", "R4"), ("NV-T-049", "lookalike", "R4"),
                                                       ("NV-T-004", "ordinary", None)])
    res = M.measure(ROOT / "data" / "demo.rl", pause_s=0, log=lambda *a: None)
    s = res["summary"]
    assert calls["n"] == 6 and s["answered"] == 3      # each brief: one draft, one fix of its failed lines and s["models"] == ["m1"]
    assert s["claims"] == 10 and s["kept"] == 3
    assert s["dropped"] == {"unknownRecord": 3, "noRecord": 3, "wrongFact": 1}
    assert s["casesQuestioned"] == 1 and s["wronglyQuestioned"] == 1
    assert s["lookalike"]["raisedQuestion"] == 1 and s["ordinary"]["raisedQuestion"] == 0
    assert "says 900,000 XTS" in " ".join(res["firms"][0]["droppedReasons"])
    assert res["endpoint"] == "models.example.test"
    assert SECRET not in json.dumps(res)


def test_offline_fallback_is_retried_then_not_counted(g, monkeypatch):
    def down(messages, cfg, tools=None):
        raise B.ModelDown("m1: HTTP 503")

    monkeypatch.setattr(B, "chat", down)
    monkeypatch.setattr(M, "pick", lambda g, seed, n: [("NV-T-047", "case", "R4")])
    monkeypatch.setattr(M.time, "sleep", lambda s: None)
    res = M.measure(ROOT / "data" / "demo.rl", retries=2, log=lambda *a: None)
    r = res["firms"][0]
    assert not r["answered"] and r["tries"] == 3
    assert res["summary"]["answered"] == 0 and res["summary"]["notAnswered"] == 1


def test_missing_raises_question_falls_back_to_ask():
    assert M.raises({"raisesQuestion": None, "ask": [{"question": "q"}]}) is True
    assert M.raises({"raisesQuestion": None, "ask": []}) is False
    assert M.raises({"raisesQuestion": False, "ask": [{"question": "q"}]}) is False


def test_offline_brief_says_whether_it_raises_a_question(g, monkeypatch):
    monkeypatch.setattr(B, "config", lambda: None)
    assert B.brief(g, "NV-T-047")["raisesQuestion"] is True
    assert B.brief(g, "NV-T-004")["raisesQuestion"] is False


def test_committed_results_have_no_secret_and_add_up():
    p = ROOT / "results" / "agent-measure.json"
    if not p.exists():
        pytest.skip("no measured run committed yet")
    text = p.read_text()
    env = ROOT / ".env"
    if env.exists():
        for ln in env.read_text().splitlines():
            if ln.startswith("LLM_API_KEY=") and len(ln) > 20:
                assert ln.split("=", 1)[1].strip().strip('"') not in text
    res = json.loads(text)
    s = res["summary"]
    ans = [r for r in res["firms"] if r["answered"]]
    assert s["firms"] == len(res["firms"]) and s["answered"] == len(ans)
    assert s["claims"] == sum(r["claims"] for r in ans)
    assert s["claims"] == s["kept"] + sum(s["dropped"].values())
