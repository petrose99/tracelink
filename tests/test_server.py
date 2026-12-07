"""The server on a fresh store: the export and the case API answer in the shapes the front-end reads, and nothing from
the answer key (planted.json) ever leaves it."""

import json
import pathlib
import re
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from world.generate import build, write  # noqa: E402

PROOF_REF = {"f", "s", "r", "p", "c", "rec"}
HIT = {"id", "value", "atStake", "detail", "lawful", "claim", "calc", "refsTotal", "refs"}
ROW = {"ref", "rank", "isic", "sector", "fmcg", "checks", "lawful", "problems", "group", "top", "topDetail", "atStake",
       "lever", "demo", "kind", "rel", "relStatus", "relPos"}
CASE = {"ref", "rank", "isic", "sector", "fmcg", "atStake", "lever", "why", "demo", "problems", "hits", "group",
        "clear", "notCheckable"}
REL_GROUP = {"key", "checks", "lead", "addressee", "nMembers", "members", "status", "statusLabel", "slot", "drawn",
             "position", "reason"}
REL_SOURCE = {"system", "label", "recordId", "party", "period", "amount"}
DRAW_NODE = {"key", "kind", "label", "ref", "seed", "family", "hub", "count", "group", "fired", "step"}
DRAW_EDGE = {"key", "from", "to", "label", "phrase", "status", "family", "n", "total", "records", "question", "step"}
DRAW_KINDS = {"firm", "person", "account", "address", "agent", "foreign", "party"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("srv")
    w = build(7)
    write(w, d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, w.planted
    srv.shutdown()


def get(base, path, method="GET"):
    req = urllib.request.Request(base + path, method=method)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.headers.get("Content-Type"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read().decode()


def ok(base, path):
    code, ctype, body = get(base, path)
    assert code == 200, (path, code, body[:200])
    assert ctype.startswith("application/json"), path
    return json.loads(body), body


def every_path(base):
    """Every route the front-end calls, for every case and every firm in a case."""
    meta, _ = ok(base, "/data/meta.json")
    rows, _ = ok(base, "/data/worklist.json")
    refs = {r["ref"] for r in rows} | set(meta["demo"].values())
    firms = set()
    for r in rows:
        firms.update(r.get("members") or [r["ref"]])
    paths = ["/data/meta.json", "/data/worklist.json", "/api/health", "/api/groups"]
    paths += [f"/data/cases/{r}.json" for r in sorted(refs | firms)]
    for f in sorted(firms):
        paths += [f"/api/case/{f}", f"/api/case/{f}/relationships", f"/api/case/{f}/drawing",
                  f"/api/case/{f}/outcomes"]
    paths += [f"/api/group/{r['ref']}" for r in rows]
    return paths


def test_worklist_and_meta(site):
    base, world, planted = site
    meta, _ = ok(base, "/data/meta.json")
    rows, _ = ok(base, "/data/worklist.json")
    assert meta["source"] == "synthetic"
    assert set(meta["relChecks"]) == {f"R{i}" for i in range(1, 10)}
    for rc in meta["relChecks"].values():
        assert rc["checkable"] is True and rc["name"] and rc["asks"] and rc["ruleOut"]
    hits = [p for p in planted if p["role"] == "hit"]
    assert len(rows) == len(hits) == 9
    assert {tuple(sorted(r.get("members") or [r["ref"]])) for r in rows} == {tuple(p["members"]) for p in hits}
    for r in rows:
        assert ROW <= set(r), r["ref"]
        assert r["lane"] == "group" and r["rel"] and r["top"] in r["rel"] and r["topDetail"]
        if r["kind"] == "group":
            assert r["ref"] == "+".join(sorted(r["members"])) and r["addressee"] in r["members"]
        else:
            assert "+" not in r["ref"]
    assert [r["relPos"] for r in rows] == list(range(1, 10))
    assert [r["relStatus"] for r in rows] == ["slot"] * 5 + ["queued"] * 4
    assert meta["groups"]["cases"] == 9


def test_case_files(site):
    base, world, _ = site
    rows, _ = ok(base, "/data/worklist.json")
    for r in rows:
        c, _ = ok(base, f"/data/cases/{r['ref']}.json")
        assert CASE <= set(c)
        assert {h["id"] for h in c["hits"]} == set(r["rel"])
        for h in c["hits"]:
            assert HIT <= set(h) and h["refsTotal"] == len(h["refs"]) > 0
            for p in h["refs"]:
                assert set(p) == PROOF_REF and p["f"] == "synthetic world" and p["r"] is None
                cols = dict((k, v) for k, _, v in p["c"])
                assert cols["system"] and "party" in cols
        if r["kind"] == "group":
            assert [m["ref"] for m in c["members"]] and sum(m["addressee"] for m in c["members"]) == 1
            for m in c["members"]:
                fc, _ = ok(base, f"/data/cases/{m['ref']}.json")
                assert r["ref"] in fc["groups"]
    meta, _ = ok(base, "/data/meta.json")
    ordinary, _ = ok(base, f"/data/cases/{meta['demo']['ordinary']}.json")
    assert ordinary["hits"] == [] and ordinary["lever"] == "no_action"
    assert get(base, "/data/cases/NV-T-999.json")[0] == 404


def test_health_counts_the_store(site):
    """/api/health names Relate and gives the store's real size and the time the nine checks took at start."""
    base, world, _ = site
    h, _ = ok(base, "/api/health")
    r = h["relate"]
    db = world.db
    nodes = world.pool.submit(lambda: list(db.execute("MATCH (n) RETURN count(n) AS n"))[0]["n"]).result()
    rels = world.pool.submit(lambda: list(db.execute("MATCH ()-[r]->() RETURN count(r) AS n"))[0]["n"]).result()
    assert r["nodes"] == nodes > 0 and r["relationships"] == rels > 0
    assert r["checks"] == 9 and isinstance(r["checksMs"], int) and r["checksMs"] >= 0
    assert h["graph"]["engine"] == "Relate"


def test_why_amounts_have_thousands_separators(site):
    base, _, _ = site
    rows, _ = ok(base, "/data/worklist.json")
    details = [r["topDetail"] for r in rows if r.get("topDetail")]
    assert details and not any(re.search(r"\b\d{4,} XTS", d) for d in details)
    assert any(re.search(r"\d{1,3}(,\d{3})+ XTS", d) for d in details)


def test_case_api(site):
    base, world, _ = site
    h, _ = ok(base, "/api/health")
    assert h["mode"] == "demo" and h["world"] == "norvale" and h["graph"]
    gs, _ = ok(base, "/api/groups")
    assert len(gs["groups"]) == 9 and all(REL_GROUP <= set(g) for g in gs["groups"])
    rows, _ = ok(base, "/data/worklist.json")
    for r in rows:
        g, _ = ok(base, f"/api/group/{r['ref']}")
        assert g["mode"] == "demo" and g["group"]["key"] == r["ref"]
        for c in g["group"]["checks"]:
            assert c["proof"]["records"] == len(c["proof"]["sources"]) > 0
            assert all(set(s) == REL_SOURCE for s in c["proof"]["sources"])
    firms = sorted({m for r in rows for m in (r.get("members") or [r["ref"]])})
    for f in firms:
        c, _ = ok(base, f"/api/case/{f}")
        assert c["ref"] == f and c["fired"] and c["records"] and c["neighbours"]["nodes"]
        rel, _ = ok(base, f"/api/case/{f}/relationships")
        assert rel["groups"] and all(f in [m["id"] for m in g["members"]] for g in rel["groups"])
        assert len(rel["dataGaps"]) == 9 and rel["questions"] == [] and rel["matches"] == []
        d, _ = ok(base, f"/api/case/{f}/drawing")
        assert d["seed"] == f"firm:{f}" and d["steps"][0]["step"] == 0
        keys = {n["key"] for n in d["nodes"]}
        assert all(DRAW_NODE <= set(n) and n["kind"] in DRAW_KINDS for n in d["nodes"])
        assert all(DRAW_EDGE <= set(e) and e["from"] in keys and e["to"] in keys for e in d["edges"])
        # every other member of its group cases is drawn
        for g in rel["groups"]:
            for m in g["members"]:
                assert f"firm:{m['id']}" in keys, (f, m)
        o, _ = ok(base, f"/api/case/{f}/outcomes")
        assert o["outcomes"] == [] and o["ledger"] is False


def test_refusals(site):
    base, _, _ = site
    assert get(base, "/api/case/NV-T-001/outcomes", "POST")[0] == 405
    assert get(base, "/api/case/NV-T-999/drawing")[0] == 404
    assert get(base, "/api/case/SIM-T-001")[0] == 400
    assert get(base, "/api/group/NV-T-001+NV-T-002")[0] == 404
    assert get(base, "/api/nope")[0] == 404
    code, ctype, _ = get(base, "/api/views")
    assert code == 503 and ctype.startswith("application/json")
    assert get(base, "/data/planted.json")[0] == 404
    assert get(base, "/../data/planted.json")[0] == 404
    assert get(base, "/%2e%2e/data/planted.json")[0] == 404


def test_page_is_served(site):
    base, _, _ = site
    if not (server.DIST / "index.html").is_file():
        pytest.skip("web/dist not built")
    code, ctype, body = get(base, "/")
    assert code == 200 and ctype.startswith("text/html") and "<div" in body


def test_nothing_from_the_answer_key(site):
    base, _, planted = site
    notes = [p["note"] for p in planted]
    for path in every_path(base):
        code, _, body = get(base, path)
        assert code == 200, path
        low = body.lower()
        assert "lookalike" not in low and "planted" not in low, path
        for n in notes:
            assert n not in body, (path, n)


def test_routes_are_asked_of_the_case_copy(site):
    """GET /api/case/<ref>/routes (4zy): up to 3 routes from Relate on the case copy, made if there is none."""
    base, world, _ = site
    code, _, body = get(base, "/api/case/NV-T-047/routes?from=NV-T-048")
    out = json.loads(body)
    assert code == 200 and out["store"] == "case copy" and out["state"] == "found"
    assert [r["name"] for r in out["routes"]][:2] == ["Through Rosa Lima", "Through bank payments"]
    assert world.copies.status("NV-T-047")["state"] in ("open", "sealed")
    assert get(base, "/api/case/NV-T-047/routes?from=bad%20id!")[0] == 400
    assert get(base, "/api/case/NV-T-047/routes")[0] == 400
    assert get(base, "/api/case/NV-X-1/routes?from=NV-T-048")[0] == 400
