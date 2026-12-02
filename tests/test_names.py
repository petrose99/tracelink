"""One firm, many spellings (tracelink/names.py): Relate's full-text index finds a taxpayer however the register,
customs or a bank wrote its name, a spelling belongs to a taxpayer only through a record, and namesakes stay apart."""

import json
import os
import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graph import Graph, call  # noqa: E402
from tracelink import names  # noqa: E402
from tracelink.graphapi import Explorer  # noqa: E402
from tracelink.mcp import Tracelink  # noqa: E402
from world.generate import BASE_FIRMS, build, write  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


def rows_of(db):
    return lambda q, p=None: [dict(r) for r in db.execute(q, p or {})]


@pytest.fixture(scope="module")
def demo():
    db = relate.connect(str(DEMO), read_only=True)
    yield db
    db.close()


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    out = tmp_path_factory.mktemp("names") / "w.rl"
    w = build(23, 600)
    write(w, out).close()
    db = relate.connect(str(out), read_only=True)
    yield w, db
    db.close()


def test_the_store_has_the_name_index(demo):
    idx = [r for r in demo.execute("SHOW INDEXES") if r["type"] == "FULLTEXT"]
    assert [(r["name"], r["properties"]) for r in idx] == [("names", ["label", "importerName", "holderName"])]


def test_spellings_do_not_change_the_world():
    """Spellings come from their own random streams: ids, links and the planted cases stay as they were."""
    small, big = build(7), build(7, 300)
    assert big.nodes["Taxpayer"][:BASE_FIRMS] == small.nodes["Taxpayer"] and big.planted == small.planted
    dec = {d["id"]: d["importerName"] for d in small.nodes["Declaration"]}
    assert all(dec[d["id"]] == d["importerName"] for d in big.nodes["Declaration"] if d["id"] in dec)


def test_demo_examples(demo):
    x = Explorer(demo)
    pie = x.search("Pie Trading")["results"][0]
    assert pie["id"] == "NV-T-067" and pie["matched"] == "spelling"
    assert pie["foundAs"]["text"] == "PIE TRADING" and pie["foundAs"]["where"] == "bank account"
    har = x.search("AHRBOR PACKAGING")["results"][0]
    assert har["id"] == "NV-T-016" and har["foundAs"]["where"] == "customs entry"
    assert "NV-T-016" in har["foundAs"]["why"]
    assert x.search("Elm Minrals")["results"][0]["id"] == "NV-T-047"
    assert x.search("sable foods (pty)")["results"][0]["id"] == "NV-T-010"
    # an id or a register name still comes first, as before
    assert x.search("NV-T-04")["results"][0]["matched"] == "id"
    assert x.search("elm")["results"][0]["matched"] == "name"
    sp = x.node("NV-T-016")["spellings"]
    assert sp and all(s["text"] != "Harbor Packaging" for s in sp)
    assert "spellings" not in x.node("NV-P-047")


def test_every_source_spelling_finds_its_taxpayer(big):
    w, db = big
    rows = rows_of(db)
    sp = rows("""MATCH (d:Declaration)-[:IMPORTED_BY]->(t) WHERE d.importerName <> t.label
                 RETURN DISTINCT d.importerName AS s, t.id AS id
                 UNION MATCH (t)-[:HOLDS]->(b:BankAccount) WHERE b.holderName <> t.label
                 RETURN DISTINCT b.holderName AS s, t.id AS id""")
    assert len(sp) > 300
    # One in five by default (a search is ~0.2 s at 600 firms); TRACELINK_FULL=1 runs all of them.
    sp = sorted(sp, key=lambda r: (r["s"], r["id"]))
    sp = sp if os.environ.get("TRACELINK_FULL") else sp[::5]
    missed = [(r["s"], r["id"]) for r in sp if r["id"] not in [e["id"] for e in names.find(rows, r["s"], 3)]]
    assert missed == []


def test_every_misspelt_register_name_is_found_by_its_right_name(big):
    w, db = big
    rows = rows_of(db)
    tin = {t["label"]: t["id"] for t in w.nodes["Taxpayer"]}
    noisy = [(clean, tin[label]) for label, clean in w.clean_names.items() if label != clean]
    assert len(noisy) > 20
    missed = [c for c, t in noisy if t not in [e["id"] for e in names.find(rows, c, 3)]]
    assert missed == []


def test_a_spelling_belongs_only_where_a_record_ties_it(big):
    w, db = big
    rows = rows_of(db)
    importer = {l[2]: l[4] for l in w.links if l[0] == "IMPORTED_BY"}
    holders = {}
    for l in w.links:
        if l[0] == "HOLDS":
            holders.setdefault(l[4], []).append(l[2])
    for q in ("Prime Foods", "Minerals", "TRADING (PTY)", "Kestrel", "Pharma & Sons"):
        for e in names.find(rows, q, 10):
            for s in e["spellings"]:
                for rec in s["records"]:
                    if s["where"] == "customs entry":
                        assert importer[rec] == e["id"]
                    elif s["where"] == "bank account":
                        assert holders[rec] == [e["id"]]
                    else:
                        assert rec == e["id"]
    shared = [a for a, hs in holders.items() if len(hs) > 1]
    got = rows("MATCH (b:BankAccount) WHERE b.id IN $ids AND b.holderName IS NOT NULL RETURN count(b) AS n",
               {"ids": shared})
    assert got[0]["n"] == 0


def test_namesakes_stay_apart(big):
    w, db = big
    rows = rows_of(db)
    by = {}
    for p in w.nodes["Person"]:
        by.setdefault(p["label"].lower(), []).append(p["id"])
    pairs = [ids for ids in by.values() if len(ids) > 1]
    assert len(pairs) >= 5
    for ids in pairs:
        name = next(p["label"] for p in w.nodes["Person"] if p["id"] == ids[0])
        got = {e["id"]: e for e in names.find(rows, name, 25)}
        for i in ids:
            assert i in got, (name, i)
            others = {x["other"] for x in got[i]["sameName"]}
            assert others == set(ids) - {i}
            assert all("Kept apart" in x["why"] for x in got[i]["sameName"])


def test_agent_and_mcp_tool():
    g = Graph(DEMO)
    out = call(g, "find_name", {"name": "PIE TRADING"})
    assert out["found"][0]["id"] == "NV-T-067"
    assert any(s["where"] == "bank account" for s in out["found"][0]["spellings"])
    t = Tracelink(DEMO)
    res = t.call("find_name", {"name": "AHRBOR PACKAGING"})
    assert res["found"][0]["id"] == "NV-T-016"
    json.dumps(res)


def test_a_store_without_the_index_still_searches(tmp_path):
    db = relate.connect(str(tmp_path / "x.rl"))
    db.execute("CREATE (:Taxpayer {id: 'NV-T-001', label: 'Elm Minerals'})")
    x = Explorer(db)
    assert x.search("elm")["results"][0]["id"] == "NV-T-001"
    assert x.search("Elm Minrals")["state"] == "empty"
