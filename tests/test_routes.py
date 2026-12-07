"""Routes (step 4zy): how a record is linked to the case firm, asked of Relate on the case copy and read as steps.

tracelink/routes.py folds Relate's shortest chains of record links into at most 3 routes; web/src/relate/routes.ts
does the same in the browser (the parity test is in tests/test_static_site.py)."""

import pathlib
import re
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import casecopy as CC  # noqa: E402
from tracelink import routes as R  # noqa: E402

RECORD_LINKS = set(re.search(r"\[:([A-Z_|]+)\]", R.QUERY).group(1).split("|"))
NAMES = {i: checks.load(i)[0] for i in checks.IDS}


@pytest.fixture(scope="module")
def store():
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    yield db, checks.run(db)
    db.close()


@pytest.fixture(scope="module")
def copies(store, tmp_path_factory):
    db, hits = store
    d, made = tmp_path_factory.mktemp("copies"), {}

    def copy(ref):
        if ref not in made:
            cc = CC.CaseCopy(ref, d)
            cc.make(db, "demo file", hits)
            made[ref] = cc
        return made[ref].open()
    yield copy
    for cc in made.values():
        cc.close()


def ask(copies, store, ref, a, b=None):
    hits = [h for h in store[1] if ref in h["members"]]
    return R.routes(copies(ref), a, b or ref, ref, hits, NAMES)


def test_the_r4_pair_reads_as_two_routes_named_by_what_joins_them(copies, store):
    out = ask(copies, store, "NV-T-047", "NV-T-048")
    assert out["state"] == "found" and out["hubs"] == []
    assert [r["name"] for r in out["routes"]] == ["Through Rosa Lima", "Through bank payments"]
    director, money = out["routes"]
    assert [s["text"] for s in director["steps"]] == [
        "Rosa Lima has been a director of Elm Minerals since 17 Feb 2012.",
        "Rosa Lima has also been a director of Zephyr Pharma since 19 Jul 2011."]
    assert director["steps"][0]["sources"][0]["ids"] == ["company-register:NV-T-047:NV-P-047"]
    assert director["steps"][0]["sources"][0]["who"] == "Filed by the firm with the registrar"
    # six payments and two accounts are one step, not six routes; money in date order with totals each way
    (pay,) = money["steps"]
    assert pay["text"].startswith("Elm Minerals and Zephyr Pharma paid each other 6 times in 2025: 278,721.75 XTS.")
    assert [p["date"] for p in pay["payments"]] == sorted(p["date"] for p in pay["payments"])
    assert sorted(t["amount"] for t in pay["totals"]) == [114714.73, 164007.02]
    assert [s["who"] for s in pay["sources"]] == ["From the bank", "From the bank"]
    # why it matters: R4's own why, question and lawful explanations, never the agent's
    (f,) = director["closing"]["findings"]
    assert f["check"] == "R4" and f["ask"].startswith("What is the shared director's role")
    assert any("appointment letters" in x for x in f["lawful"])
    assert any("Through bank payments backs it from outside" in x for x in director["closing"]["lines"])
    for r in out["routes"]:
        for s in r["steps"]:
            assert {x["type"] for x in s["links"]} <= RECORD_LINKS        # never a worked-out SHARES_* line


def test_a_clearing_agent_route_is_counted_not_shown(copies, store):
    out = ask(copies, store, "NV-T-043", "NV-T-044")
    assert out["state"] == "found"
    assert [r["name"] for r in out["routes"]] == ["Through Bluewater Supply Co"]
    assert [h["name"] for h in out["hubs"]] == ["Swift Customs Services"] and out["hubs"][0]["routes"] >= 1
    assert out["routes"][0]["closing"]["findings"][0]["check"] == "R3"


def test_hub_end_none_and_bad_ends(copies, store):
    db = copies("NV-T-043")
    agent = list(db.execute("MATCH (a:ClearingAgent) RETURN a.id AS id LIMIT 1"))[0]["id"]
    out = ask(copies, store, "NV-T-043", agent)
    assert out["state"] == "hub" and "clearing agent" in out["hub"]["why"]
    assert ask(copies, store, "NV-T-043", "NOPE-1")["state"] == "none"
    assert ask(copies, store, "NV-T-043", "NV-T-043")["state"] == "none"


