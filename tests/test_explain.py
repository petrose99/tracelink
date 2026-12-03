"""Several explanations at once (step 4zi): each tested on its own throwaway copy of the case copy; the copies are
isolated and gone afterwards; the result is the same every run; nothing is scored or ranked; every line shown passes
the facts checker; the agent only names the explanations, the server tests them."""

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
from agent import explain as AE  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import dump as D  # noqa: E402
from tracelink import explain as X  # noqa: E402
from world.generate import build, write  # noqa: E402
from tests.test_casecopy import call  # noqa: E402

DEMO = ["NV-T-037", "NV-T-041", "NV-T-043", "NV-T-047", "NV-T-051", "NV-T-055", "NV-T-061", "NV-T-063", "NV-T-067"]


@pytest.fixture(scope="module")
def office(tmp_path_factory):
    d = tmp_path_factory.mktemp("explain")
    write(build(7), d / "w.rl").close()
    db = relate.connect(str(d / "w.rl"), read_only=True)
    hits = checks.run(db)
    scripts = {ref: C.extract(db, ref, hits, "demo file")[0] for ref in DEMO}
    yield db, hits, scripts, d
    db.close()


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("ms", "totalMs")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def test_each_demo_case_gets_lawful_and_unlawful_explanations_and_no_score(office):
    _, _, scripts, _ = office
    for ref in DEMO:
        out = X.explain(scripts[ref], ref)
        es = out["explanations"]
        assert out["subject"] and 3 <= len(es) <= 5 and out["copies"] == len(es), ref
        assert {e["lawful"] for e in es} == {True, False}, ref
        text = json.dumps(out).lower()
        for word in ("score", "rank", "winner", "likel", "probab", "percent"):
            assert word not in text, (ref, word)
        assert X.live() == 0


def test_every_cited_record_is_in_the_case_copy_and_every_line_passes_the_facts_check(office):
    _, _, scripts, _ = office
    for ref in DEMO:
        db = relate.connect(":memory:")
        C.load(db, scripts[ref])
        out = X.explain(scripts[ref], ref)
        refs = {r for e in out["explanations"] for ln in e["supports"] + e["contradicts"] for r in ln["refs"]}
        assert refs, ref
        nodes = {r["id"] for r in db.execute("UNWIND $i AS i MATCH (n {id: i}) RETURN n.id AS id", {"i": list(refs)})}
        rows = {r["id"] for r in db.execute("UNWIND $i AS i MATCH ()-[x]->() WHERE x.sourcePk = i "
                                            "RETURN DISTINCT x.sourcePk AS id", {"i": list(refs)})}
        db.close()
        assert refs <= nodes | rows, (ref, refs - nodes - rows)
        assert all(not e["dropped"] for e in out["explanations"]), ref


def test_a_wrong_amount_in_a_line_is_dropped_by_the_facts_checker(office, monkeypatch):
    _, _, scripts, _ = office
    monkeypatch.setitem(X.CAT["evidence"]["pay_xo"], "say", "{n} {payments} from {x} to {o}, 900,000 XTS in all")
    out = X.explain(scripts["NV-T-047"], "NV-T-047")
    gone = [d for e in out["explanations"] for d in e["dropped"]]
    assert gone and all("900,000" in d["text"] for d in gone)
    assert not any("900,000" in ln["text"] for e in out["explanations"] for ln in e["supports"] + e["contradicts"])


def test_each_copy_holds_only_its_own_guess_and_the_case_copy_is_untouched(office):
    db, hits, _, d = office
    cc = C.CaseCopy("NV-T-055", d / "iso")
    cc.make(db, "demo file", hits)
    conn = cc.open()
    count = lambda: [list(conn.execute(q))[0]["n"] for q in ("MATCH (n) RETURN count(n) AS n",  # noqa: E731
                                                            "MATCH ()-[r]->() RETURN count(r) AS n")]
    before = count()
    out = X.explain(D.dump(conn), "NV-T-055")
    assert count() == before
    assert not list(conn.execute("MATCH ()-[r]->() WHERE r.sourcePk STARTS WITH 'guess:' RETURN r"))
    with_guess = [e for e in out["explanations"] if e["guess"]]
    assert with_guess
    for e in out["explanations"]:
        assert e["inCopy"] == ([f"guess:E-{e['key']}"] if e["guess"] and e["guess"]["kind"] == "link" else []), e
    assert X.live() == 0
    cc.close() if hasattr(cc, "close") else conn.close()


