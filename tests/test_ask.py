"""Step 4zp: "Ask the agent" made narrow and safe. The model only picks fixed read-only questions (no Cypher), code
runs them bounded, every line and the summary are checked against their records, verdict words and unknown fact
kinds are removed, a question the records do not answer says so, an Ask answer never reaches the information
request, and each run is kept in the case copy, never the office store. Model mocked."""

import inspect
import json
import pathlib
import re
import sys
import threading
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import ask as K  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import graph as AG  # noqa: E402
from agent import runtime as R  # noqa: E402
from agent.graph import Graph  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    d = tmp_path_factory.mktemp("ask")
    write(build(7), d / "w.rl").close()
    return d / "w.rl"


@pytest.fixture(scope="module")
def g(store):
    return Graph(store)


@pytest.fixture(scope="module")
def pair(g):
    h = next(h for h in g.hits() if h["check"] == "R4")
    return h["members"][0], h["members"][1], h


def model(monkeypatch, *answers):
    """A scripted model: each call returns the next answer (a dict becomes JSON). Records what it was offered."""
    seen = []
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    it = iter(answers)

    def chat(messages, cfg, tools=None):
        seen.append({"messages": messages, "tools": tools})
        a = next(it)
        return {"role": "assistant", "content": a if isinstance(a, str) else json.dumps(a)}
    monkeypatch.setattr(B, "chat", chat)
    return seen


def reads(g, a, b):
    return B.Reads(lambda fn: fn(g), "Relate file", keys={a, b})


def pays(g, a, b):
    return g.payments_between(a, b)


def test_cypher_is_not_offered_to_ask(g, pair, monkeypatch):
    a, b, _ = pair
    seen = model(monkeypatch, {"calls": [{"tool": "cypher", "args": {"query": "MATCH (n) RETURN n"}}]})
    out = B.brief(g, a, "show me everything", reads=reads(g, a, b))
    assert "cypher" not in K.MENU and "cypher" not in K.menu_text()
    assert all(s["tools"] == [] for s in seen)          # no tool specs at all: the model only answers JSON
    assert not out["answered"] and "not on the menu" in out["notAnswered"]["why"]
    assert out["run"]["procedure"] == "ask"


def test_fixed_questions_are_read_only_and_bounded(g, pair):
    a, b, _ = pair
    for name in K.MENU:
        src = inspect.getsource(getattr(Graph, name))
        assert not re.search(r"\b(CREATE|MERGE|SET|DELETE|REMOVE|DETACH)\b", src), name
    assert g.db is not None
    n0 = g.rows("MATCH (n) RETURN count(n) AS n")[0]["n"]
    p = g.payments_between(a, b)
    assert p["payments"] and len(p["payments"]) <= AG.ASK_ROWS and p["n"] >= len(p["payments"])
    assert g.common_people(a, b)["both"]
    path = g.path_between(a, b)
    assert path["found"] and len(path["links"]) <= AG.PATH_MAX
    assert all(link["type"] not in ("SHARES_DIRECTOR", "SHARES_ADDRESS", "SHARES_ACCOUNT", "SHARES_AGENT")
               for link in path["links"])
    with pytest.raises(Exception):      # the connection itself refuses writes
        g.db.execute("CREATE (:Hack)")
    assert g.rows("MATCH (n) RETURN count(n) AS n")[0]["n"] == n0


def test_peer_price_refuses_under_five_importers(g):
    per = {r["hs"]: r["n"] for r in g.rows("MATCH (d:Declaration)-[:IMPORTED_BY]->(t) "
                                            "RETURN d.hsCode AS hs, count(DISTINCT t) AS n")}
    few = next(h for h, n in per.items() if n < AG.PEER_MIN)
    many = next(h for h, n in per.items() if n >= AG.PEER_MIN)
    r = g.peer_price(few)
    assert r["refused"] and "median" not in r and f"at least {AG.PEER_MIN}" in r["why"]
    r = g.peer_price(many)
    assert not r["refused"] and r["importers"] >= AG.PEER_MIN and r["median"] > 0