def test_a_route_with_no_finding_says_nothing_more_is_claimed():
    rows = [{"nodes": [{"id": "T1", "kinds": ["Taxpayer"], "name": "One"}, {"id": "A1", "kinds": ["Address"], "name": "1 Road"},
                       {"id": "T2", "kinds": ["Taxpayer"], "name": "Two"}],
             "links": [{"type": "LOCATED_AT", "from": "T1", "row": "taxpayer-register:T1"},
                       {"type": "LOCATED_AT", "from": "T2", "row": "taxpayer-register:T2"}]}]
    (r,) = R.fold(rows, "T1")
    names = {"T1": "One", "T2": "Two", "A1": "1 Road"}
    r["name"] = R.route_name(r, names)
    assert r["name"] == "Through 1 Road"
    c = R.closing(r, "T1", names, [], [r])
    assert c["findings"] == [] and c["lines"][0].startswith("No check fired on this route. It shows how Two")
    assert c["lines"][1].startswith("Every step rests on what the firms filed themselves.")


def test_words():
    assert R.day("2012-02-17") == "17 Feb 2012" and R.money(278721.75) == "278,721.75 XTS"


def test_ties_past_three_are_named_and_the_case_checks_come_with_the_answer():
    """Step 4zz (i2-borrow-ux.md 3.3): when more than 3 routes share the shortest length, the rest (up to 3) come back
    as ties the panel names and can swap in; the answer carries the checks that fired on the case."""
    db = relate.connect(":memory:")
    db.execute("CREATE (:Taxpayer {id: 'T1', label: 'One'}), (:Taxpayer {id: 'T2', label: 'Two'})")
    for i in range(1, 6):
        db.execute(f"""MATCH (a:Taxpayer {{id: 'T1'}}), (b:Taxpayer {{id: 'T2'}})
            CREATE (x:Address {{id: 'A{i}', label: '{i} Road'}}),
                   (a)-[:LOCATED_AT {{sourcePk: 'taxpayer-register:T1:A{i}'}}]->(x),
                   (b)-[:LOCATED_AT {{sourcePk: 'taxpayer-register:T2:A{i}'}}]->(x)""")
    hits = [{"check": "R5", "members": ["T1", "T2"], "refs": ["taxpayer-register:T1:A1"], "why": "they share an address"}]
    out = R.routes(db, "T2", "T1", "T1", hits)
    assert out["state"] == "found" and out["checks"] == ["R5"]
    assert len(out["routes"]) == R.MAX_ROUTES and len(out["ties"]) == 2
    names = [r["name"] for r in out["routes"] + out["ties"]]
    assert len(set(names)) == 5 and all(n.startswith("Through ") and n.endswith(" Road") for n in names)
    assert all(t["links"] == out["routes"][0]["links"] and "closing" in t for t in out["ties"])
    db.close()


@pytest.mark.skipif(not __import__("shutil").which("node") or not (ROOT / "web" / "node_modules" / "esbuild").exists(),
                    reason="needs node and web/node_modules")
def test_follow_the_money_keeps_payments_one_way_and_in_date_order(copies, store):
    """Step 4zz: Follow the money on NV-T-047's routes (web/src/routeMoney.ts). One way keeps only the payment route,
    with only that way's payments and its own sentence; the date-order rule holds payment steps in the order money runs."""
    import json
    import subprocess
    res = ask(copies, store, "NV-T-047", "NV-T-048")
    views = [{"tie": None, "way": w, "inOrder": False} for w in ("either", "toCase", "fromCase")]
    dates = [[["2025-01-05", "2025-02-01"], "fromCase"], [["2025-02-01", "2025-01-05"], "fromCase"],
             [["2025-02-01", "2025-01-05"], "toCase"], [["2025-02-01", "2025-01-05"], "either"],
             [["2025-02-01", "2025-01-05", "2025-03-01"], "either"]]
    run = subprocess.run(["node", str(ROOT / "web" / "scripts" / "route-money.mjs")], capture_output=True, text=True,
                         timeout=60, input=json.dumps({"res": res, "views": views, "dates": dates}))
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout)
    either, to_case, from_case = got["views"]
    assert [r["name"] for r in either] == ["Through bank payments", "Through Rosa Lima"][::-1]
    for kept, frm, to in ((to_case, "NV-T-048", "NV-T-047"), (from_case, "NV-T-047", "NV-T-048")):
        (r,) = kept
        (s,) = r["steps"]
        assert r["name"] == "Through bank payments" and s["payments"]
        assert all((p["from"], p["to"]) == (frm, to) for p in s["payments"])
        total = round(sum(p["amount"] for p in s["payments"]), 2)
        assert [t["amount"] for t in s["totals"]] == [total]
        who = {"NV-T-047": "Elm Minerals", "NV-T-048": "Zephyr Pharma"}
        assert s["text"].startswith(f"{who[frm]} paid {who[to]} ")
        assert s["sources"][0]["ids"] == [p["id"] for p in s["payments"]]
    assert got["dates"] == [True, False, True, True, False]
