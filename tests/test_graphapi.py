"""The graph explorer and the Cypher box on a fresh store: Neo4j-style shapes, caps, the hub rule, and a box that
only reads (the word filter first, Relate's read-only store behind it)."""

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
from tracelink import graphapi as G  # noqa: E402
from world.generate import build, write  # noqa: E402

NODE = {"id", "labels", "kind", "caption", "properties", "expandable", "hub", "opens"}
REL = {"id", "type", "caption", "family", "status", "start", "end", "dateKind", "date", "dates", "validFrom", "validTo",
       "period", "dateBasis", "properties"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("graph")
    w = build(7)
    write(w, d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", w.planted, d / "w.rl"
    srv.shutdown()


def call(base, path, body=None, ctype="application/json", headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(base + path, data=data, method="POST" if data is not None else "GET",
                                 headers={**({"Content-Type": ctype} if data is not None else {}), **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def cypher(base, q, **kw):
    return call(base, "/api/graph/cypher", {"query": q}, **kw)


def test_schema(site):
    base, _, _ = site
    code, s = call(base, "/api/graph/schema")
    assert code == 200 and s["ready"] and s["mode"] == "demo"
    labels = {x["label"]: x for x in s["labels"]}
    assert labels["Taxpayer"]["count"] >= 60 and labels["ClearingAgent"]["hub"] and "GraphMeta" not in labels
    types = {x["type"]: x for x in s["relationshipTypes"]}
    assert types["SHARES_AGENT"]["expand"] is False and types["DIRECTS"]["dated"] == "validFrom"
    assert {f["family"] for f in s["families"]} == set(G.FAMILIES) and all(f["loaded"] for f in s["families"])
    assert s["timeRange"]["dateFrom"] <= s["timeRange"]["dateTo"]


def test_search(site):
    base, _, _ = site
    code, a = call(base, "/api/graph/search?q=NV-T-04")
    assert code == 200 and a["state"] == "ok" and a["shown"] == 10 and a["total"] >= 10
    assert all(set(r) >= NODE and r["id"].startswith("NV-T-04") and r["matched"] == "id" for r in a["results"])
    code, a = call(base, "/api/graph/search?q=elm&limit=3")
    assert code == 200 and a["results"][0]["caption"].lower().startswith("elm")
    assert call(base, "/api/graph/search?q=zzzz-nothing")[1]["state"] == "empty"
    assert call(base, "/api/graph/search?q=a")[0] == 400
    assert call(base, "/api/graph/search?q=elm&limit=99")[0] == 400


def test_node_and_expand(site):
    base, _, _ = site
    code, n = call(base, "/api/graph/node/NV-T-047")
    assert code == 200 and set(n["node"]) >= NODE and n["node"]["kind"] == "Taxpayer"
    assert n["neighbourCount"] == sum(a["count"] for a in n["available"]) == sum(n["byFamily"].values())
    assert not any(a["type"] == "SHARES_AGENT" for a in n["available"])
    code, x = call(base, "/api/graph/expand/NV-T-047?limit=5")
    assert code == 200 and x["state"] == "ok" and x["shown"] == 5 and x["total"] == n["neighbourCount"]
    assert x["more"] == x["total"] - 5
    for r in x["relationships"]:
        assert set(r) >= REL and "NV-T-047" in (r["start"], r["end"]) and r["type"] != "SHARES_AGENT"
    ids = {m["id"] for m in x["nodes"]}
    assert all((r["end"] if r["start"] == "NV-T-047" else r["start"]) in ids for r in x["relationships"])
    code, x = call(base, "/api/graph/expand/NV-T-047?family=register&dir=in")
    assert code == 200 and x["relationships"] and all(r["family"] == "register" and r["end"] == "NV-T-047"
                                                      for r in x["relationships"])
    directs = [r for r in x["relationships"] if r["type"] == "DIRECTS"]
    assert directs and directs[0]["dateKind"] == "state" and directs[0]["validFrom"]
    code, x = call(base, "/api/graph/expand/NV-T-047?type=FILED&limit=100")
    assert all(r["dateKind"] == "period" and r["period"] for r in x["relationships"])


def test_hub_and_errors(site):
    base, _, _ = site
    code, agents = cypher(base, "MATCH (a:ClearingAgent) RETURN a.id AS id LIMIT 1")
    aid = agents["rows"][0][0]
    code, x = call(base, f"/api/graph/expand/{aid}")
    assert code == 200 and x["state"] == "hub" and not x["nodes"] and x["refused"]
    assert call(base, "/api/graph/node/NV-T-999")[0] == 404
    assert call(base, "/api/graph/node/bad%20id")[0] == 400
    assert call(base, "/api/graph/expand/NV-T-047?dir=up")[0] == 400
    assert call(base, "/api/graph/expand/NV-T-047?family=questions")[0] == 400
    assert call(base, "/api/graph/expand/NV-T-047?limit=101")[0] == 400


def test_cypher_graph_and_table(site):
    base, _, _ = site
    code, a = cypher(base, "MATCH p = (x:Person)-[:DIRECTS]->(t:Taxpayer) RETURN p LIMIT 5")
    assert code == 200 and a["graph"] and not a["table"] and len(a["relationships"]) == 5
    ids = {n["id"] for n in a["nodes"]}
    assert all(r["start"] in ids and r["end"] in ids for r in a["relationships"])
    code, a = cypher(base, "MATCH (t:Taxpayer) RETURN t.id AS id, t.label AS name ORDER BY id LIMIT 3;")
    assert code == 200 and a["table"] and a["columns"] == ["id", "name"] and a["rows"][0][0] == "NV-T-001"
    code, a = cypher(base, "MATCH ()-[r:DIRECTS]->() RETURN r LIMIT 2")   # bare lines: their ends are read too
    assert code == 200 and len(a["relationships"]) == 2 and len(a["nodes"]) == 4
    code, a = cypher(base, "MATCH ()-[r:SHARES_AGENT]->() RETURN r LIMIT 3")
    assert code == 200 and not a["relationships"] and not a["nodes"] and a["dropped"]["relationships"] == 3
    code, a = cypher(base, "MATCH (n) RETURN n.id AS id")
    assert code == 200 and a["shown"] == G.MAX_ROWS and a["more"] and a["notes"]


@pytest.mark.parametrize("q,layer", [
    ("CREATE (n:X) RETURN n", "filter"),
    ("MATCH (n) DETACH DELETE n", "filter"),
    ("MATCH (n) SET n.x = 1 RETURN n", "filter"),
    ("match (n) merge (m:X) return m", "filter"),
    ("MATCH (n) RETURN n; MATCH (m) RETURN m", "filter"),
    ("CALL dbms.components()", "filter"),
    ("LOAD CSV FROM 'file:///etc/passwd' AS l RETURN l", "filter"),
    ("MATCH (n RETURN n", "syntax"),
    ("MATCH (n)", "syntax"),
    ("", "filter"),
])
def test_cypher_refusals(site, q, layer):
    base, _, _ = site
    code, a = cypher(base, q)
    assert code == 400 and a["refused"] == layer and a["error"]


def test_cypher_hidden_words_still_filtered(site):
    base, _, _ = site
    # A write word inside a string or comment is not a clause; a real one after a comment still is.
    assert cypher(base, "MATCH (t:Taxpayer) WHERE t.label <> 'CREATE' RETURN t.id AS id LIMIT 1")[0] == 200
    assert cypher(base, "// note\nMATCH (n) /* x */ DELETE n")[1]["refused"] == "filter"


def test_relate_refuses_writes_on_its_own():
    """Guard 2 without guard 1: the store is opened read-only, so Relate itself refuses the write."""
    import relate
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        write(build(7), pathlib.Path(d) / "w.rl").close()
        box = G.CypherBox(relate.connect(str(pathlib.Path(d) / "w.rl"), read_only=True))
        G_refusal = G.refusal
        try:
            G.refusal = lambda cy: cy
            code, a = box.answer("CREATE (n:X {id: 'x'}) RETURN n")
        finally:
            G.refusal = G_refusal
        assert code == 400 and a["refused"] == "database"


def test_cypher_post_guards(site):
    base, _, _ = site
    assert call(base, "/api/graph/cypher", b"query=x", ctype="application/x-www-form-urlencoded")[0] == 415
    assert call(base, "/api/graph/cypher", b"x" * (server.CYPHER_BODY + 1))[0] == 413
    assert call(base, "/api/graph/cypher", b"[1]")[0] == 400
    assert cypher(base, "MATCH (n) RETURN n LIMIT 1", headers={"Origin": "https://evil.example"})[0] == 403
    assert cypher(base, "MATCH (n) RETURN n.id AS id LIMIT 1", headers={"Origin": "http://127.0.0.1:8000"})[0] == 200
    assert call(base, "/api/graph/schema", b"{}")[0] == 405


def test_store_unchanged_and_no_answer_key(site):
    base, planted, store = site
    before = store.read_bytes()
    for q in ("MATCH (n) RETURN n LIMIT 50", "MATCH p = ()-[]->() RETURN p LIMIT 50"):
        assert cypher(base, q)[0] == 200
    for path in ("/api/graph/schema", "/api/graph/search?q=NV", "/api/graph/node/NV-T-047",
                 "/api/graph/expand/NV-T-047?limit=100"):
        body = json.dumps(call(base, path)[1]).lower()
        assert "lookalike" not in body and "planted" not in body
        assert not any(p["note"].lower() in body for p in planted)
    assert store.read_bytes() == before


def test_show_the_cypher_reruns_each_finding(site):
    """4h: every finding on every case carries its check's Cypher; the runnable text goes through the Cypher box
    (filter + read-only connection) and answers exactly that finding's row: same members, value, why and refs."""
    base, _, _ = site
    rows = json.loads(urllib.request.urlopen(base + "/data/worklist.json").read())
    seen = 0
    for r in rows:
        c = json.loads(urllib.request.urlopen(base + "/data/cases/" + r["ref"] + ".json").read())
        for h in c["hits"]:
            cy = h["cypher"]
            assert cy["file"] == f"checks/{h['id']}.cypher" and "$" in cy["text"] and "$" not in cy["run"]
            assert set(cy["params"]) >= {"from", "to", "floor"}
            code, a = cypher(base, cy["run"])
            assert code == 200 and a["table"] and a["columns"] == ["members", "value", "why", "refs"], a
            assert len(a["rows"]) == 1
            members, value, why, refs = a["rows"][0]
            assert round(float(value), 2) == h["value"]
            assert h["claim"].endswith(": " + ", ".join(sorted(members)))
            assert len(set(x for x in refs if x)) == h["refsTotal"]
            seen += 1
    assert seen >= 9
