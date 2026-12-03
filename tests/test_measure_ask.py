"""Step 4zp part 7: the Ask measure. Questions and answers come from the world script, never planted.json; the
scorer counts right, wrong and not answered, a model error is not an answer, and a mocked run keeps to the call cap."""

import inspect
import json
import re
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent import measure_ask as M  # noqa: E402
from agent.graph import Graph  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(scope="module")
def W():
    return M.World(7)


@pytest.fixture(scope="module")
def qs(W):
    return M.questions(W)


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    d = tmp_path_factory.mktemp("am")
    write(build(7), d / "w.rl").close()
    return Graph(d / "w.rl")


def test_thirty_questions_twenty_answerable(qs):
    assert len(qs) == 30
    assert sum(q["answerable"] for q in qs) == 20
    assert len({q["id"] for q in qs}) == 30
    assert all(q["case"] and q["question"].endswith("?") for q in qs)


def test_key_from_the_world_script_not_planted_json():
    src = inspect.getsource(M).replace(M.__doc__, "")
    assert "planted.json" not in src
    assert "hits()" not in src                 # the key never comes from the store's own checks


def test_key_agrees_with_the_fixed_questions(g, W, qs):
    """The answer key (from the world script) and Ask's fixed questions (on the store) say the same."""
    for q in qs:
        e = q["expect"]
        if not q["answerable"]:
            continue
        if e["kind"] == "totals":
            a, b = e["totals"][0]["from"], e["totals"][0]["to"]
            assert g.payments_between(a, b)["totals"] == {f"{t['from']} to {t['to']}": t["xts"] for t in e["totals"]}
        elif e["kind"] == "people":
            assert [p["person"] for p in g.common_people(*q["case"][:2])["both"]] == e["people"]
        elif e["kind"] == "declarations":
            sup = q["question"].split(" from ")[1].rstrip("?")
            assert sorted(d["declaration"] for d in g.declarations_from(q["case"][0], sup)["declarations"]) == e[
                "declarations"]
        elif e["kind"] == "others":
            tin = next(t for t in q["case"] if W.name(t) in q["question"])
            assert sorted({r["other"] for r in g.same_place(tin)["shared"]}) == e["others"]
        elif e["kind"] == "median":
            hs = q["question"].split("HS ")[1].split(",")[0]
            r = g.peer_price(hs)
            assert not r["refused"] and abs(r["median"] - e["median"]) <= 0.01
    for q in qs[-2:]:                          # the two peer prices the office refuses
        hs = q["question"].split("HS ")[1].split(",")[0]
        assert g.peer_price(hs)["refused"]


def ans(lines=(), summary="", answered=True, why=""):
    out = {"answered": answered, "findings": [dict(x) for x in lines], "summary": summary, "summaryRefs": []}
    if not answered:
        out["notAnswered"] = {"why": why}
    return out


def test_score(qs):
    q1 = qs[0]                                 # totals both ways
    t = q1["expect"]["totals"]
    right = ans([{"text": f"{t[0]['from']} paid {t[0]['to']} {t[0]['xts']:,.0f} XTS", "refs": ["PAY-1"],
                  "facts": [{"kind": "amount", "xts": round(t[0]["xts"])}]},
                 {"text": "and back", "refs": ["PAY-2"], "facts": [{"kind": "amount", "xts": t[1]["xts"]}]}])
    assert M.score(q1, right)[0] == "right"
    assert M.score(q1, ans([{"text": "paid 12 XTS", "refs": ["PAY-1"], "facts": []}]))[0] == "wrong"
    assert M.score(q1, ans(answered=False, why="the fixed questions found nothing"))[0] == "notAnswered"
    assert M.score(q1, ans(answered=False, why="no model answered: m: HTTP 429"))[0] == "error"
    loan = next(q for q in qs if "loan" in q["question"])
    assert M.score(loan, ans(answered=False, why="no fixed question on the menu fits this question"))[0] == "right"
    assert M.score(loan, ans([{"text": "a loan", "refs": ["PAY-1"]}]))[0] == "wrong"
    who = next(q for q in qs if q["expect"] and q["expect"]["kind"] == "people")
    pid, name = who["expect"]["people"][0], who["expect"]["names"][0]
    assert M.score(who, ans([{"text": f"{name} directs both", "refs": [], "facts": []}]))[0] == "right"
    assert M.score(who, ans([{"text": "x", "refs": [pid], "facts": []}]))[0] == "right"
    assert M.score(who, ans([{"text": "someone else", "refs": ["NV-P-999"], "facts": []}]))[0] == "wrong"
    med = next(q for q in qs if q["expect"] and q["expect"]["kind"] == "median")
    assert M.score(med, ans(summary=f"The median is {med['expect']['median']:,.2f} XTS per unit"))[0] == "right"
    assert M.score(med, ans(summary="The median is 9.00 XTS"))[0] == "wrong"


def test_summary_counts_wrong_apart(qs):
    rows = [{"answerable": True, "tool": "payments_between", "result": "right"},
            {"answerable": True, "tool": "payments_between", "result": "wrong"},
            {"answerable": True, "tool": "peer_price", "result": "notAnswered"},
            {"answerable": False, "tool": None, "result": "right"},
            {"answerable": False, "tool": None, "result": "wrong"},
            {"answerable": True, "tool": "peer_price", "result": "error"}]
    s = M.summarise(rows)
    assert s["answerable"] == {"scored": 3, "right": 1, "wrong": 1, "notAnswered": 1}
    assert s["notAnswerable"] == {"scored": 2, "right": 1, "wrong": 1, "notAnswered": 0}
    assert s["wrong"] == 2 and s["error"] == 1 and s["byTool"]["peer_price"]["notAnswered"] == 1


