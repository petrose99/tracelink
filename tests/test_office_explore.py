"""Explore reads the office store (4zx0): search, one record, expand, dealings, the legend and the Cypher box give the
same answers on the office graph server over Bolt as on data/demo.rl, the server refuses a write in the box itself,
and the server's answers say which store they read.

The office-store tests need it running with the demo world loaded (seed 7):
    docker compose up -d office && python -m tracelink.load_office
and are skipped otherwise.
"""

import json
import pathlib
import sys
import threading
import urllib.request

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from tracelink import graphapi as G  # noqa: E402
from tracelink import office  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


def same(x, y):
    return json.dumps(x, sort_keys=True, default=str) == json.dumps(y, sort_keys=True, default=str)


@pytest.fixture(scope="module")
def demo():
    db = relate.connect(str(DEMO), read_only=True)
    yield db
    db.close()


@pytest.fixture(scope="module")
def neo(demo):
    db = office.connect()
    if db is None or not office.has_world(db) or office.totals(db) != office.totals(demo):
        pytest.skip("no office store with the demo world: docker compose up -d office && python -m tracelink.load_office")
    yield db
    db.close()


@pytest.fixture(scope="module")
def both(demo, neo):
    return G.Explorer(demo), G.Explorer(neo)


def test_the_legend_is_the_same(both):
    a, b = both
    assert same(a.schema(), b.schema())


@pytest.mark.parametrize("q", ["NV-T-04", "elm", "ELM MINRALS", "Rosa", "zephyr pharma"])
def test_search_is_the_same_spellings_included(both, q):
    a, b = both
    assert same(a.search(q), b.search(q))


@pytest.mark.parametrize("nid", ["NV-T-047", "NV-T-043", "NV-P-036"])
def test_one_record_and_its_neighbours_are_the_same(both, nid):
    a, b = both
    assert same(a.node(nid), b.node(nid))
    assert same(a.expand(nid, limit=100), b.expand(nid, limit=100))


def test_dealings_are_the_same(both):
    a, b = both
    ids = [r["id"] for r in a.rows("MATCH (p:Person)-[:DIRECTS]->() RETURN DISTINCT p.id AS id ORDER BY id LIMIT 5")]
    ids += [r["id"] for r in a.rows("MATCH (c:ClearingAgent) RETURN c.id AS id ORDER BY id LIMIT 2")]
    assert ids
    for nid in ids:
        assert same(a.dealings(nid), b.dealings(nid)), nid


@pytest.mark.parametrize("cy", [
    "MATCH (p:Person)-[r:DIRECTS]->(t:Taxpayer) RETURN p, r, t ORDER BY p.id, t.id LIMIT 20",
    "MATCH (t:Taxpayer) RETURN t.id AS id, t.label AS name ORDER BY id LIMIT 5",
    "MATCH p=(a:Taxpayer {id: 'NV-T-047'})-[:HOLDS]->(b) RETURN p ORDER BY b.id",
    "MATCH ()-[r:PAID_TO]->() RETURN r ORDER BY r.sourcePk LIMIT 10",
    "CREATE (n:X) RETURN n",
])
def test_the_cypher_box_gives_the_same_rows(demo, neo, cy):
    sa, xa = G.CypherBox(demo).answer(cy)
    sb, xb = G.CypherBox(neo).answer(cy)
    xa.pop("ms", None), xb.pop("ms", None)
    assert sa == sb and same(xa, xb)


def test_the_office_server_refuses_a_write_the_word_filter_let_through(neo):
    with pytest.raises(office.QueryError) as e:
        neo.capped("CREATE (n:Probe) RETURN n", 5, 5)
    assert e.value.kind == "write"
    assert not neo.execute("MATCH (n:Probe) RETURN count(n) AS n")[0]["n"]


def test_office_values_have_relate_attributes(neo):
    r = neo.execute("MATCH p=(t:Taxpayer {id: 'NV-T-047'})-[h:HOLDS]->(b) RETURN t, h, p LIMIT 1")[0]
    assert r["t"].labels == frozenset({"Taxpayer"}) and r["t"].properties["id"] == "NV-T-047"
    assert r["h"].type == "HOLDS" and r["h"].start_node_element_id == r["t"].element_id
    assert [x.element_id for x in r["p"]][:2] == [r["t"].element_id, r["h"].element_id]


def _site(tmp_path, office_uri):
    srv, world = server.serve(DEMO, 0, quiet=True, office_uri=office_uri, cases_dir=tmp_path / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv, world


def _get(base, path, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="GET" if body is None else "POST")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_the_server_explores_the_office_store_when_it_runs(neo, tmp_path):
    base, srv, world = _site(tmp_path, None)
    try:
        assert world.office["engine"] == neo.engine and world.explorer.db is world.office_db
        for path in ("/api/graph/schema", "/api/graph/search?q=elm", "/api/graph/node/NV-T-047",
                     "/api/graph/expand/NV-T-047"):
            assert _get(base, path)["store"] == f"Office store · {neo.engine}", path
        box = _get(base, "/api/graph/cypher", {"query": "MATCH (t:Taxpayer) RETURN count(t) AS n"})
        assert box["store"] == f"Office store · {neo.engine}" and box["rows"] == [[75]]
    finally:
        srv.shutdown()
        world.close()


def test_without_the_office_server_explore_says_it_reads_the_demo_file(tmp_path):
    base, srv, world = _site(tmp_path, "off")
    try:
        assert world.office_db is None
        assert _get(base, "/api/graph/schema")["store"] == "Demo file"
        assert _get(base, "/api/graph/cypher", {"query": "MATCH (t:Taxpayer) RETURN count(t) AS n"})["store"] == "Demo file"
    finally:
        srv.shutdown()
        world.close()