def test_near_names_never_merges(tmp_path):
    import relate
    from world.generate import DERIVE, name_keys
    db = relate.connect(str(tmp_path / "n.rl"))
    people = {"P1": "Esther Becker", "P2": "Essther Becker", "P3": "Esther Becker", "P4": "Karim Khan"}
    db.execute("UNWIND $r AS r CREATE (:Person {id: r.id, label: r.l, nameKeys: r.k})",
               {"r": [{"id": k, "l": v, "k": name_keys(v)} for k, v in people.items()]})
    db.execute("CREATE (:Taxpayer {id: 'T1', label: 'One'}), (:Taxpayer {id: 'T2', label: 'Two'}), "
               "(:GraphMeta {windowFrom: '2025-01-01', windowTo: '2025-12-31', floor: 1.0})")
    db.execute("MATCH (p:Person {id: 'P1'}), (t:Taxpayer {id: 'T1'}) CREATE (p)-[:DIRECTS {sourcePk: 'r1'}]->(t)")
    db.execute("MATCH (p:Person {id: 'P2'}), (t:Taxpayer {id: 'T2'}) CREATE (p)-[:DIRECTS {sourcePk: 'r2'}]->(t)")
    db.execute(DERIVE["SAME_NAME"])
    n0 = list(db.execute("MATCH (p:Person) RETURN count(p) AS n"))[0]["n"]
    out = Graph.on(db).near_names("esther becker")
    got = {p["person"]: [f["firm"] for f in p["firms"]] for p in out["people"]}
    assert got == {"P1": ["T1"], "P2": ["T2"], "P3": []}      # three entries, kept apart; P4 is not near
    assert "never merges" in out["rule"]
    assert list(db.execute("MATCH (p:Person) RETURN count(p) AS n"))[0]["n"] == n0
    db.close()


def test_picks_outside_the_case_are_refused(pair):
    a, b, _ = pair
    keys = {a, b}
    assert K.check_call({"tool": "payments_between", "args": {"a": a, "b": b}}, keys) is None
    assert "not one of this case's firms" in K.check_call({"tool": "payments_between",
                                                           "args": {"a": "NV-T-001", "b": b}}, keys)
    assert "not an id" in K.check_call({"tool": "same_place", "args": {"tin": "x' OR 1=1"}}, keys)
    assert "not an HS code" in K.check_call({"tool": "peer_price", "args": {"hs": "62", "tin": a}}, keys)
    assert "takes no" in K.check_call({"tool": "same_place", "args": {"tin": a, "query": "x"}}, keys)


def test_answerable_question_is_checked_and_labelled(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"summary": {"text": f"{p['payer']} paid {p['payee']} {round(p['amount'])} XTS on {p['date']}.",
                       "refs": [p["payment"]], "facts": [{"kind": "amount", "xts": p["amount"]}]},
           "lines": [{"text": f"Payment {p['payment']}: {round(p['amount'])} XTS on {p['date']}.",
                      "refs": [p["payment"]], "facts": [{"kind": "paid", "from": p["payer"], "to": p["payee"]}]}],
           "missing": ""})
    out = B.brief(g, a, "Do they pay each other?", reads=reads(g, a, b))
    assert out["answered"] and len(out["findings"]) == 1 and out["summary"]
    assert out["label"] == K.LABEL and out["model"] == "m" and out["answeredAt"]
    assert out["ask"] == [] and out["may_say"] == [] and out["next_steps"] == []   # nothing for the letter
    assert out["steps"][0]["said"].startswith("Payments between two parties")
    assert [s["step"] for s in out["run"]["steps"]] == ["pick", "after_pick", "read", "after_read", "answer", "guard",
                                                         "after_guard", "deliver"]
    assert p["payment"] in out["run"]["steps"][2]["read"]


