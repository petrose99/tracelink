"""Who else does this party deal with? (4u): from a director, clearing agent, address, party abroad or bank account,
every taxpayer it connects to, the records behind each tie, and the case each firm is on."""

import json
import pathlib
import sys
import threading
import urllib.error
import urllib.request

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from tracelink import graphapi as G  # noqa: E402
from tracelink.mcp import Tracelink  # noqa: E402

STORE = ROOT / "data" / "demo.rl"


@pytest.fixture(scope="module")
def ex():
    db = relate.connect(str(STORE), read_only=True)
    yield G.Explorer(db)
    db.close()


def ids(d):
    return [f["id"] for f in d["firms"]]


def test_director_reaches_both_firms_with_the_register_rows(ex):
    d = ex.dealings("NV-P-047")
    assert sorted(ids(d)) == ["NV-T-047", "NV-T-048"]
    for f in d["firms"]:
        (w,) = f["ways"]
        assert w["how"] == "DIRECTS" and w["records"] == [f"company-register:{f['id']}:NV-P-047"]


def test_every_tie_is_a_record_in_the_store(ex):
    """Each record id named under a firm is in the store and lies between the party and that firm."""
    party = [r["id"] for r in ex.q("MATCH (n) WHERE n:ClearingAgent OR n:ForeignParty RETURN n.id AS id")]
    seen = 0
    for nid in party:
        for f in ex.dealings(nid)["firms"]:
            for w in f["ways"]:
                for rec in w["records"]:
                    seen += 1
                    if ":" in rec:   # a register row: the link itself carries it
                        tie = ex.q("MATCH (x {id: $x})-[r]-(t:Taxpayer {id: $tin}) WHERE r.sourcePk = $rec RETURN count(r) AS n",
                                   {"x": nid, "tin": f["id"], "rec": rec})
                        assert tie[0]["n"] == 1, (nid, f["id"], rec)
                        continue
                    near = ex.q("""MATCH (r {id: $rec}) OPTIONAL MATCH (r)-[*1..3]-(t:Taxpayer {id: $tin})
                                   RETURN count(t) AS n""", {"rec": rec, "tin": f["id"]})
                    assert near and near[0]["n"] > 0, (nid, f["id"], rec)
    assert seen > 50


def test_agent_firms_equal_the_firms_it_cleared_for(ex):
    agent = ex.q("MATCH (a:ClearingAgent) RETURN a.id AS id LIMIT 1")[0]["id"]
    want = {r["tin"]: r["n"] for r in ex.q("""MATCH (a:ClearingAgent {id: $id})<-[:DECLARED_BY]-(d)-[:IMPORTED_BY]->(t)
                                                RETURN t.id AS tin, count(d) AS n""", {"id": agent})}
    d = ex.dealings(agent)
    assert {f["id"]: f["records"] for f in d["firms"]} == want


def test_payments_to_a_party_abroad_are_summed(ex):
    fp = ex.q("MATCH (f:ForeignParty)-[:HOLDS]->(:BankAccount)<-[:PAID_TO]-(p) RETURN f.id AS id, count(p) AS n "
              "ORDER BY n DESC LIMIT 1")[0]["id"]
    for f in ex.dealings(fp)["firms"]:
        for w in f["ways"]:
            if w["how"] == "PAID_TO":
                total = ex.q("MATCH (p:Payment) WHERE p.id IN $ids RETURN sum(p.amount) AS s", {"ids": w["records"]})[0]["s"]
                assert w["more"] == 0 and abs(w["amount"] - total) < 0.01


def test_account_holder_comes_first(ex):
    acct = ex.q("MATCH (t:Taxpayer)-[:HOLDS]->(b:BankAccount)<-[:PAID_TO]-() RETURN b.id AS id LIMIT 1")[0]["id"]
    d = ex.dealings(acct)
    assert d["firms"][0]["ways"][0]["how"] == "HOLDS" and d["total"] >= 2


def test_firms_and_records_are_refused_with_a_reason(ex):
    with pytest.raises(G.BadRequest):
        ex.dealings("NV-T-047")
    with pytest.raises(G.BadRequest):
        ex.dealings("PAY-00077")
    assert ex.dealings("NOPE-1") is None


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    srv, world = server.serve(STORE, 0, quiet=True, cases_dir=tmp_path_factory.mktemp("cases"))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_server_route_marks_each_firms_case(site):
    code, d = get(site + "/api/graph/dealings/NV-P-047")
    assert code == 200
    assert {f["id"]: f["case"] for f in d["firms"]} == {"NV-T-047": "NV-T-047+NV-T-048", "NV-T-048": "NV-T-047+NV-T-048"}
    agent_code, a = get(site + "/api/graph/dealings/NV-A-001")
    assert agent_code == 200 and any(f["case"] is None for f in a["firms"])
    assert get(site + "/api/graph/dealings/NV-T-047")[0] == 400
    assert get(site + "/api/graph/dealings/NOPE-1")[0] == 404


def test_mcp_tool():
    t = Tracelink(STORE)
    d = t.call("dealings", {"id": "NV-P-047"})
    assert d["party"] == {"id": "NV-P-047", "kind": "Person", "name": "Rosa Lima"}
    assert {f["case"] for f in d["firms"]} == {"NV-T-047+NV-T-048"}
    assert "error" in t.call("dealings", {"id": "NV-T-047"})
