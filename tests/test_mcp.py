"""The MCP server: spoken to over stdio as a client would, from another folder (the way MCP hosts start it)."""

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE = ROOT / "data/demo.rl"


def talk(msgs, tmp_path, office="off"):
    """The demo file by default; office=None lets the server look for the office store as it does when started."""
    lines = "\n".join(m if isinstance(m, str) else json.dumps(m) for m in msgs) + "\n"
    p = subprocess.run([sys.executable, str(ROOT / "tracelink/mcp.py"), "--store", str(STORE),
                        *(["--office", office] if office else [])], input=lines,
                       capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert p.returncode == 0, p.stderr
    return [json.loads(x) for x in p.stdout.splitlines()]


def req(i, method, params=None):
    return {"jsonrpc": "2.0", "id": i, "method": method, **({"params": params} if params is not None else {})}


def tool(i, name, **args):
    return req(i, "tools/call", {"name": name, "arguments": args})


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mcp")
    msgs = [req(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "test", "version": "1"}}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            req(2, "tools/list"), tool(3, "worklist"), tool(4, "case", ref="NV-T-047+NV-T-048"),
            tool(5, "connection_path", a="NV-T-047", b="NV-T-048"),
            tool(6, "cypher", query="CREATE (n:Taxpayer {id: 'X', label: 'X', regDate: date('2020-01-01'), "
                                    "sector: 'food', status: 'active'}) RETURN n"),   # fits the model, so read-only refuses it
            tool(7, "verify_refs", ids=["PAY-00077", "company-register:NV-T-047:NV-P-047", "NOT-A-RECORD"]),
            req(8, "no/such"), "{not json", tool(9, "checks"), tool(10, "checks", check="R4"),
            tool(11, "case", ref="NV-T-999"), tool(12, "case"), tool(13, "nope"),
            req(14, "prompts/get", {"name": "investigate_case", "arguments": {"ref": "NV-T-061"}}),
            tool(15, "case", ref="NV-T-047"), tool(16, "money", tin="NV-T-047"), req(17, "ping")]
    out = talk(msgs, tmp)
    return {r.get("id"): r for r in out}, out


def body(r):
    return r["result"]["structuredContent"]


def test_handshake_and_tools(session):
    by, out = session
    assert len(out) == 18                      # 17 requests + the parse error; the notification gets no answer
    init = by[1]["result"]
    assert init["protocolVersion"] == "2025-06-18" and init["capabilities"]["tools"]
    assert "Norvale" in init["instructions"] and "The tools read: Demo file." in init["instructions"]
    names = {t["name"] for t in by[2]["result"]["tools"]}
    assert names == {"worklist", "case", "taxpayer", "find_name", "money", "record", "checks", "connection_path", "cypher",
                     "schema", "verify_refs", "dealings"}
    assert all(t["annotations"]["readOnlyHint"] for t in by[2]["result"]["tools"])
    assert by[17]["result"] == {}


def test_worklist_and_case_cite_real_records(session):
    by, _ = session
    w = body(by[3])
    assert w["firmsScanned"] == 75 and w["cases"] == 9 == len(w["worklist"])
    assert [c["position"] for c in w["worklist"]] == list(range(1, 10))
    assert sum(c["status"] == "slot" for c in w["worklist"]) == 5
    assert all(f["name"] for c in w["worklist"] for f in c["firms"])
    c = body(by[4])
    assert {f["id"] for f in c["firms"]} == {"NV-T-047", "NV-T-048"}
    (f,) = c["findings"]
    assert f["check"] == "R4" and f["refs"] and f["ruleOut"] and "WHERE size(members) = 2" in f["cypher"]
    firm = body(by[15])                        # a firm ref: the cases it is part of
    assert [x["ref"] for x in firm["cases"]] == ["NV-T-047+NV-T-048"]
    assert body(by[16])["rows"][0]["payments"]


def test_every_case_ref_and_finding_query_checks_out(tmp_path):
    w = body(talk([tool(1, "worklist")], tmp_path)[0])
    refs = [c["ref"] for c in w["worklist"]]
    out = talk([tool(i, "case", ref=r) for i, r in enumerate(refs)], tmp_path)
    cases = [body(r) for r in out]
    ids = sorted({x for c in cases for f in c["findings"] for x in f["refs"]})
    msgs = [tool(0, "verify_refs", ids=ids[:100]), tool(1, "verify_refs", ids=ids[100:])]
    msgs += [tool(10 + i, "cypher", query=f["cypher"]) for i, f in enumerate(f for c in cases for f in c["findings"])]
    res = talk(msgs, tmp_path)
    assert res[0]["result"]["structuredContent"]["unknown"] == [] == body(res[1])["unknown"]
    findings = [f for c in cases for f in c["findings"]]
    for f, r in zip(findings, res[2:]):
        rows = body(r)["rows"]
        assert len(rows) == 1 and sorted(rows[0]["refs"]) == sorted(f["refs"])


def test_path_refusal_and_citations(session):
    by, _ = session
    p = body(by[5])
    assert p["hops"] == 2 and [n["id"] for n in p["nodes"]] == ["NV-T-047", "NV-P-047", "NV-T-048"]
    assert {lk["ref"] for lk in p["links"]} == {"company-register:NV-T-047:NV-P-047",
                                                "company-register:NV-T-048:NV-P-047"}
    w = by[6]["result"]
    assert w["isError"] and "read-only" in body(by[6])["error"]
    v = body(by[7])
    assert v["unknown"] == ["NOT-A-RECORD"] and [r["kind"] for r in v["records"]] == ["Payment", "Register row"]
    assert v["records"][0]["link"]["from"] == "NV-T-048"


def test_checks_errors_and_prompt(session):
    by, out = session
    assert [c["check"] for c in body(by[9])["rows"]] == [f"R{i}" for i in range(1, 10)]
    r4 = body(by[10])
    assert r4["file"] == "checks/R4.cypher" and "MATCH" in r4["cypher"] and r4["params"]["floor"] > 0
    assert by[8]["error"]["code"] == -32601
    assert any(r.get("error", {}).get("code") == -32700 for r in out)
    assert by[11]["result"]["isError"] and by[12]["result"]["isError"]
    assert by[13]["error"]["code"] == -32602
    text = by[14]["result"]["messages"][0]["content"]["text"]
    assert "NV-T-061" in text and "verify_refs" in text


def test_mcp_json_points_at_the_servers():
    cfg = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]
    assert cfg["tracelink"]["args"][0] == "tracelink/mcp.py"
    assert cfg["relate"]["args"] == ["serve", "--mcp", "stdio", "--database", "data/demo.rl", "--read-only"]


def test_off_says_why_in_schema(tmp_path):
    s = body(talk([tool(1, "schema")], tmp_path)[0])
    assert s["store"] == "Demo file" and "turned off" in s["storeNote"] and "SHARES_" in s["note"] and s["labels"]