def test_no_fitting_question_is_not_answered(g, pair, monkeypatch):
    a, b, _ = pair
    model(monkeypatch, {"calls": [], "missing": "the loan contract between the two firms"})
    out = B.brief(g, a, "Was the money a loan?", reads=reads(g, a, b))
    na = out["notAnswered"]
    assert not out["answered"] and not out["findings"] and not out["summary"]
    assert na["says"] == K.NOT_ANSWERED and "loan contract" in na["missing"] and na["suggest"]
    assert out["run"]["outcome"] == "not_answered"


def test_all_lines_dropped_is_not_answered(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"summary": "They traded a lot.",
           "lines": [{"text": "They paid 999,999,999 XTS.", "refs": [p["payment"]],
                      "facts": [{"kind": "amount", "xts": 999999999}]},
                     {"text": "A made-up payment.", "refs": ["PAY-99999"], "facts": []}]})
    out = B.brief(g, a, "How much did they pay?", reads=reads(g, a, b))
    assert not out["answered"] and not out["findings"]
    assert out["notAnswered"]["why"] == "no line held up against its records"
    assert len(out["dropped"]) == 3       # both lines and the summary, which cites nothing
    assert any(d.get("isSummary") and "cites no record" in d["reason"] for d in out["dropped"])


def test_summary_with_a_wrong_amount_is_dropped(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"summary": {"text": "They paid 123,456,789 XTS.", "refs": [p["payment"]], "facts": []},
           "lines": [{"text": "There is a payment between them.", "refs": [p["payment"]], "facts": []}]})
    out = B.brief(g, a, "How much?", reads=reads(g, a, b))
    assert out["answered"] and out["summary"] == "" and len(out["findings"]) == 1
    assert any(d.get("isSummary") and d.get("wrongFact") for d in out["dropped"])


def test_unknown_fact_kind_fails(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"lines": [{"text": "A loan.", "refs": [p["payment"]], "facts": [{"kind": "loan", "rate": 5}]}]})
    out = B.brief(g, a, "Is it a loan?", reads=reads(g, a, b))
    assert not out["answered"]
    assert "kind the check does not know (loan)" in out["dropped"][0]["reason"]


def test_verdict_words_are_dropped(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"lines": [{"text": "The firms concealed this payment.", "refs": [p["payment"]], "facts": []},
                     {"text": "There is a payment between them.", "refs": [p["payment"]], "facts": []}]})
    out = B.brief(g, a, "Did they hide it?", reads=reads(g, a, b))
    assert [f["text"] for f in out["findings"]] == ["There is a payment between them."]
    d = next(d for d in out["dropped"] if d.get("verdictWord"))
    assert "concealed" in d["reason"]
    assert not K.VERDICT.search("two firms with hidden links")      # the app's own words are not a verdict


def test_a_party_called_by_another_name_is_dropped(g, pair, monkeypatch):
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    name = {x["id"]: x["label"] for x in g.rows("MATCH (t:Taxpayer) WHERE t.id IN $ids RETURN t.id AS id, "
                                                  "t.label AS label", {"ids": [p["payer"], p["payee"]]})}
    assert p["payerName"] == name[p["payer"]]          # the fixed question gives names, so the model need not guess
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}}]},
          {"lines": [{"text": f"Apex Goods ({p['payer']}) paid {name[p['payee']]} ({p['payee']}).", "refs": [p["payment"]],
                      "facts": []},
                     {"text": f"{name[p['payer']]} ({p['payer']}) paid {name[p['payee']]} ({p['payee']}).",
                      "refs": [p["payment"]], "facts": []}]})
    out = B.brief(g, a, "Who paid whom?", reads=reads(g, a, b))
    assert len(out["findings"]) == 1 and not out["findings"][0]["text"].startswith("Apex")
    assert f'calls {p["payer"]} "Apex Goods"' in out["dropped"][0]["reason"]


def test_unread_id_is_refused(g, pair, monkeypatch):
    a, b, _ = pair
    other = g.rows("MATCH (p:Payment) RETURN p.id AS id ORDER BY id DESC LIMIT 1")[0]["id"]
    model(monkeypatch, {"calls": [{"tool": "common_people", "args": {"a": a, "b": b}}]},
          {"lines": [{"text": "A payment.", "refs": [other], "facts": []}]})
    out = B.brief(g, a, "Who runs both?", reads=reads(g, a, b))
    assert not out["answered"] and out["dropped"][0].get("refused")