def test_the_copies_are_gone_even_when_one_fails(office, monkeypatch):
    _, _, scripts, _ = office

    def boom(*a):
        raise RuntimeError("boom")
    monkeypatch.setattr(X.G, "apply", boom)
    with pytest.raises(RuntimeError):
        X.explain(scripts["NV-T-047"], "NV-T-047")
    assert X.live() == 0


def test_the_same_case_gives_the_same_result_every_run(office):
    _, _, scripts, _ = office
    a, b = X.explain(scripts["NV-T-067"], "NV-T-067"), X.explain(scripts["NV-T-067"], "NV-T-067", workers=1)
    assert strip({**a, "parallel": 0}) == strip({**b, "parallel": 0})


def test_a_guess_explanation_shows_what_the_checks_find_on_its_copy(office):
    _, _, scripts, _ = office
    out = X.explain(scripts["NV-T-067"], "NV-T-067")
    owner = next(e for e in out["explanations"] if e["key"] == "foreign_owner")
    assert owner["guess"]["type"] == "OWNS" and owner["checks"]["added"][0]["check"] == "R2"
    money = next(e for e in out["explanations"] if e["key"] == "money_out")
    assert money["supports"] and "more" in money["supports"][0]["text"]


def test_the_agent_only_names_explanations_from_the_list(office, monkeypatch):
    _, _, scripts, _ = office
    cfg = {"model": "m", "queue": [], "tried": [], "key": "k", "base": "x"}
    replies = iter([
        {"content": json.dumps({"picks": [{"key": "service_fees", "why": "fees"},
                                          {"key": "money_out", "why": "paid well over the customs value"},
                                          {"key": "made_up", "why": "x"}, {"key": "market_purchase"}]})},
        {"content": json.dumps({"picks": [{"key": "money_out"}, {"key": "foreign_owner"}, {"key": "money_out"}]})},
    ])
    monkeypatch.setattr(B, "chat", lambda messages, cfg, tools=None: next(replies))
    out = AE.run(scripts["NV-T-067"], "NV-T-067", cfg=cfg)
    assert out["by"] == "m" and [e["key"] for e in out["explanations"]] == ["money_out", "market_purchase",
                                                                           "service_fees"]
    assert out["explanations"][0]["why"] == "paid well over the customs value"   # the catalogue's order, not the model's
    out = AE.run(scripts["NV-T-067"], "NV-T-067", cfg=cfg)      # two picks, no lawful one: the script is used
    assert out["by"] == "scripted" and "scripted pick" in out["note"] and out["copies"] == 5


def test_model_down_uses_the_scripted_pick(office, monkeypatch):
    _, _, scripts, _ = office

    def down(*a, **k):
        raise B.ModelDown("m: HTTP 503")
    monkeypatch.setattr(B, "ask_model", down)
    out = AE.run(scripts["NV-T-041"], "NV-T-041", cfg={"model": "m", "queue": [], "tried": []})
    assert out["by"] == "scripted" and "No model answered" in out["note"] and out["copies"] >= 3


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("xsrv")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()
    world.copies.close()


def test_server_explanations_offline(site, monkeypatch):
    base, _ = site
    monkeypatch.setattr(B, "config", lambda: None)
    st, none = call(base, "/api/case/NV-T-047/explanations")
    assert st == 200 and none["state"] == "none"
    st, out = call(base, "/api/case/NV-T-047/explanations", "POST", {})
    assert st == 200 and out["state"] == "done" and out["by"] == "scripted" and out["copies"] >= 3
    assert out["subject"]["o"] == "NV-T-048"
    assert call(base, "/api/case/NV-T-047/explanations")[1] == out
    assert call(base, "/api/case/NV-T-047/copy")[1]["state"] == "open"
    assert X.live() == 0
    assert call(base, "/api/case/NV-X-1/explanations", "POST", {})[0] in (400, 404)