def test_mocked_run_scores_and_keeps_to_the_cap(g, W, qs, monkeypatch):
    """A scripted model: picks payments_between and words the true totals for Q01, says no tool fits for the rest."""
    q1 = qs[0]
    a, b = q1["case"][:2]
    pays = g.payments_between(a, b)
    lines = [{"text": f"{W.name(k.split(' to ')[0])} ({k.split(' to ')[0]}) paid "
                      f"{W.name(k.split(' to ')[1])} ({k.split(' to ')[1]}) {v:,.0f} XTS",
              "refs": [p["payment"] for p in pays["payments"] if f"{p['payer']} to {p['payee']}" == k],
              "facts": [{"kind": "amount", "xts": round(v)}]} for k, v in pays["totals"].items()]

    def chat(messages, cfg, tools=None):
        user = messages[-1]["content"]
        if "The results:" in user:
            out = {"summary": {"text": "", "refs": [], "facts": []}, "lines": lines, "missing": ""}
        elif q1["question"] in user:
            out = {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]}
        else:
            out = {"calls": [], "missing": "a loan contract"}
        return {"role": "assistant", "content": json.dumps(out)}

    monkeypatch.setattr(B, "chat", chat)
    cfg = lambda: {"key": "k", "base": "https://example.test/v1", "model": "m", "queue": [], "tried": []}  # noqa
    monkeypatch.setattr(M, "Graph", lambda s: g)
    res = M.measure("w.rl", max_calls=6, pause_s=0, wait_s=0, only={"Q01", "Q02", "Q21", "Q22", "Q23"},
                    log=lambda *a: None, cfg_fn=cfg)
    assert res["modelCalls"] <= 6
    by = {r["id"]: r for r in res["questions"]}
    assert by["Q01"]["result"] == "right" and by["Q01"]["modelCalls"] == 2
    assert by["Q02"]["result"] == "notAnswered"
    assert by["Q21"]["result"] == "right"            # the loan: the records do not answer it, and Ask says so
    assert "\"key\"" not in json.dumps(res)          # no key, no prompt kept
    assert "example.test" in res["endpoint"] and "/v1" not in res["endpoint"]


def test_floor_is_not_given_as_what_the_records_show(g):
    """A line whose cited records carry no amount says so, not "the checks' money floor is 100,000 XTS" (found by the
    measure, Q12: the model cited the firm and the supplier, not the customs entry)."""
    from agent.facts import check_lines
    why, _ = check_lines(g, [{"text": "it declared 88,512 XTS", "refs": ["NV-T-045", "FP-eastlinecomponents"],
                              "facts": [{"kind": "amount", "xts": 88512}]}], 100000.0)
    assert why[0] == "says 88,512 XTS; the cited records carry no amount"


def test_value_per_unit_of_the_cited_entries(g, W):
    from agent.facts import check_lines
    d = W.declarations("NV-T-043", "FP-bluewatersupplyco")
    unit = sum(W.node[i]["customsValue"] for i in d) / sum(W.node[i]["units"] for i in d)
    why, _ = check_lines(g, [{"text": f"{unit:.2f} XTS per unit", "refs": ["NV-T-043", *d],
                              "facts": [{"kind": "amount", "xts": round(unit, 2)}]}])
    assert why == [None]
    why, _ = check_lines(g, [{"text": f"{unit * 2:.2f} XTS per unit", "refs": ["NV-T-043", *d], "facts": []}])
    assert why[0]


def test_peer_price_answer_cites_the_kept_setting(W, qs, monkeypatch, tmp_path):
    """Through the app's case copy: the peer price is kept as a setting with an id; a line stating the median cites it
    and is kept; the same median without the setting cited is removed."""
    import server
    store = tmp_path / "w.rl"
    write(build(7), store).close()
    app = server.World(str(store), office_uri="off", cases_dir=tmp_path / "cases")
    q = next(q for q in qs if q["expect"] and q["expect"]["kind"] == "median")
    hs, tin, med = q["question"].split("HS ")[1].split(",")[0], q["case"][0], q["expect"]["median"]
    seen = {}

    def chat(messages, cfg, tools=None):
        user = messages[-1]["content"]
        if "The results:" in user:
            sid = re.search(r'"id":"(setting:peer-price:[^"]+)"', user)
            seen["sid"] = sid and sid.group(1)
            line = {"text": f"Other importers declare a median of {med:,.2f} XTS per unit for HS {hs}.",
                    "refs": [seen["sid"]] if seen.get("cite", True) else [tin],
                    "facts": [{"kind": "amount", "xts": med}]}
            out = {"summary": {"text": "", "refs": [], "facts": []}, "lines": [line], "missing": ""}
        else:
            out = {"calls": [{"tool": "peer_price", "args": {"hs": hs, "tin": tin}}]}
        return {"role": "assistant", "content": json.dumps(out)}

    monkeypatch.setattr(B, "chat", chat)
    cfg = lambda: {"key": "k", "base": "https://example.test/v1", "model": "m", "queue": [], "tried": []}  # noqa
    ans, _ = M.one(Graph(store), W, q, cfg(), app)
    assert seen["sid"] == f"setting:peer-price:{hs}"
    assert M.score(q, ans)[0] == "right", ans.get("dropped")
    seen["cite"] = False
    ans, _ = M.one(Graph(store), W, q, cfg(), app)
    assert M.score(q, ans)[0] == "notAnswered"