def test_model_down_is_not_answered(g, pair, monkeypatch):
    a, b, _ = pair
    model(monkeypatch, "not json at all")
    out = B.brief(g, a, "Anything?", reads=reads(g, a, b))
    assert not out["answered"] and "form asked" in out["notAnswered"]["why"]


def test_procedure_file_is_valid():
    p = R.load("ask")
    assert [s["name"] for s in p["steps"] if s["kind"] == "end"] == ["deliver", "not_answered"]
    assert {s["name"] for s in p["steps"] if s["kind"] == "model"} == {"pick", "answer"}


# ---------- on the server: office reads, the case copy, the trace ----------

@pytest.fixture(scope="module")
def site(tmp_path_factory, store):
    d = tmp_path_factory.mktemp("asksite")
    srv, world = server.serve(store, 0, quiet=True, office_uri="off", cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()


def post(base, path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_ask_on_the_server_keeps_its_trace_in_the_case_copy(site, pair, g, monkeypatch):
    base, world = site
    a, b, _ = pair
    p = pays(g, a, b)["payments"][0]
    hs = next(r["hs"] for r in g.rows("MATCH (d:Declaration)-[:IMPORTED_BY]->(t) WITH d.hsCode AS hs, "
                                       "count(DISTINCT t) AS n WHERE n >= 5 RETURN hs LIMIT 1"))
    model(monkeypatch, {"calls": [{"tool": "payments_between", "args": {"a": a, "b": b}},
                                  {"tool": "peer_price", "args": {"hs": hs, "tin": ""}},
                                  {"tool": "path_between", "args": {"a": a, "b": b}}]},
          {"lines": [{"text": "There is a payment between them.", "refs": [p["payment"]], "facts": []}]})
    out = post(base, f"/api/case/{a}/brief", {"question": "Do they pay each other?"})
    assert out["answered"] and out["trace"]["kept"] and out["records"][p["payment"]]
    assert out["run"]["office"]["engine"]
    runs = world.copies.run(a, lambda db: [dict(r) for r in db.execute(
        "MATCH (r:AgentRun)-[:OF_PROCEDURE]->(p:Procedure {name: 'ask'}) RETURN r.question AS q, r.id AS id")])
    assert [r["q"] for r in runs] == ["Do they pay each other?"]
    read = world.copies.run(a, lambda db: [r["id"] for r in db.execute(
        "MATCH (x:StepRun {step: 'read'})-[:READ]->(n) RETURN n.id AS id")])
    assert p["payment"] in read
    kept = world.copies.setting(a, f"peer-price:{hs}")
    assert kept and kept["importers"] >= 5
    # the office store holds no trace and no setting
    assert g.rows("MATCH (n) WHERE n:AgentRun OR n:Setting RETURN count(n) AS n")[0]["n"] == 0
    # the second ask reads the kept peer price; it is not worked out again
    world.copies.run(a, lambda db: db.execute("MATCH (s:Setting) SET s.value = $v",
                                              {"v": json.dumps({**kept, "median": 1.5})}))
    seen = model(monkeypatch, {"calls": [{"tool": "peer_price", "args": {"hs": hs, "tin": ""}}]}, {"lines": []})
    out2 = post(base, f"/api/case/{a}/brief", {"question": "Price?"})
    assert not out2["answered"] and '"median":1.5' in seen[1]["messages"][1]["content"]
    # refresh ("Get changes") keeps both runs and the setting
    world.copies.refresh(a)
    assert world.copies.setting(a, f"peer-price:{hs}")["median"] == 1.5
    n = world.copies.run(a, lambda db: list(db.execute(
        "MATCH (r:AgentRun)-[:OF_PROCEDURE]->(:Procedure {name: 'ask'}) RETURN count(r) AS n"))[0]["n"])
    assert n == 2
