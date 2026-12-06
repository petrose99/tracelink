"""The MCP server on the office store (4zx0): every tool gives the same answer on Neo4j as on the demo file (seed 7).

Needs the office store with the demo world (`python -m tracelink.up`, or
`docker compose up -d office && python -m tracelink.load_office`); skips without it.
"""

import json
import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_mcp import body, req, talk, tool  # noqa: E402
from tracelink import office  # noqa: E402


@pytest.fixture(scope="module")
def live():
    demo = relate.connect(str(ROOT / "data/demo.rl"), read_only=True)
    try:
        db = office.connect()
        if db is None or not office.has_world(db) or office.totals(db) != office.totals(demo):
            pytest.skip("no office store with the demo world: python -m tracelink.up")
        db.close()
    finally:
        demo.close()


CALLS = [tool(3, "worklist"), tool(4, "case", ref="NV-T-047+NV-T-048"), tool(5, "case", ref="NV-T-061"),
         tool(6, "connection_path", a="NV-T-047", b="NV-T-048"), tool(7, "taxpayer", tin="NV-T-047"),
         tool(8, "money", tin="NV-T-047"), tool(9, "record", id="PAY-00077"),
         tool(10, "verify_refs", ids=["PAY-00077", "company-register:NV-T-047:NV-P-047", "NOT-A-RECORD"]),
         tool(11, "checks"), tool(12, "dealings", id="NV-P-047"), req(13, "tools/call", {"name": "find_name", "arguments": {"name": "ELM MINRALS (PTY)"}}),
         tool(14, "cypher", query="MATCH (t:Taxpayer) RETURN t.id AS id ORDER BY id LIMIT 5")]


def norm(x):
    """Same content, order aside where the engines may list rows differently."""
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if k not in ("store", "version", "storeNote")}
    if isinstance(x, list):
        return sorted((norm(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True, default=str))
    return x


def run(tmp_path, office_):
    init = req(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "1"}})
    return {r["id"]: r for r in talk([init, *CALLS], tmp_path, office_)}


def test_office_answers_and_says_so(live, tmp_path):
    on = run(tmp_path, None)
    assert "The tools read: Office store · Neo4j." in on[1]["result"]["instructions"]
    assert body(on[3])["store"] == "Office store · Neo4j"
    off = run(tmp_path, "off")
    for i in range(3, 15):
        assert not on[i]["result"]["isError"], (i, body(on[i]))
        assert norm(body(on[i])) == norm(body(off[i])), i


def test_office_refuses_a_write(live, tmp_path):
    r = talk([tool(1, "cypher", query="CREATE (n:Taxpayer {id: 'X'}) RETURN n")], tmp_path, None)[0]
    assert r["result"]["isError"]
    db = office.connect()
    try:
        assert db.execute("MATCH (n:Taxpayer {id: 'X'}) RETURN count(n) AS n")[0]["n"] == 0
    finally:
        db.close()


def test_office_schema_names_the_store(live, tmp_path):
    s = body(talk([tool(1, "schema")], tmp_path, None)[0])
    assert s["store"] == "Office store · Neo4j" and s["version"].startswith("Neo4j/") and "storeNote" not in s
