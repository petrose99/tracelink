"""The agent loop with a scripted model: tools run read-only, and findings citing unknown ids are dropped."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent.graph import Graph  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    out = tmp_path_factory.mktemp("a") / "w.rl"
    write(build(7), out).close()
    return Graph(out)


def tc(i, name, args):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_scripted_agent(g, monkeypatch):
    tin = next(h for h in g.hits() if h["check"] == "R4")["members"][0]
    seen = []

    def fake_chat(messages, cfg, tools=None):
        n = sum(m["role"] == "assistant" for m in messages)
        if n == 0:
            return {"role": "assistant", "content": None,
                    "tool_calls": [tc(1, "taxpayer", {"tin": tin}), tc(2, "run_checks", {"tin": tin})]}
        if n == 1:
            seen.extend(json.loads(m["content"]) for m in messages if m["role"] == "tool")
            return {"role": "assistant", "content": None,
                    "tool_calls": [tc(3, "cypher", {"query": "CREATE (:Hack) RETURN 1"})]}
        hit = seen[1][0]
        return {"role": "assistant", "content": json.dumps({
            "summary": "s", "next_steps": [],
            "findings": [{"text": "real", "refs": hit["refs"][:3]},
                         {"text": "made up", "refs": ["PAY-99999"]}]})}

    monkeypatch.setattr(B, "chat", fake_chat)
    out = B.llm_run(g, "brief", {"model": "fake"})
    assert [f["text"] for f in out["findings"]] == ["real"]
    assert out["dropped"][0]["unknownRefs"] == ["PAY-99999"]
    assert [s["tool"] for s in out["steps"]] == ["taxpayer", "run_checks", "cypher"]
    assert g.cypher("MATCH (h:Hack) RETURN count(h) AS n")["rows"][0]["n"] == 0


def test_offline_brief_cites_real_records(g, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)   # a key in the local .env must not make this go live
    for h in g.hits():
        b = B.brief(g, h["members"][0])
        assert b["mode"] == "offline" and b["findings"] and not b["dropped"]
